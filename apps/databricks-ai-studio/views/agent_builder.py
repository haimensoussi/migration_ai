"""Assistant de création d'agent en 7 étapes (dont la fiche contrat Agentic Mesh)."""
import streamlit as st

from backend import agent_contracts as contracts_mod
from backend import flux as flux_mod
from backend.agent_repository import DEFAULT_TOOLS
from backend.agent_runtime import AgentConfig
from ui import state
from ui.chat_panel import render_chat
from ui.components import ICONS

STEPS = ["Informations", "Modèle IA", "Instructions", "Outils", "Connaissances", "Fiche contrat", "Test et publication"]
CATEGORIES = ["Général", "Qualité des données", "Analyse", "FinOps", "Documents", "Gouvernance", "Exploitation", "Orchestration"]
s_cfg = state.settings()
user = state.current_user()

if "builder" not in st.session_state:
    b = {"step": 0, "agent_id": None, "name": "", "description": "", "icon": "smart_toy", "category": "Général",
         "handle": "", "persona": "", "tagline": "", "call_examples": [], "aliases": [],
         "model_endpoint": s_cfg.default_model, "instructions": "", "tool_ids": list(DEFAULT_TOOLS), "knowledge_tables": [],
         "temperature": 0.1, "max_iterations": s_cfg.max_iterations, "contract": {}}
    edit_id = st.session_state.pop("builder_edit_id", None)
    if edit_id:
        a = state.repository().get_agent(edit_id)
        cfg = state.repository().get_config(edit_id)
        if a and cfg:
            b.update(agent_id=edit_id, name=a["name"], description=a.get("description") or "",
                     icon=a.get("icon") or "smart_toy", category=a.get("category") or "Général",
                     model_endpoint=cfg.model_endpoint, instructions=cfg.instructions, tool_ids=cfg.tool_ids,
                     knowledge_tables=cfg.knowledge_tables, temperature=cfg.temperature or 0.0,
                     max_iterations=cfg.max_iterations, handle=a.get("handle") or "",
                     persona=a.get("persona") or "", tagline=a.get("tagline") or "",
                     call_examples=a.get("call_examples") or [], aliases=a.get("aliases") or [])
            try:
                b["contract"] = dict(state.contracts().get(edit_id) or {})
            except Exception:  # noqa: BLE001 - table absente : fiche vide
                b["contract"] = {}
    st.session_state["builder"] = b
b = st.session_state["builder"]

st.title("Agent Builder")
st.caption(("Modification de « " + b["name"] + " »") if b["agent_id"] else "Nouvel agent")

# -- Copilote de conception (agents nouveaux uniquement) ---------------------
if not b["agent_id"]:
    with st.expander(":material/auto_awesome: Décrire votre agent en langage naturel",
                     expanded=not b.get("ai_result")):
        st.caption("Le copilote explore les données avec vos droits, choisit parmi les outils publiés et "
                   "pré-remplit les 6 étapes. Rien n'est enregistré sans votre action.")
        req = st.text_area("Votre besoin", key="ai_request", height=110,
                           placeholder="Ex. : Je veux un agent qui explique les résultats des contrôles qualité "
                                       "et résume les anomalies par dimension.")
        scope = st.text_input("Périmètre de données (facultatif, catalog.schema)", key="ai_scope",
                              placeholder="dataops_dev.ai_studio")
        if st.button("Générer le brouillon", type="primary", key="ai_go"):
            repo = state.repository()
            try:
                with st.spinner("Le copilote analyse votre besoin et explore les données..."):
                    res = state.build_designer().design(req, scope.strip() or None)
                b.update(res.draft)
                b["step"] = 0
                b["ai_result"] = {"warnings": res.warnings, "hypotheses": res.hypotheses,
                                  "test_questions": res.test_questions, "latency_ms": res.latency_ms,
                                  "explored": [f"{e.tool_id}({', '.join(str(v) for v in e.arguments.values())}) : "
                                               f"{'ok' if e.status == 'succes' else e.error}" for e in res.events]}
                try:
                    repo.log_generation("agent", user.email, req, scope.strip() or None, s_cfg.default_model,
                                        proposal=res.raw_proposal, draft=res.draft, warnings=res.warnings,
                                        latency_ms=res.latency_ms)
                except Exception as e:  # noqa: BLE001
                    st.warning(f"Génération non journalisée : {e}")
                st.rerun()
            except Exception as e:  # noqa: BLE001
                st.error(f"Génération impossible : {e}")
                try:
                    repo.log_generation("agent", user.email, req or "", scope.strip() or None, s_cfg.default_model,
                                        status="erreur", error=str(e))
                except Exception:  # noqa: BLE001
                    pass

# -- Amélioration assistée (agents existants) ---------------------------------
FIELDS = ("name", "description", "icon", "category", "model_endpoint", "instructions", "tool_ids",
          "knowledge_tables", "temperature", "max_iterations")
if b["agent_id"]:
    with st.expander(":material/auto_fix_high: Améliorer cet agent avec l'IA",
                     expanded=st.session_state.pop("builder_improve", False) or bool(b.get("ai_improve"))):
        st.caption("Le copilote relit la configuration en cours, peut tenir compte des erreurs récentes de "
                   "l'agent et propose une version complète. Vous comparez puis appliquez ; l'enregistrement "
                   "crée une nouvelle version.")
        imp_req = st.text_area("Que voulez-vous améliorer ? (facultatif)", key="ai_improve_request", height=90,
                               placeholder="Ex. : réponses plus courtes avec un tableau, ajouter le profilage, "
                                           "mieux gérer les tables vides.")
        use_errors = st.checkbox("Tenir compte des erreurs récentes de l'agent", value=True, key="ai_improve_err")
        if st.button("Proposer des améliorations", type="primary", key="ai_improve_go"):
            repo = state.repository()
            current = {k: b[k] for k in FIELDS}
            try:
                signals = repo.recent_agent_errors(b["agent_id"]) if use_errors else []
                with st.spinner("Le copilote analyse l'agent..."):
                    res = state.build_designer().improve(current, imp_req, signals)
                from backend.agent_designer import config_diff
                b["ai_improve"] = {"draft": res.draft, "changes": res.changes, "warnings": res.warnings,
                                   "hypotheses": res.hypotheses, "test_questions": res.test_questions,
                                   "diff": config_diff(current, res.draft), "latency_ms": res.latency_ms,
                                   "signals": len(signals)}
                try:
                    repo.log_generation("amelioration", user.email, imp_req or "(amélioration générale)", b["agent_id"],
                                        s_cfg.default_model, proposal=res.raw_proposal, draft=res.draft,
                                        warnings=res.warnings, latency_ms=res.latency_ms)
                except Exception as e:  # noqa: BLE001
                    st.warning(f"Génération non journalisée : {e}")
                st.rerun()
            except Exception as e:  # noqa: BLE001
                st.error(f"Amélioration impossible : {e}")

        imp = b.get("ai_improve")
        if imp:
            st.markdown(f"**Proposition du copilote** ({imp['latency_ms'] / 1000:.1f} s, "
                        f"{imp['signals']} erreur(s) récente(s) prise(s) en compte)")
            for c in imp["changes"]:
                st.markdown(f"- {c}")
            for wmsg in imp["warnings"]:
                st.warning(wmsg)
            if not imp["diff"]:
                st.info("Aucune différence avec la configuration actuelle.")
            for d in imp["diff"]:
                if d["cle"] == "instructions":
                    import difflib
                    st.markdown("**Instructions**")
                    st.code("\n".join(difflib.unified_diff((d["actuel"] or "").splitlines(),
                                                           (d["propose"] or "").splitlines(),
                                                           "actuel", "propose", lineterm="")), language="diff")
                elif "ajouts" in d:
                    st.markdown(f"**{d['champ']}** : ajouts {d['ajouts'] or 'aucun'} · retraits {d['retraits'] or 'aucun'}")
                else:
                    st.markdown(f"**{d['champ']}** : `{d['actuel']}` devient `{d['propose']}`")
            if imp["hypotheses"]:
                st.markdown("**Hypothèses du copilote**")  # pas d'expander : déjà dans un expander
                for h in imp["hypotheses"]:
                    st.markdown(f"- {h}")
            c_ok, c_no = st.columns(2)
            if c_ok.button("Appliquer au brouillon", type="primary", key="ai_improve_apply", disabled=not imp["diff"]):
                b.update({k: v for k, v in imp["draft"].items() if k in FIELDS})
                b["ai_result"] = {"warnings": [], "hypotheses": imp["hypotheses"],
                                  "test_questions": imp["test_questions"], "latency_ms": imp["latency_ms"],
                                  "explored": []}
                b.pop("ai_improve", None)
                b["step"] = 5
                st.rerun()
            if c_no.button("Ignorer la proposition", key="ai_improve_drop"):
                b.pop("ai_improve", None)
                st.rerun()

ai = b.get("ai_result")
if ai:
    st.info(f"Brouillon généré par l'IA en {ai['latency_ms'] / 1000:.1f} s : relisez chaque étape, testez, "
            "puis enregistrez. Toute règle ou tout seuil proposé reste à valider par le responsable métier.")
    for wmsg in ai["warnings"]:
        st.warning(wmsg)
    if ai["hypotheses"] or ai["explored"]:
        with st.expander("Hypothèses et exploration du copilote"):
            for h in ai["hypotheses"]:
                st.markdown(f"- {h}")
            if ai["explored"]:
                st.caption("Outils appelés pendant la conception")
                for x in ai["explored"]:
                    st.caption(x)
st.progress((b["step"] + 1) / len(STEPS), text=f"Étape {b['step'] + 1}/{len(STEPS)} : {STEPS[b['step']]}")
nav = st.columns(len(STEPS))
for i, name in enumerate(STEPS):
    if nav[i].button(name, key=f"step_{i}", type="primary" if i == b["step"] else "secondary",
                     use_container_width=True):
        b["step"] = i
        st.rerun()


def errors_for(step: int) -> list[str]:
    e = []
    if step >= 0 and not b["name"].strip():
        e.append("Le nom est obligatoire.")
    if step >= 1 and not b["model_endpoint"]:
        e.append("Choisissez un modèle.")
    if step >= 2 and len(b["instructions"].strip()) < 20:
        e.append("Les instructions doivent faire au moins 20 caractères.")
    return e


with st.container(border=True):
    step = b["step"]
    if step == 0:
        from backend import personas as _p
        n1, n2, n3 = st.columns([2, 2, 3])
        b["name"] = n1.text_input("Prénom de l'agent", b["name"], max_chars=80, help="Ex. Margot")
        b["handle"] = n2.text_input("Nom d'appel (@)", b.get("handle") or _p.suggest_handle(b["name"]), max_chars=20,
                                    help="Tapé après @ dans le chat : minuscules sans accent, unique.")
        b["persona"] = n3.text_input("Rôle", b.get("persona") or "", max_chars=_p.MAX_PERSONA,
                                     help="Affiché après le prénom, ex. « la cartographe »")
        b["tagline"] = st.text_input("Accroche (liste @)", b.get("tagline") or "", max_chars=_p.MAX_TAGLINE,
                                     help="Une phrase à la 1re personne : ce que l'agent fait pour vous.")
        b["call_examples"] = [x for x in st.text_area(
            "Appelez-moi pour… (un exemple par ligne, 3 au plus)", "\n".join(b.get("call_examples") or []),
            height=90).splitlines() if x.strip()][:_p.MAX_EXAMPLES]
        st.caption(f"Aperçu : @{b['handle'] or '…'} · {_p.display(b) or '…'} · {_p.AI_BADGE}")
        _teams = state.teams()
        _in = [t for t in _teams if b.get("agent_id") and (b["agent_id"] in t["members"] or b["agent_id"] == t.get("lead_agent_id"))]
        if _in:
            st.caption("Équipe(s) : " + ", ".join(f"{t['name']} (@{t['handle']})" for t in _in))
        _can = [t for t in _teams if t.get("owner") == user.email or state.team_repository().is_admin(user.email)]
        _opts = [""] + [t["team_id"] for t in _can if t not in _in]
        b["join_team"] = st.selectbox("Rejoindre une équipe (facultatif)", _opts,
                                      index=_opts.index(b.get("join_team")) if b.get("join_team") in _opts else 0,
                                      format_func=lambda x: "—" if not x else next(
                                          f"Équipe {t['name']} (@{t['handle']})" for t in _can if t["team_id"] == x),
                                      help="L'agent devient membre ; l'équipe repasse en brouillon si vous n'êtes pas "
                                           "administrateur.")
        b["description"] = st.text_area("Description", b["description"], max_chars=500)
        c1, c2 = st.columns(2)
        b["icon"] = c1.selectbox("Icône", ICONS, index=ICONS.index(b["icon"]) if b["icon"] in ICONS else 0,
                                 format_func=lambda x: x.replace("_", " "))
        c1.markdown(f"Aperçu : :material/{b['icon']}:")
        b["category"] = c2.selectbox("Catégorie métier", CATEGORIES,
                                     index=CATEGORIES.index(b["category"]) if b["category"] in CATEGORIES else 0)
    elif step == 1:
        try:
            endpoints = state.chat_endpoints()
        except Exception as e:  # noqa: BLE001
            st.error(f"Liste des endpoints indisponible : {e}")
            endpoints = [b["model_endpoint"]]
        if b["model_endpoint"] not in endpoints:
            endpoints = [b["model_endpoint"]] + endpoints
        b["model_endpoint"] = st.selectbox("Endpoint Model Serving (chat, appel d'outils)", endpoints,
                                           index=endpoints.index(b["model_endpoint"]))
        c1, c2 = st.columns(2)
        b["temperature"] = c1.slider("Température", 0.0, 1.0, float(b["temperature"]), 0.05)
        b["max_iterations"] = c2.slider("Itérations maximales (outil + modèle)", 1, 12, int(b["max_iterations"]))
        st.caption("Seuls les endpoints prêts de type llm/v1/chat, visibles avec vos droits, sont proposés.")
    elif step == 2:
        b["instructions"] = st.text_area("Rôle et comportement de l'agent (prompt système)", b["instructions"],
                                         height=260, placeholder="Tu es un assistant qui ...")
        st.caption("Le cadre d'exécution (droits de l'utilisateur, tables autorisées, lecture seule) est ajouté automatiquement.")
    elif step == 3:
        all_tools = state.cached_tools()
        tools = [t for t in all_tools if t.category != "Flux"]
        pub = [t for t in tools if t.status == "publie"]
        labels = {t.tool_id: f"{t.name} ({t.tool_id})" for t in pub}
        current_agents = [t for t in b["tool_ids"] if str(t).startswith("agent:")]
        sel_tools = st.multiselect("Outils du Tool Catalog", list(labels), [t for t in b["tool_ids"] if t in labels],
                                   format_func=labels.get)
        st.markdown("**Flux Power Automate** (facultatif)")
        fx = [t for t in all_tools if flux_mod.is_flux(t)
              and (t.status == "publie" or (t.status == "brouillon" and t.owner == user.email))]
        flabels = {t.tool_id: f"{t.name} ({t.tool_id})" + (" · brouillon, inactif tant qu'il n'est pas publié"
                                                          if t.status != "publie" else "")
                   + (" · action confirmée par l'utilisateur" if t.requires_confirmation else "") for t in fx}
        sel_flux = st.multiselect("Flux utilisables par l'agent", list(flabels),
                                  [t for t in b["tool_ids"] if t in flabels], format_func=flabels.get)
        if sel_flux:
            st.caption("Les flux sont asynchrones : l'outil « Suivre une demande de flux » (flux_suivi) est ajouté "
                       "automatiquement pour lire les réponses.")
            sel_flux = sel_flux + (["flux_suivi"] if "flux_suivi" not in sel_flux else [])
        st.markdown("**Agents partenaires** (facultatif)")
        cand = [a for a in state.agents() if a["agent_id"] != b["agent_id"] and a["status"] == "publie"
                and not any(str(t).startswith("agent:") for t in (a.get("tool_ids") or []))]
        alabels = {f"agent:{a['agent_id']}": a["name"] for a in cand}
        for t in current_agents:
            alabels.setdefault(t, f"{t[6:]} (indisponible)")
        sel_agents = st.multiselect("Agents consultables : l'agent peut leur poser des questions et les relancer",
                                    list(alabels), current_agents, format_func=alabels.get)
        if sel_agents:
            st.caption("Un agent qui a des partenaires ne peut pas lui-même être consulté (pas de boucle). Au plus "
                       "6 échanges et 120 s par demande ; chaque partenaire garde ses outils, tables autorisées et "
                       "validations. Les actions soumises à validation humaine ne sont jamais exécutées par un autre agent.")
        b["tool_ids"] = sel_tools + sel_flux + sel_agents
        if not b["agent_id"]:
            st.caption("Graphique, indicateurs et rapport sont ajoutés automatiquement à tout nouvel agent.")
        for t in pub:
            if t.tool_id in b["tool_ids"]:
                st.markdown(f"- **{t.name}** : {t.description}")
        others = [t for t in tools if t.status != "publie"]
        if others:
            st.caption("Non disponibles dans le MVP : " + ", ".join(f"{t.tool_id} ({t.status})" for t in others))
    elif step == 4:
        st.write("Tables autorisées pour l'agent. Si la liste est vide, l'agent peut consulter toute table "
                 "accessible à l'utilisateur ; sinon describe_table, get_table_profile et execute_sql sont restreints à cette liste.")
        c1, c2, c3 = st.columns([2, 2, 1])
        from backend.config import data_scope
        dcat, dsch, _pre = data_scope()
        cat = c1.text_input("Catalogue", dcat)
        sch = c2.text_input("Schéma", dsch)
        if c3.button("Lister"):
            try:
                from tools.uc_tools import list_tables
                ctx_ = state.tool_context(max_rows=200, user_email="")   # mêmes valeurs qu'avant R3
                st.session_state["kb_tables"] = [t["table"] for t in list_tables(ctx_, cat, sch)["tables"]]
            except Exception as e:  # noqa: BLE001
                st.error(f"Lecture impossible avec vos droits : {e}")
        options = sorted(set(st.session_state.get("kb_tables", [])) | set(b["knowledge_tables"]))
        b["knowledge_tables"] = st.multiselect("Tables sélectionnées", options, b["knowledge_tables"])
        manual = st.text_input("Ajouter une table (catalog.schema.table)")
        if st.button("Ajouter") and manual.count(".") == 2:
            b["knowledge_tables"] = sorted(set(b["knowledge_tables"]) | {manual.strip()})
            st.rerun()
        # V1 L8 (FB60) : Workspace de rattachement et collections du Knowledge Center (droits de l'auteur)
        st.markdown("**Workspace et documents**")
        if "_ext_loaded" not in b:
            b["_ext_loaded"] = True
            try:
                _ext = state.agent_extensions().get(b["agent_id"]) if b.get("agent_id") else {}
            except Exception:  # noqa: BLE001
                _ext = {}
            b["workspace_key"] = _ext.get("workspace_key", "")
            b["kc_collections"] = _ext.get("collections", [])
        try:
            _keys = state.workspace_keys()
            _kc = state.knowledge_center()
            _cols = {c["collection_id"]: c["name"] for c in _kc.visible(user.email, _keys,
                                                                       state.knowledge_admin(user.email))}
        except Exception:  # noqa: BLE001
            _keys, _cols = [], {}
        _ws = [""] + _keys
        b["workspace_key"] = st.selectbox("Workspace de rattachement", _ws,
                                          index=_ws.index(b.get("workspace_key")) if b.get("workspace_key") in _ws else 0,
                                          format_func=lambda x: x or "Aucun (agent d'entreprise)")
        b["_kc_hidden"] = [c for c in b.get("kc_collections") or [] if c not in _cols]
        b["kc_collections"] = st.multiselect("Collections documentaires", list(_cols),
                                             [c for c in b.get("kc_collections") or [] if c in _cols],
                                             format_func=_cols.get,
                                             help="Seules vos collections accessibles sont proposées ; leur usage "
                                                  "en conversation arrive avec le lot L7b.")
    elif step == 5:
        from backend import agent_extensions as AX
        _rows = AX.classes(b["tool_ids"], {t.tool_id: t for t in state.cached_tools()})
        _sum = AX.summary(_rows)
        with st.expander(f"Classes d'écriture des outils : niveau maximal {_sum['classe_max']} — {_sum['libelle']}"):
            st.dataframe(_rows, hide_index=True, use_container_width=True)
            if _sum["validation_humaine"]:
                st.caption("Au moins un outil M3 : chaque action engageante passera par le Centre de décisions.")
        c = contracts_mod.normalize(b.get("contract"), b["knowledge_tables"])
        st.write("La fiche contrat décrit l'agent comme un produit : pour qui, sur quelles données, avec quelles "
                 "limites et sous quelle responsabilité métier. Elle est versionnée et repasse « à valider » à "
                 "chaque modification.")
        d1, d2, d3 = st.columns([2, 3, 2])
        doms = [""] + contracts_mod.DOMAINES
        c["domaine"] = d1.selectbox("Domaine", doms, index=doms.index(c["domaine"]),
                                    format_func=lambda x: x or "— choisir —")
        c["responsable_metier"] = d2.text_input("Responsable métier (e-mail)", c["responsable_metier"],
                                                help="Data Owner ou Data Steward qui répond du périmètre de l'agent.")
        c["date_revue"] = d3.date_input("Prochaine revue", c["date_revue"] or contracts_mod.default_review_date(),
                                        format="DD/MM/YYYY")
        c["perimetre"] = st.text_area("Périmètre métier : ce que fait l'agent et pour qui", c["perimetre"],
                                      max_chars=contracts_mod.MAX_TEXT, height=90)
        c["donnees"] = st.text_area("Données lues (une par ligne ; prérempli avec les tables autorisées)",
                                    c["donnees"], max_chars=contracts_mod.MAX_TEXT, height=90)
        c["limites"] = st.text_area("Limites connues et cas à ne pas traiter", c["limites"],
                                    max_chars=contracts_mod.MAX_TEXT, height=90)
        specs = {t.tool_id: t for t in state.cached_tools()}
        acts = contracts_mod.derive_actions(b["tool_ids"], specs)
        st.markdown("**Actions possibles** (déduites des outils choisis)")
        st.caption(" · ".join(
            f"{x['id'][6:] if x['type'] == 'agent' else x['id']}"
            + (" (agent consulté)" if x["type"] == "agent" else " (écriture" + (", validée par l'utilisateur)"
                                                                                if x["validation"] else ")")
               if x["ecriture"] else "") for x in acts) or "Aucun outil.")
        b["contract"] = {**c, "actions": acts}
        miss = contracts_mod.missing(c)
        st.progress(contracts_mod.completeness(c), text=f"Fiche complète à {round(contracts_mod.completeness(c) * 100)} %")
        if miss:
            st.caption("À compléter : " + ", ".join(miss) + ". Une fiche incomplète n'empêche pas l'enregistrement.")
    else:
        errs = errors_for(5)
        if errs:
            for e in errs:
                st.warning(e)
        else:
            cfg = AgentConfig(agent_id=b["agent_id"] or "brouillon-" + user.email, version=0, name=b["name"],
                              model_endpoint=b["model_endpoint"], instructions=b["instructions"],
                              tool_ids=b["tool_ids"], knowledge_tables=b["knowledge_tables"],
                              temperature=b["temperature"], max_iterations=b["max_iterations"])
            if ai and ai.get("test_questions"):
                st.markdown("**Questions de test suggérées par le copilote**")
                for q in ai["test_questions"]:
                    st.markdown(f"- {q}")
            st.markdown("**Test de l'agent (non enregistré dans l'historique)**")
            render_chat(cfg, key="builder", persist=False, category=b["category"])

c1, c2, c3, c4 = st.columns(4)
if c1.button("Précédent", disabled=b["step"] == 0):
    b["step"] -= 1
    st.rerun()
if c2.button("Suivant", disabled=b["step"] == len(STEPS) - 1):
    errs = errors_for(b["step"])
    if errs:
        st.warning(" ".join(errs))
    else:
        b["step"] += 1
        st.rerun()


def save(status: str, submit: bool = False):
    """Enregistre en brouillon ; submit=True soumet ensuite la version au responsable du domaine (phase 2)."""
    errs = errors_for(5)
    if errs:
        st.warning(" ".join(errs))
        return
    meta = {k: b.get(k) for k in ("name", "description", "icon", "category", "handle", "persona", "tagline",
                                   "call_examples", "aliases")}
    cfg = {k: b[k] for k in ("model_endpoint", "instructions", "tool_ids", "knowledge_tables",
                             "temperature", "max_iterations")}
    repo = state.repository()
    try:
        if b["agent_id"]:
            v = repo.save_version(b["agent_id"], meta, cfg, user.email, status)
            st.success(f"Version {v} enregistrée ({status}).")
        else:
            b["agent_id"] = repo.create_agent(meta, cfg, user.email, status)
            st.success(f"Agent créé ({status}).")
        try:
            specs = {t.tool_id: t for t in state.cached_tools()}
            ctr = {**contracts_mod.normalize(b.get("contract"), b["knowledge_tables"]),
                   "actions": contracts_mod.derive_actions(b["tool_ids"], specs)}
            declared = any(ctr[k] for k in ("domaine", "perimetre", "limites", "responsable_metier"))
            cv = state.contract_repository().save(b["agent_id"], ctr, user.email) if declared else None
            if cv:
                st.success(f"Fiche contrat version {cv} enregistrée (à valider).")
        except Exception as e:  # noqa: BLE001
            st.warning(f"Agent enregistré, mais la fiche contrat n'a pas pu l'être : {e}")
        if submit:
            try:
                _, warns = state.publication_service().submit(b["agent_id"], user.email)
                st.success("Agent soumis pour publication : il sera publié après validation par le responsable "
                           "de son domaine (page Validation).")
                for w in warns:
                    st.warning(w)
            except Exception as e:  # noqa: BLE001
                st.error(f"Agent enregistré en brouillon, mais non soumis : {e}")
        if b.get("join_team"):
            try:
                _t = next(t for t in state.teams() if t["team_id"] == b["join_team"])
                state.team_repository().save({**_t, "members": _t["members"] + [b["agent_id"]],
                                              "primary": _t["primary"] + [b["agent_id"]]}, user.email,
                                             note=f"Ajout de {b['name']} depuis Agent Builder")
                st.success(f"{b['name']} a rejoint l'équipe {_t['name']}.")
                b["join_team"] = ""
            except Exception as e:  # noqa: BLE001
                st.warning(f"Agent enregistré, mais l'ajout à l'équipe a échoué : {e}")
        if b.get("workspace_key") or b.get("kc_collections"):
            try:
                _keys = state.workspace_keys()
                _vis = [c["collection_id"] for c in state.knowledge_center().visible(
                    user.email, _keys, state.knowledge_admin(user.email))]
                _hid = b.get("_kc_hidden") or []        # collections attachées hors de vos droits : conservées
                state.agent_extensions().save(b["agent_id"], b.get("workspace_key", ""),
                                              (b.get("kc_collections") or []) + _hid, user.email, _vis + _hid, _keys)
            except Exception as e:  # noqa: BLE001
                st.warning(f"Agent enregistré, mais pas son rattachement Workspace / collections : {e}")
        state.refresh_data()
    except Exception as e:  # noqa: BLE001
        st.error(f"Enregistrement impossible : {e}")


if c3.button("Enregistrer en brouillon"):
    save("brouillon")
if c4.button("Enregistrer et soumettre", type="primary",
             help="La publication est validée par le responsable du domaine indiqué dans la fiche contrat."):
    save("brouillon", submit=True)
