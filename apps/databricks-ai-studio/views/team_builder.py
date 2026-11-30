"""Team Builder (EIA Factory, étape 3) : découverte de la source -> proposition d'architecture -> déploiement.

La découverte réutilise celle du Transformation Center (plan existant ou nouveau périmètre). Chaque phase est
fermée par un contrôle AG08. Recette en mémoire ; seuls l'enregistrement du brouillon et la mise en service
écrivent, après confirmation, à votre nom.
"""
import pandas as pd
import streamlit as st

from backend import config as app_config
from backend import transformation as T
from backend import teams as TM
from backend.eia import org_designer as od
from backend.eia import store as es
from backend.eia import team_builder as tb
from backend.eia.adapters import SqlKpiSource
from ui import eia_ui as ui
from ui import state

st.title("Team Builder")
st.caption("La méta-équipe EIA Factory (AG01 découverte, AG10 architecture, AG09 déploiement, AG08 contrôles) "
           "projette une équipe d'agents sur vos données. KPI candidats et paramètres restent « à valider » ; aucun seuil "
           "n'est inventé. Rien n'est mis en service sans votre décision.")

try:
    w, sql, ident = state.user_session()
    me = ident.email
    repo = es.EiaRepository(es.SqlEiaStore(state.user_providers().data, state.settings().table))   # R5 : utilisateur
except Exception as e:  # noqa: BLE001
    st.error(f"Identité utilisateur indisponible : {e}")
    st.stop()
ui.flash()
scope = app_config.data_scope()

# V1 L6 (FB29-FB33) : trois modes, même brouillon, même organigramme et même test (TB1, TB2)
from ui import team_builder_modes as TBM  # noqa: E402

_mode = TBM.mode_selector()
if _mode == "manuel":
    TBM.manual_form(me)
    TBM.editor(me)
    st.stop()
if _mode == "modele":
    TBM.blueprint_form(me)
    TBM.editor(me)
    st.stop()
TBM.objective_form(me)          # mode IA : depuis un objectif (rapide) ou depuis la source (onglets ci-dessous)
TBM.editor(me)
K_DISC, K_OUT = "tb_discovery", "tb_out"


def _gates(gates: list) -> None:
    for g in gates:
        (st.success if g["reussi"] else st.error)(
            f"Contrôle AG08 · {g['phase']} : {'réussi' if g['reussi'] else 'échec'}")
        for b in g["bloquants"]:
            st.write(f"* Bloquant : {b}")
        for a in g["avertissements"]:
            st.write(f"* Avertissement : {a}")


def _run(upto: str, **kw) -> None:
    disc = st.session_state[K_DISC]
    with st.spinner("Exécution des agents et des contrôles…"):
        try:
            st.session_state[K_OUT] = tb.run(lambda: disc, SqlKpiSource(sql), upto=upto, data_scope=scope,
                                             owner=me, **kw)
        except tb.TeamBuilderError as e:
            st.error(str(e))


t1, t2, t3, t5, t4 = st.tabs(["1. Découverte de la source", "2. Proposition d'architecture", "3. Déploiement",
                              "4. Organigramme d'agents IA", "Équipes conçues"])

with t1:
    origin = st.radio("Source", ["Plan du Transformation Center", "Nouveau périmètre"], horizontal=True)
    if origin == "Plan du Transformation Center":
        with_disc = []
        try:
            svc = state.transformation_service()
            admin = state.team_repository().is_admin(me)
            with_disc = [p for p in (svc.get(x["plan_id"], me, admin) for x in svc.list_plans(me, admin))
                         if p.get("discovery")]
        except Exception as e:  # noqa: BLE001
            st.error(f"Lecture des plans impossible : {e}")
        if not with_disc:
            st.info("Aucun plan avec découverte. Lancez-la dans Transformation, ou choisissez un nouveau périmètre.")
        else:
            names = {p["plan_id"]: p["name"] for p in with_disc}
            pid = st.selectbox("Plan", list(names), format_func=names.get)
            plan = next(p for p in with_disc if p["plan_id"] == pid)
            st.caption(f"Découverte du {plan['discovery'].get('date')} : {plan['discovery'].get('perimetre')}")
            if st.button("Utiliser cette découverte", type="primary"):
                st.session_state[K_DISC] = plan["discovery"]
                _run("decouverte")
    else:
        cat = st.text_input("Catalogue", scope[0])
        sch = st.text_input("Schéma", scope[1])
        try:
            names_t = sorted(t["name"] for t in state.user_providers().data.list_tables(cat, sch))   # R8 (N3)
        except Exception as e:  # noqa: BLE001
            st.error(f"Liste des tables impossible : {e}")
            names_t = []
        sel = st.multiselect(f"Tables ({T.MAX_TABLES} au maximum)", names_t)
        st.caption("Structure et statistiques agrégées lues avec vos droits, sans lire de lignes.")
        if st.button("Lancer la découverte", type="primary", disabled=not sel or len(sel) > T.MAX_TABLES):
            with st.spinner("Profil des tables…"):
                try:
                    dp = state.user_providers().data   # R6 : contrat DataProvider, identité utilisateur
                    st.session_state[K_DISC] = T.discover(T.provider_lister(dp), dp, cat, sch, prefix=None, tables=sel)
                    _run("decouverte")
                except T.TransformationError as e:
                    st.error(str(e))
    out = st.session_state.get(K_OUT)
    if out:
        d = out["decouverte"]
        st.caption(f"{d['perimetre']} · {d['date']} · {d['avertissement']}")
        st.dataframe(pd.DataFrame(d["tables"]), hide_index=True, use_container_width=True)
        st.markdown("**KPI candidats (constats statistiques, à valider)**")
        st.dataframe(pd.DataFrame(out["kpi_candidats"]), hide_index=True, use_container_width=True)
        _gates(out["controles"][:1])

with t2:
    out = st.session_state.get(K_OUT)
    if not out or not out["controles"][0]["reussi"]:
        st.info("Terminez d'abord la découverte (contrôle AG08 réussi).")
    else:
        with st.form("tb_design"):
            team_id = st.text_input("Identifiant de l'équipe", placeholder="marketing_pilote")
            name = st.text_input("Nom de l'équipe", placeholder="Marketing (pilote)")
            obj_txt = st.text_area("Objectifs (un par ligne)", height=80)
            ids = [k["id"] for k in out["kpi_candidats"]]
            kpis = st.multiselect(f"KPI retenus ({tb.MAX_KPIS} au plus)", ids, default=ids[:tb.MAX_KPIS])
            if st.form_submit_button("Proposer l'architecture", type="primary"):
                params = dict(team_id=team_id.strip(), name=name.strip(), kpi_ids=kpis,
                              objectives=[x.strip() for x in obj_txt.splitlines() if x.strip()])
                st.session_state["tb_params"] = params
                _run("architecture", **params)
        out = st.session_state.get(K_OUT) or {}
        a = out.get("architecture")
        if a:
            st.markdown(f"**Modèle d'équipe** : {a['modele_equipe']} · modèles {' + '.join(a['modeles'])} · "
                        f"rôles {', '.join(a['roles'])}")
            for r in a["justification"]:
                st.write(f"* {r}")
            st.markdown("**À valider par le métier**")
            for r in a["a_valider"]:
                st.write(f"* {r}")
            with st.expander("Configuration générée"):
                st.json(a["config"])
            _gates(out["controles"][1:2])

with t3:
    out = st.session_state.get(K_OUT) or {}
    params = st.session_state.get("tb_params")
    ok_arch = len(out.get("controles") or []) > 1 and out["controles"][1]["reussi"]
    if not ok_arch or not params:
        st.info("Validez d'abord l'architecture (contrôle AG08 réussi).")
    else:
        if st.button("Lancer la recette (cycle complet en aperçu)", type="primary"):
            _run("deploiement", **params)
        out = st.session_state.get(K_OUT) or {}
        r = out.get("recette")
        if r:
            cols = st.columns(5)
            for col, (lab, key) in zip(cols, (("KPI exploitables", "kpi_exploitables"), ("Constats", "constats"),
                                              ("Prévisions fiables", "previsions_fiables"), ("Alertes", "alertes"),
                                              ("Requêtes KPI", "requetes_kpi"))):
                col.metric(lab, r.get(key))
            for adj in out["architecture"].get("ajustements") or []:
                st.warning(f"Ajustement AG09 : prévision retirée pour {', '.join(adj['previsions_retirees'])} ; "
                           f"prévisions retenues : {', '.join(adj['previsions']) or 'aucune'}")
            _gates(out["controles"][2:])
            row = tb.build(out["architecture"], out["controles"], r, me)
            ui.confirm_button("Enregistrer l'équipe en brouillon", "tb_save",
                              lambda: f"Brouillon enregistré : {repo.save_team_config(row)}", primary=True)

with t5:
    disc = st.session_state.get(K_DISC)
    out = st.session_state.get(K_OUT) or {}
    if not disc or not out.get("controles") or not out["controles"][0]["reussi"]:
        st.info("Terminez d'abord la découverte (contrôle AG08 réussi).")
    else:
        st.caption("Organigramme d'agents d'entreprise proposé à partir des données découvertes : HAKIM supervise, un chef "
                   "Team Manager (AG06) par équipe, des agents IA par catégorie EIA. Aperçu sans écriture ; le déploiement "
                   "crée les agents et les équipes en brouillon à votre nom (publication par un administrateur).")
        try:
            eia_ids = [""] + tb.teams(repo)
        except Exception:  # noqa: BLE001
            eia_ids = [""]
        with st.form("tb_org_form"):
            c1, c2 = st.columns(2)
            domain = c1.text_input("Domaine de données", placeholder="Marketing")
            filiere = c2.selectbox("Filière", TM.FILIERES)
            eia_team = st.selectbox("Équipe EIA de référence pour les outils eia_* (facultatif)", eia_ids,
                                    format_func=lambda x: x or "aucune")
            submitted = st.form_submit_button("Proposer l'organigramme", type="primary")
        if submitted:
            try:
                taken = [a.get("handle") for a in state.agents()] + [t.get("handle") for t in state.teams()]
                st.session_state["tb_org"] = od.propose(disc, tb.kpi_candidates(disc), domain=domain, filiere=filiere,
                                                        owner=me, eia_team_id=eia_team, taken=taken)
                st.session_state.pop("tb_org_result", None)
            except od.OrgError as e:
                st.error(str(e))
        org = st.session_state.get("tb_org")
        if org:
            ag = org["agents"]
            dep = [k for k, a in ag.items() if a["deployable"]]
            sel = st.multiselect("Agents à déployer", dep, default=dep,
                                 format_func=lambda k: f"{ag[k]['nom']} · {ag[k]['categorie_nom']} · @{ag[k]['handle']}")
            st.graphviz_chart(od.dot(org, sel), use_container_width=True)
            for e in org["equipes"]:
                st.markdown(f"**{e['nom']}** (@{e['handle']}) · chef @{e['chef_handle']} (Team Manager, AG06) · "
                            f"{len([k for k in e['membres'] if k in sel])} membre(s) retenu(s) · {e['mission']}")
            st.dataframe(pd.DataFrame([{
                "Agent": a["nom"], "Catégorie": f"{a['categorie']} {a['categorie_nom']}", "Appel": "@" + a["handle"],
                "Modèle": a["statut_modele"], "Mission": a["mission"],
                "Tables": ", ".join(t.split(".")[-1] for t in a["tables"]), "KPI": len(a["kpis"]),
                "Outils": ", ".join(a["outils"])} for a in ag.values()]), hide_index=True, use_container_width=True)
            for a in org["a_venir"]:
                st.caption(f"À venir : {a['nom']} ({a['categorie_nom']}) — {a['raison']}")
            for u in org["usine"]:
                st.caption(f"EIA Factory : {u['categorie_nom']} ({u['categorie']}, {u['statut_modele']}) — {u['role']}")
            for x in org["avertissements"]:
                st.write(f"* {x}")
            with st.expander("Instructions générées pour chaque agent"):
                for k in sel:
                    st.markdown(f"**{ag[k]['nom']}** (@{ag[k]['handle']})")
                    st.code(od.instructions(ag[k], org), language="markdown")

            def _deploy(org=org, sel=list(sel)) -> str:
                res = od.deploy(org, sel, state.repository(), state.team_repository(), me)
                st.session_state["tb_org_result"] = res
                state.refresh_data()
                if res["statut"] != "brouillon":
                    raise RuntimeError(f"Déploiement partiel : {res['erreur']}")
                return (f"{len(res['agents'])} agent(s) et {len(res['equipes'])} équipe(s) créés en brouillon. "
                        + res["suite"])

            ui.confirm_button(f"Créer {len(sel)} agent(s) et leurs équipes en brouillon", "tb_org_deploy", _deploy,
                              disabled=not sel, primary=True)
            res = st.session_state.get("tb_org_result")
            if res:
                (st.success if res["statut"] == "brouillon" else st.error)(
                    f"Déploiement : {res['statut']}" + (f" — {res['erreur']}" if res.get("erreur") else ""))
                if res["agents"]:
                    st.dataframe(pd.DataFrame(res["agents"]), hide_index=True, use_container_width=True)
                if res["equipes"]:
                    st.dataframe(pd.DataFrame(res["equipes"]), hide_index=True, use_container_width=True)
                st.caption(res["suite"])

with t4:
    try:
        rows = repo.team_configs()
    except Exception as e:  # noqa: BLE001
        st.error(f"Lecture impossible : {e}")
        rows = []
    if not rows:
        st.info("Aucune équipe conçue pour l'instant.")
    for r in rows:
        with st.container(border=True):
            st.markdown(f"**{r['name']}** (`{r['team_id']}` v{r['version']}) · {r['status']} · {' + '.join(r['models'])}")
            st.caption(f"{r['config_id']} · créé par {r['created_by']} le {r['created_at']}"
                       + (f" · décidé par {r['decided_by']}" if r.get("decided_by") else ""))
            missing = tb.deployable(r)
            for m in missing:
                st.write(f"* {m}")
            if r["status"] == "brouillon":
                ui.confirm_button("Mettre en service", f"tb_on_{r['config_id']}", disabled=bool(missing),
                                  action=lambda r=r: repo.set_team_config_status(
                                      r["config_id"], "en_service", me, tb.deployable(r)) or "Équipe mise en service.")
            if r["status"] in ("brouillon", "en_service"):
                ui.confirm_button("Retirer", f"tb_off_{r['config_id']}",
                                  action=lambda r=r: repo.set_team_config_status(r["config_id"], "retiree", me)
                                  or "Équipe retirée.")
