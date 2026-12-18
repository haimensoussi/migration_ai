"""Lot 3 : Transformation Center (views/transformation.py, ui/transformation_center_ui.py, ui/eia_architect_ui.py).

Memes services du Core que Streamlit : TransformationService, transformation_center (portes VR), mesh_architect
(AG10), org_designer (AG09), business_skills. Les graphes Graphviz du Core sont rendus au format SmartArt (React Flow).
Toute ecriture est une decision du proprietaire du plan, confirmee cote React ; les regles restent dans le Core.
"""
from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from react_poc.api import host as H
from react_poc.api.migration_routes import _eia_repo, ok, session

router = APIRouter(prefix="/api/tc")

# EIA Factory L01 : vocabulaire de demonstration fourni par un Sector Pack (aucun vocabulaire dans le Core).
# Enregistre au chargement des routes du Transformation Center (inclus au demarrage de l'App).
from backend import sector_packs as _SP  # noqa: E402
from backend.packs.demo_vocabulary import PACK as _VOCAB  # noqa: E402

_SP.register(_VOCAB)
ITEM_STATUS = {"propose": "Propos\u00e9", "valide": "Valid\u00e9", "rejete": "Rejet\u00e9"}
ST_LABEL = {"fait": "Fait", "en_cours": "En cours", "a_faire": "\u00c0 faire", "lot_b2": "Lot B2"}


def _errors() -> tuple:
    from backend import transformation as T
    from backend.eia import mesh_architect as ma
    from backend.eia import org_designer as od
    from backend.eia.contracts import ContractError
    return (T.TransformationError, ma.MeshError, od.OrgError, ContractError, ValueError, PermissionError, KeyError)


def _do(label: str, fn: Callable[[], Any]) -> Any:
    """Regle du Core refusee : 400 avec le message d'origine ; service indisponible : 503."""
    try:
        return fn()
    except HTTPException:
        raise
    except _errors() as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, f"{label} : {e}") from e


def _svc():
    return _do("Transformation Center indisponible", H.transformation_service)


def _ws_role(sess: H.UserSession, p: dict) -> tuple[str | None, Any]:
    """E : rôle de l'utilisateur dans le Workspace auquel appartient le moteur technique (None si aucun)."""
    from react_poc.api import ws_scope
    wid = str((p.get("context") or {}).get("workspace_id") or "")
    if not wid:
        return None, None
    try:
        m = H.factory_service().find(wid)
    except Exception:  # noqa: BLE001
        return None, None
    return (ws_scope.role(sess, m), m) if m is not None else (None, None)


def _plan(sess: H.UserSession, pid: str, owner: bool = False, allow: str = "") -> dict:
    """Lecture : propriétaire, administrateur ou membre du Workspace du moteur (E).
    Écriture (owner=True) : propriétaire ; un rôle du Workspace autorisé pour `allow` (ex. architecture) aussi."""
    from backend.factory import workspace_members as WM
    try:
        p = _svc().get(pid, sess.email, sess.is_admin())
    except Exception as first:  # noqa: BLE001 - non propriétaire : membre du Workspace ?
        p = _do("Lecture du plan impossible", lambda: _svc().get(pid, sess.email, True))
        if _ws_role(sess, p)[0] is None:
            raise HTTPException(400, str(first)) from first
    if owner and (p.get("owner") or "").lower() != sess.email.lower():
        role, _m = _ws_role(sess, p)
        if not (allow and WM.can(role, allow)):
            raise HTTPException(403, WM.refusal(role, allow or "valider") if role else
                                "Seul le propri\u00e9taire du plan le modifie et d\u00e9cide.")
    return p


def _catalog(sess: H.UserSession) -> dict:
    from backend import transformation as T
    return T.platform_catalog(sess.agents(), list(H.cached_tools()), sess.teams())


def _wk(sess: H.UserSession) -> str:
    aw = sess.active_workspace()
    return aw.workspace.key if aw else ""


def _short(t: str) -> str:
    return str(t).split(".")[-1]


# --- Graphes du Core au format SmartArt (elements, parent, liens) ---------------------------------------------------
def heritage_art(d: dict | None) -> dict | None:
    if not d:
        return None
    ok_t = [t for t in d.get("tables", []) if "erreur" not in t]
    names = {t["table"] for t in ok_t}
    links = []
    for l in d.get("liens_probables") or []:
        a, b = l["de"].rsplit(".", 1)[0], l["vers"].rsplit(".", 1)[0]
        if a in names and b in names and a != b:
            links.append({"de": _short(a), "vers": _short(b), "libelle": l["de"].rsplit(".", 1)[1]})
    return {"id": "heritage", "type": "smartart", "forme": "relation", "titre": "Cartographie du patrimoine",
            "elements": [{"texte": _short(t["table"]), "detail": f"{t.get('lignes')} lignes"} for t in ok_t], "liens": links}


def org_art(chart: dict) -> dict | None:
    nodes = chart.get("nodes") or {}
    if len(nodes) <= 1:
        return None
    parent = {b: a for a, b in chart.get("edges") or []}
    label = lambda k: nodes[k]["nom"] if k == "root" else f"{nodes[k]['nom']} ({nodes[k]['type']})"  # noqa: E731
    return {"id": "to-be", "type": "smartart", "forme": "hierarchie", "titre": "Organigramme de la cible", "liens": [],
            "elements": [{"texte": label(k), "detail": ITEM_STATUS.get(n.get("statut") or "", "existant"),
                          **({"parent": label(parent[k])} if k in parent and parent[k] in nodes else {})}
                         for k, n in nodes.items()]}


def mesh_art(mesh: dict) -> dict:
    root = mesh.get("entreprise") or "Entreprise"
    els = [{"texte": root}]
    for x in mesh["domaines"]:
        els.append({"texte": f"Domaine {x['nom']}", "detail": f"{len(x['tables'])} table(s)", "parent": root})
        els += [{"texte": p["nom"], "detail": p["type"], "parent": f"Domaine {x['nom']}"} for p in x["data_products"]]
    return {"id": "mesh", "type": "smartart", "forme": "hierarchie", "titre": "D\u00e9coupage Data Mesh", "elements": els, "liens": []}


def eia_art(eia: dict) -> dict:
    els = [{"texte": "HAKIM", "detail": "superviseur"}]
    for e in eia.get("equipes", []):
        els.append({"texte": e["nom"], "detail": f"chef @{e['chef_handle']}", "parent": "HAKIM"})
        els += [{"texte": eia["agents"][k].get("nom", k), "detail": eia["agents"][k].get("categorie", ""), "parent": e["nom"]}
                for k in e.get("membres", []) if k in eia["agents"]]
    return {"id": "eia", "type": "smartart", "forme": "hierarchie", "titre": "Architecture EIA", "elements": els, "liens": []}


# --- Lecture complete d'un plan -------------------------------------------------------------------------------------
@router.get("/plans/{pid}")
def plan_view(pid: str, sess: H.UserSession = Depends(session)):
    from backend import provenance as PV
    from backend import transformation as T
    from backend import transformation_center as TC
    from backend.eia import mesh_architect as ma
    from backend.eia import team_builder as tb
    svc, me = _svc(), sess.email
    plan = _plan(sess, pid)
    items = _do("Lecture des \u00e9l\u00e9ments impossible", lambda: svc.items(pid, me, sess.is_admin()))
    catalog = _catalog(sess)
    steps = svc.progress(plan, items, catalog)
    try:
        arch = _eia_repo(sess).current_architecture(pid)
    except Exception:  # noqa: BLE001 - table absente : pas encore d'architecture (comme Streamlit)
        arch = None
    stages = ma.stages(plan, arch)
    try:
        gates = TC.gate_statuses(sess.decision_center(), pid)
    except Exception:  # noqa: BLE001
        gates = {}
    d = plan.get("discovery")
    cands = tb.kpi_candidates(d) if d else []
    s = H.settings()
    pend = sum(1 for i in items if i["status"] == "propose")
    eia = (arch or {}).get("eia") or {}
    return ok({
        "plan": plan, "items": items, "proprietaire": (plan.get("owner") or "").lower() == me.lower(),
        "etapes": [{**ph, "statut_libelle": ST_LABEL.get(ph["statut"], ph["statut"])} for ph in stages],
        "onglets": TC.tab_states(stages, gates),
        "prochaine_action": T.next_action(steps) + (f" \u2014 {pend} \u00e9l\u00e9ment(s) en attente de votre d\u00e9cision." if pend else ""),
        "coherence": svc.coherence(items), "perimetre": T.perimeter_args(plan["context"], s.catalog, s.schema),
        "asis": T.asis_summary(d, items), "cartographie": heritage_art(d),
        "provenance_decouverte": PV.for_discovery(d) if d else None,
        "lecture_ag10": ma.insights(d, cands) if d else None,
        "opportunites": T.opportunities(items), "cible": org_art(T.org_chart(items, plan["name"], catalog)),
        "ecarts": svc.gaps(items, catalog), "suivi": svc.tracking(items, catalog),
        "architecture": arch, "mesh_graphe": mesh_art(arch["mesh"]) if arch and arch.get("mesh") else None,
        "eia_graphe": eia_art(eia) if eia.get("agents") else None,
        "ref": {"contexte": T.CONTEXT_FIELDS, "types": T.ITEM_LABELS, "pluriels": T.ITEM_PLURALS, "cible": list(T.TARGET_TYPES),
                "modes": T.MODES, "niveaux": list(T.LEVELS), "priorites": list(T.PRIORITIES),
                "categories": T.OPPORTUNITY_CATEGORIES, "suivi": T.TRACK_LABELS, "max_tables": T.MAX_TABLES,
                "regle_priorite": T.PRIORITY_RULE, "statuts": ITEM_STATUS}})


class NameBody(BaseModel):
    name: str


@router.post("/plans")
def plan_create(body: NameBody, sess: H.UserSession = Depends(session)):
    return ok(_do("Cr\u00e9ation impossible", lambda: _svc().create(body.name, sess.email)))


class FieldsBody(BaseModel):
    fields: dict


@router.put("/plans/{pid}/context")
def plan_context(pid: str, body: FieldsBody, sess: H.UserSession = Depends(session)):
    """F64 : cadrage."""
    _plan(sess, pid, owner=True)
    return ok(_do("Enregistrement impossible", lambda: _svc().set_context(pid, sess.email, body.fields)))


# --- F66 : perimetre et decouverte (droits de l'utilisateur, aucune ligne lue) -------------------------------------
@router.get("/catalogs")
def catalogs(sess: H.UserSession = Depends(session)):
    from backend.providers.catalog import catalog_ops
    dp = sess.providers().data
    ops = catalog_ops(dp)
    return ok(_do("Liste des catalogues impossible", lambda: ops.catalog_kinds() if ops is not None else
                  {c: "" for c in dp.list_catalogs()}))


@router.get("/catalogs/{cat}/schemas")
def schemas(cat: str, sess: H.UserSession = Depends(session)):
    dp = sess.providers().data
    return ok(sorted(s for s in _do("Liste des sch\u00e9mas impossible", lambda: dp.list_schemas(cat)) if s != "information_schema"))


@router.get("/catalogs/{cat}/schemas/{sch}/tables")
def tables(cat: str, sch: str, sess: H.UserSession = Depends(session)):
    dp = sess.providers().data
    rows = _do("Liste des tables impossible", lambda: dp.list_tables(cat, sch, details=True))
    return ok(sorted(({"nom": t["name"], "commentaire": t.get("comment") or ""} for t in rows), key=lambda x: x["nom"]))


@router.post("/plans/{pid}/discover")
def plan_discover(pid: str, body: dict, sess: H.UserSession = Depends(session)):
    from backend import transformation as T
    cat, sch, sel = str(body.get("catalog") or ""), str(body.get("schema") or ""), list(body.get("tables") or [])
    if not sel or len(sel) > T.MAX_TABLES:
        raise HTTPException(400, f"S\u00e9lectionnez de 1 \u00e0 {T.MAX_TABLES} tables.")
    _plan(sess, pid, owner=True)
    svc, me = _svc(), sess.email

    def run():
        svc.set_perimeter(pid, me, cat, sch, sel)
        dp = sess.providers().data                    # R6 : identite de l'utilisateur
        svc.set_discovery(pid, me, T.discover(T.provider_lister(dp), dp, cat, sch, prefix=None, tables=sel,
                                              tags=T.provider_tags(dp)))
        return {"ok": True}
    return ok(_do("D\u00e9couverte impossible", run))


@router.put("/plans/{pid}/notes")
def plan_notes(pid: str, body: FieldsBody, sess: H.UserSession = Depends(session)):
    _plan(sess, pid, owner=True)
    return ok(_do("Enregistrement impossible", lambda: _svc().set_business_notes(pid, sess.email, body.fields)))


# --- F72 et F69 : decisions sur les elements, opportunites ---------------------------------------------------------
class DecideBody(BaseModel):
    status: str
    note: str = ""


@router.post("/plans/{pid}/items/{iid}/decide")
def item_decide(pid: str, iid: str, body: DecideBody, sess: H.UserSession = Depends(session)):
    if body.status not in ITEM_STATUS:
        raise HTTPException(400, "Statut : propose, valide ou rejete.")
    _plan(sess, pid, owner=True)
    _do("D\u00e9cision impossible", lambda: _svc().decide(pid, iid, sess.email, body.status, body.note))
    return ok({"ok": True})


class ManyBody(BaseModel):
    ids: list[str]
    status: str


@router.post("/plans/{pid}/items/decide-many")
def items_decide(pid: str, body: ManyBody, sess: H.UserSession = Depends(session)):
    if body.status not in ITEM_STATUS or not body.ids:
        raise HTTPException(400, "S\u00e9lection vide ou statut inconnu.")
    _plan(sess, pid, owner=True)
    return ok({"n": _do("D\u00e9cision impossible", lambda: _svc().decide_many(pid, sess.email, body.ids, body.status))})


@router.put("/plans/{pid}/opportunities/{iid}")
def opp_update(pid: str, iid: str, body: FieldsBody, sess: H.UserSession = Depends(session)):
    _plan(sess, pid, owner=True)
    return ok(_do("Modification impossible", lambda: _svc().update_opportunity(pid, sess.email, iid, body.fields)))


@router.post("/plans/{pid}/opportunities")
def opp_add(pid: str, body: FieldsBody, sess: H.UserSession = Depends(session)):
    _plan(sess, pid, owner=True)
    el = {**body.fields, "type": "cas_usage"}
    return ok(_do("Ajout impossible", lambda: _svc().propose(pid, sess.email, [el], origin="utilisateur")))


# --- F72 portes VR, F126 partage, F74 Find Skills ------------------------------------------------------------------
@router.post("/plans/{pid}/gates/{vr}")
def gate_submit(pid: str, vr: str, sess: H.UserSession = Depends(session)):
    from backend import transformation_center as TC
    from backend.eia import mesh_architect as ma
    plan = _plan(sess, pid, owner=True)
    center = _do("Decision Center indisponible", sess.decision_center)
    try:
        arch = _eia_repo(sess).current_architecture(pid)
    except Exception:  # noqa: BLE001
        arch = None
    states = TC.tab_states(ma.stages(plan, arch), TC.gate_statuses(center, pid))
    return ok(_do("Soumission impossible", lambda: TC.submit_gate(center, plan, states, vr, sess.email, workspace_key=_wk(sess))))


@router.post("/plans/{pid}/share")
def share_discovery(pid: str, sess: H.UserSession = Depends(session)):
    from backend import provenance as PV
    from backend.runtime.artifacts import ArtifactStore
    plan = _plan(sess, pid, owner=True)
    d = plan.get("discovery")
    if not d:
        raise HTTPException(400, "Lancez d'abord la d\u00e9couverte.")
    prov, wk = PV.for_discovery(d), _wk(sess)
    summary = {"plan": plan.get("name"), "tables": [t.get("full_name") or t.get("name") or t.get("table") for t in d.get("tables", [])][:200],
               "constats": d.get("findings", [])[:50], "provenance": prov}
    return ok(_do("Partage impossible", lambda: ArtifactStore(H.app_providers().data, H.settings().full_name).share(
        kind="decouverte", title=f"D\u00e9couverte \u2014 {plan.get('name')}", owner=sess.email, payload=summary,
        workspace_key=wk, visibility="workspace" if wk else "prive", nature=prov["nature"], source_ref=f"plan:{pid}")))


@router.get("/skills")
def find_skills(need: str = "", sess: H.UserSession = Depends(session)):
    from backend import business_skills as BS
    from tools.catalog import BUILTIN_TOOLS
    specs = list(H.cached_tools())
    known = {s.tool_id for s in specs}
    specs += [t for t in BUILTIN_TOOLS if t.tool_id not in known]
    out = {"skills": BS.business_view({s.tool_id for s in specs}, "technique" if sess.is_admin() else "metier"), "proposition": None}
    if need.strip():
        out["proposition"] = _do("Find Skills", lambda: BS.find_skills(need, specs, sess.agents(), sess.teams()))
    return ok(out)

# --- F127 a F131 : architecture (memoire EIA sous l'identite de l'utilisateur) ------------------------------------
def _arch(sess: H.UserSession, pid: str, owner: bool = True, allow: str = "") -> tuple[dict, dict, Any]:
    plan = _plan(sess, pid, owner=owner, allow=allow)
    if not plan.get("discovery"):
        raise HTTPException(400, "Lancez d'abord la d\u00e9couverte (onglet Data Discovery).")
    repo = _do("M\u00e9moire EIA indisponible", lambda: _eia_repo(sess))
    try:
        arch = repo.current_architecture(pid)
    except Exception:  # noqa: BLE001 - table absente : pas encore d'architecture (comme Streamlit)
        arch = None
    return plan, arch, repo


def _cands(plan: dict) -> list[dict]:
    from backend.eia import team_builder as tb
    return tb.kpi_candidates(plan["discovery"])


class EntBody(BaseModel):
    entreprise: str = ""


@router.post("/plans/{pid}/mesh")
def mesh_propose(pid: str, body: EntBody, sess: H.UserSession = Depends(session)):
    """F127 : decoupage Data Mesh propose par AG10 et enregistre en brouillon ; ou recalcule s'il est en brouillon."""
    from backend.eia import mesh_architect as ma
    plan, arch, repo = _arch(sess, pid, allow="architecture")       # E : contributeur autorisé (proposition)
    d, c = plan["discovery"], _cands(plan)
    if arch is None:
        ent = (body.entreprise or plan["name"][:60]).strip() or "Entreprise"
        return ok({"arch_id": _do("Proposition impossible", lambda: repo.save_architecture(pid, ent, ma.propose_mesh(d, c, ent), sess.email))})
    if arch["status"] != "brouillon":
        raise HTTPException(400, "D\u00e9coupage valid\u00e9 : rouvrez-le avant de le recalculer.")
    _do("Proposition impossible", lambda: repo.update_architecture(
        arch["arch_id"], "mesh", ma.propose_mesh(d, c, arch["mesh"]["entreprise"]), sess.email))
    return ok({"arch_id": arch["arch_id"]})


class MeshEdit(BaseModel):
    op: str                       # move | rename | merge
    table: str = ""
    domaine: str = ""             # cle du domaine cible (move), domaine a renommer (rename), a conserver (merge)
    nom: str = ""                 # nouveau domaine (move vers __new__) ou nouveau nom (rename)
    absorber: str = ""            # merge : domaine absorbe


@router.post("/plans/{pid}/mesh/edit")
def mesh_edit(pid: str, body: MeshEdit, sess: H.UserSession = Depends(session)):
    """F128 : deplacer une table, renommer ou fusionner des domaines (decoupage en brouillon seulement)."""
    from backend.eia import mesh_architect as ma
    plan, arch, repo = _arch(sess, pid, allow="architecture")       # E : contributeur autorisé (brouillon)
    if arch is None or arch["status"] != "brouillon":
        raise HTTPException(400, "Le d\u00e9coupage n'est modifiable qu'en brouillon.")
    m, d, c = arch["mesh"], plan["discovery"], _cands(plan)
    if body.op == "move":
        new = lambda: ma.move_table(m, d, c, body.table, body.nom if body.domaine == "__new__" else body.domaine)  # noqa: E731
    elif body.op == "rename":
        new = lambda: ma.rename_domain(m, d, c, body.domaine, body.nom)  # noqa: E731
    elif body.op == "merge":
        if body.domaine == body.absorber:
            raise HTTPException(400, "Choisissez deux domaines diff\u00e9rents.")
        new = lambda: ma.merge_domains(m, d, c, body.domaine, body.absorber)  # noqa: E731
    else:
        raise HTTPException(400, "Op\u00e9ration : move, rename ou merge.")
    _do("Modification impossible", lambda: repo.update_architecture(arch["arch_id"], "mesh", new(), sess.email))
    return ok({"ok": True})


# Transitions autorisees, identiques aux boutons de Streamlit (valider, rouvrir, retirer)
TRANSITIONS = {("brouillon", "mesh_valide"), ("mesh_valide", "brouillon"), ("mesh_valide", "eia_valide"),
               ("eia_valide", "mesh_valide"), ("eia_valide", "retiree"), ("deployee", "retiree")}


class StatusBody(BaseModel):
    status: str


@router.post("/plans/{pid}/arch/status")
def arch_status(pid: str, body: StatusBody, sess: H.UserSession = Depends(session)):
    """F129 et F128 : valider, rouvrir le decoupage ou l'architecture, retirer l'architecture."""
    _, arch, repo = _arch(sess, pid)
    if arch is None:
        raise HTTPException(400, "Aucune architecture pour ce plan.")
    if (arch["status"], body.status) not in TRANSITIONS:
        raise HTTPException(400, f"Transition impossible : {arch['status']} vers {body.status}.")
    if body.status == "eia_valide" and not (arch.get("eia") or {}).get("agents"):
        raise HTTPException(400, "Concevez d'abord l'architecture EIA.")
    _do("Changement de statut impossible", lambda: repo.set_architecture_status(arch["arch_id"], body.status, sess.email))
    return ok({"status": body.status})


@router.get("/eia-ref")
def eia_ref(sess: H.UserSession = Depends(session)):
    from backend import teams as TM
    from backend.eia import agent_models as am
    from backend.eia import mesh_architect as ma
    return ok({"filieres": list(TM.FILIERES), "mutualisables": [{"code": x, "nom": am.CATEGORIES[x]["nom"]} for x in ma.SHAREABLE]})


class DesignBody(BaseModel):
    filiere: str = "Transverse"
    mutualiser: list[str] = []
    reutiliser: bool = True


@router.post("/plans/{pid}/eia/design")
def eia_design(pid: str, body: DesignBody, sess: H.UserSession = Depends(session)):
    """F130 : conception et optimisation de l'EIA par AG10 (decoupage valide)."""
    from backend.eia import mesh_architect as ma
    plan, arch, repo = _arch(sess, pid, allow="architecture")       # E : contributeur autorisé (conception)
    if arch is None or arch["status"] != "mesh_valide":
        raise HTTPException(400, "Validez d'abord le d\u00e9coupage Data Mesh.")
    agents = sess.agents()
    taken = [a.get("handle") for a in agents] + [t.get("handle") for t in sess.teams()]
    prefix = ""                                  # D : noms d'appel pr\u00e9fix\u00e9s par le Workspace
    wid = str(((plan or {}).get("context") or {}).get("workspace_id") or "")
    if wid:
        try:
            m = H.factory_service().find(wid)
            prefix = m.name if m else ""
        except Exception:  # noqa: BLE001 - registre illisible : nommage historique
            prefix = ""
    _do("Conception impossible", lambda: repo.update_architecture(arch["arch_id"], "eia", ma.design_eia(
        arch["mesh"], mutualiser=body.mutualiser, filiere=body.filiere, owner=sess.email, taken=taken, existing=agents,
        reuse=body.reutiliser, handle_prefix=prefix), sess.email))       # la WorkforceSpec (colonne workforce) n'est pas touchee
    return ok({"ok": True})


@router.get("/plans/{pid}/eia/agents/{key}")
def eia_agent(pid: str, key: str, sess: H.UserSession = Depends(session)):
    """F130 : fiche d'un agent et instructions generees."""
    from backend.eia import org_designer as od
    _, arch, _r = _arch(sess, pid, owner=False)
    eia = (arch or {}).get("eia") or {}
    a = (eia.get("agents") or {}).get(key)
    if a is None:
        raise HTTPException(404, f"Agent introuvable : {key}")
    return ok({"agent": a, "instructions": od.instructions(a, eia)})


# --- EIA Factory L01 : WorkforceSpec (contrat central), stockee dans la colonne workforce de l'architecture --------
# La conception EIA (colonne eia) reste figee apres sa validation ; la WorkforceSpec et ses Skills vivent a cote et
# restent pilotables apres validation et deploiement (decision utilisateur, option A).
WF_STATUSES = ("mesh_valide", "eia_valide", "deployee")


class WorkforceBody(BaseModel):
    objectifs: list[dict] = []


def _wf_doc(arch: dict | None, spec: dict, skills: list[dict]) -> dict:
    """MIG01 : remplace la spec et les Skills en conservant la version en préparation et l'historique."""
    from backend.eia import workforce_versions as wv
    w = wv.normalize((arch or {}).get("workforce"))
    w.update(spec=spec, skills=list(skills or []))
    return w


def _built_doc(arch: dict | None, spec: dict, skills: list[dict], user: str) -> dict:
    """Nouvelle conception : si une version est ACTIVE (pilotée), la nouvelle passe en préparation (décision 5)."""
    from backend.eia import workforce_versions as wv
    w = wv.normalize((arch or {}).get("workforce"))
    if (w["spec"] or {}).get("statut") == "active":
        return wv.stage(w, spec, user)
    return _wf_doc(arch, spec, skills)


def _wf(arch: dict | None) -> tuple[dict | None, list[dict]]:
    w = (arch or {}).get("workforce") or {}
    return w.get("spec"), list(w.get("skills") or [])


def _save_wf(repo, arch: dict, spec: dict, skills: list[dict], user: str) -> bool:
    """Enregistre la WorkforceSpec ; injecte les Skills dans la conception EIA seulement tant qu'elle est modifiable.

    Renvoie True si les instructions des agents de la conception ont ete mises a jour (avant validation de l'EIA).
    """
    from backend.eia import skills_engine as se
    _do("Enregistrement impossible", lambda: repo.update_architecture(
        arch["arch_id"], "workforce", _wf_doc(arch, spec, skills), user))
    if arch["status"] != "mesh_valide" or not skills:
        return False
    _do("Enregistrement impossible", lambda: repo.update_architecture(
        arch["arch_id"], "eia", se.apply_to_eia(arch.get("eia") or {}, spec, skills), user))
    return True


@router.get("/plans/{pid}/workforce")
def workforce_get(pid: str, sess: H.UserSession = Depends(session)):
    """WorkforceSpec enregistree (aucun recalcul) et ecarts de contrat."""
    from backend.eia import workforce_spec as ws
    _, arch, _r = _arch(sess, pid, owner=False)
    spec, skills = _wf(arch)
    if not spec:
        return ok({"workforce": None, "ecarts": [], "skills": []})
    return ok({"workforce": spec, "ecarts": ws.validate(spec, {t.tool_id for t in H.cached_tools()} | _builtin_ids()),
               "skills": skills, "conception_figee": arch["status"] != "mesh_valide"})


def _builtin_ids() -> set[str]:
    from tools.catalog import BUILTIN_TOOLS
    return {t.tool_id for t in BUILTIN_TOOLS}


@router.post("/plans/{pid}/workforce")
def workforce_build(pid: str, body: WorkforceBody, sess: H.UserSession = Depends(session)):
    """Construit (ou reutilise si les entrees n'ont pas change) la WorkforceSpec a partir de la conception AG10."""
    from backend.eia import workforce_spec as ws
    plan, arch, repo = _arch(sess, pid)
    if arch is None or arch["status"] not in WF_STATUSES or not (arch.get("eia") or {}).get("agents"):
        raise HTTPException(400, "Concevez d'abord l'EIA (AG10) sur un d\u00e9coupage Data Mesh valid\u00e9.")
    prev, skills = _wf(arch)
    spec = _do("WorkforceSpec impossible", lambda: ws.build(
        plan_id=pid, discovery=plan["discovery"], mesh=arch["mesh"], eia=arch["eia"], objectives=body.objectifs,
        owner=sess.email, previous=prev,
        workspace_id=str((plan.get("context") or {}).get("workspace_id") or "")))   # C03 : Workspace racine
    ecarts = ws.validate(spec, {t.tool_id for t in H.cached_tools()} | _builtin_ids())
    if not spec.get("reutilisee"):
        _do("Enregistrement impossible", lambda: repo.update_architecture(
            arch["arch_id"], "workforce", _built_doc(arch, spec, skills, sess.email), sess.email))
    return ok({"workforce": spec, "ecarts": ecarts})


# --- EIA Factory L02 : Dynamic Business Skills et routage minimal -------------------------------------------------
class SkillsBody(BaseModel):
    generer_avec_modele: bool = False      # False : brouillons deterministes (origine deduite), aucun appel modele


@router.post("/plans/{pid}/workforce/skills")
def workforce_skills(pid: str, body: SkillsBody, sess: H.UserSession = Depends(session)):
    """Recherche, reutilise, adapte ou genere les Skills des employes (toutes a valider) et les injecte dans l'EIA."""
    from backend.eia import skills_engine as se
    from backend.runtime.artifacts import ArtifactStore
    _, arch, repo = _arch(sess, pid)
    wf_spec, prev_skills = _wf(arch)
    if arch is None or arch["status"] not in WF_STATUSES or not wf_spec:
        raise HTTPException(400, "Construisez d'abord la WorkforceSpec sur un d\u00e9coupage Data Mesh valid\u00e9.")
    store = ArtifactStore(H.app_providers().data, H.settings().full_name)
    known = {t.tool_id for t in H.cached_tools()} | _builtin_ids()
    existing = _do("Registre des Skills indisponible", lambda: se.SkillRegistry(store).skills(sess.email, sess.workspace_keys()))
    llm = sess.llm() if body.generer_avec_modele else None
    spec, skills, journal = _do("Affectation des Skills impossible", lambda: se.equip(
        wf_spec, existing, known, llm=llm, model=H.settings().default_model if llm else "", auteur=sess.email))
    prev = {f"{s['skill_id']}@{s['version']}": s for s in prev_skills if s.get("statut") != "a_valider"}
    skills = [prev.get(f"{s['skill_id']}@{s['version']}", s) for s in skills]   # decisions humaines conservees
    injected = _save_wf(repo, arch, spec, skills, sess.email)
    from backend.eia import workforce_spec as ws
    return ok({"journal": journal, "skills": skills, "ecarts": ws.validate(spec, known), "injectees": injected})


class SkillDecisionBody(BaseModel):
    decision: str                          # valide | retire
    motif: str = ""


@router.post("/plans/{pid}/workforce/skills/{skill_id}/decision")
def workforce_skill_decision(pid: str, skill_id: str, body: SkillDecisionBody, sess: H.UserSession = Depends(session)):
    """Decision humaine du proprietaire sur une Skill : validee (publiee au registre, reutilisable) ou retiree."""
    import datetime as _dt
    from backend.eia import skills_engine as se
    from backend.runtime.artifacts import ArtifactStore
    _, arch, repo = _arch(sess, pid)
    wf_spec, skills = _wf(arch)
    cur = next((s for s in skills if s.get("skill_id") == skill_id), None)
    if arch is None or arch["status"] not in WF_STATUSES or not wf_spec or cur is None:
        raise HTTPException(404, "Skill introuvable pour ce plan.")
    now = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    try:
        new = se.decide(cur, body.decision, sess.email, body.motif, now)
    except se.SkillError as e:
        raise HTTPException(400, str(e)) from e
    aw = sess.active_workspace()
    if new["statut"] == "valide" or cur["statut"] == "valide":      # registre : publication ou masquage du retrait
        _do("Registre des Skills indisponible", lambda: se.SkillRegistry(ArtifactStore(
            H.app_providers().data, H.settings().full_name)).publish(new, sess.email, aw.workspace.key if aw else ""))
    skills = [new if s is cur else s for s in skills]
    injected = _save_wf(repo, arch, wf_spec, skills, sess.email)
    return ok({"skill": new, "injectees": injected})


class RouteBody(BaseModel):
    demande: str
    domaine: str | None = None


@router.post("/plans/{pid}/workforce/route")
def workforce_route(pid: str, body: RouteBody, sess: H.UserSession = Depends(session)):
    """Apercu du routage minimal (aucun appel modele, aucune execution)."""
    from backend.eia import workforce_routing as wr
    _, arch, _r = _arch(sess, pid, owner=False)
    spec, _skills = _wf(arch)
    if not spec or not body.demande.strip():
        raise HTTPException(400, "WorkforceSpec et demande requises.")
    return ok(wr.route(body.demande, spec, body.domaine))


# --- EIA Factory L03 : Workforce Assessment, simulation what-if, execution deterministe ----------------------------
@router.get("/plans/{pid}/workforce/assessment")
def workforce_assessment(pid: str, version: str = "active", sess: H.UserSession = Depends(session)):
    """14 dimensions mesurees et portes non compensatoires (aucun score global).

    A9 : version=preparation évalue la version en préparation (tests avant activation, l'active est inchangée)."""
    from backend.eia import workforce_assessment as wa
    plan, arch, _r = _arch(sess, pid, owner=False)
    spec, skills = _wf(arch)
    if version == "preparation":
        spec = ((arch or {}).get("workforce") or {}).get("preparation")
        if not spec:
            raise HTTPException(400, "Aucune version en préparation.")
    if not spec:
        raise HTTPException(400, "Construisez d'abord la WorkforceSpec.")
    return ok(wa.assess(spec, {t.tool_id for t in H.cached_tools()} | _builtin_ids(),
                        discovery=(plan or {}).get("discovery"), skills=skills))


class SimulateBody(BaseModel):
    periodes: list[str]
    valeurs: list[float]
    horizon: int
    scenarios: list[dict]
    metrique: str = ""
    objectif: str | None = None            # max | min : choix d'un scenario (comparaison, pas un solveur)
    total_min: float | None = None
    total_max: float | None = None


@router.post("/workforce/simulate")
def workforce_simulate(body: SimulateBody, sess: H.UserSession = Depends(session)):
    """Simulation d'hypotheses saisies sur la prevision de reference (L1, aucun appel modele)."""
    from backend.eia import simulation as sim
    from backend.eia.forecast import ForecastError
    try:
        res = sim.simulate(body.periodes, body.valeurs, body.horizon, body.scenarios, metric=body.metrique)
        if body.objectif:
            res["choix"] = sim.choose(res, body.objectif, body.total_min, body.total_max)
    except (sim.SimulationError, ForecastError) as e:
        raise HTTPException(400, str(e)) from e
    return ok(res)


class ExecuteBody(BaseModel):
    demande: str
    domaine: str | None = None
    entrees_calcul: dict = {}              # {capacite: {"compute": id, "args": {...}, "hypotheses": [...]}}
    validations: list[str] = []            # missions N2/N3 approuvees par l'utilisateur


@router.post("/plans/{pid}/workforce/execute")
def workforce_execute(pid: str, body: ExecuteBody, sess: H.UserSession = Depends(session)):
    """Execution deterministe : reutilisation, dedoublonnage et SkillCompute (L1). Aucun agent ni action reelle."""
    from backend.eia import deliverables as dl
    from backend.eia import workforce_executor as wx
    from backend.runtime.artifacts import ArtifactStore
    _, arch, _r = _arch(sess, pid, owner=False)
    spec, _skills = _wf(arch)
    if not spec or not body.demande.strip():
        raise HTTPException(400, "WorkforceSpec et demande requises.")
    aw = sess.active_workspace()
    reg = dl.DeliverableRegistry(ArtifactStore(H.app_providers().data, H.settings().full_name))
    return ok(_do("Ex\u00e9cution impossible", lambda: wx.execute(
        body.demande, spec, user=sess.email, workspace_keys=sess.workspace_keys(), registry=reg,
        compute_inputs=body.entrees_calcul, approvals=body.validations, domain=body.domaine,
        workspace_key=aw.workspace.key if aw else "")))


class DeployBody(BaseModel):
    selection: list[str]


@router.post("/plans/{pid}/deploy")
def deploy(pid: str, body: DeployBody, sess: H.UserSession = Depends(session)):
    """F131 : AG09 cree en brouillon les agents choisis, leurs chefs et equipes, puis controle les interactions."""
    from backend.eia import mesh_architect as ma
    from backend.eia import org_designer as od
    from react_poc.api import ws_scope
    plan, arch, repo = _arch(sess, pid)
    ws_scope.forget(sess, str(((plan or {}).get("context") or {}).get("workspace_id") or ""))  # A2 : périmètre change
    if arch is None or arch["status"] != "eia_valide":
        raise HTTPException(400, "Validez d'abord l'architecture EIA.")
    eia = arch["eia"]
    deployable = {k for k, a in eia["agents"].items() if a.get("deployable")}
    sel = [k for k in body.selection if k in deployable]
    if not sel:
        raise HTTPException(400, "S\u00e9lectionnez au moins un agent d\u00e9ployable.")
    res = _do("D\u00e9ploiement impossible", lambda: od.deploy(eia, sel, H.repository(), H.team_repository(), sess.email))
    checks = ma.verify(eia, res, sess.agents(force=True), sess.teams(force=True))
    _do("Enregistrement impossible", lambda: repo.update_architecture(
        arch["arch_id"], "deployment", {**res, "selection": sel, "controles": checks}, sess.email))
    if res.get("statut") != "brouillon":
        raise HTTPException(400, f"\u00c9chec partiel : {res.get('erreur')}. {res.get('suite') or ''}".strip())
    _do("Changement de statut impossible", lambda: repo.set_architecture_status(arch["arch_id"], "deployee", sess.email))
    return ok({**res, "controles": checks})


# --- MIG01 / MIG04 / MIG06 : versions de la WorkforceSpec, objectifs, autopilote HAKIM ------------------------------
def _need_wf(arch: dict | None) -> dict:
    from backend.eia import workforce_versions as wv
    if arch is None or arch["status"] not in WF_STATUSES or not (arch.get("workforce") or {}).get("spec"):
        raise HTTPException(400, "Construisez d'abord la WorkforceSpec.")
    return wv.normalize(arch["workforce"])


def _put_wf(repo, arch: dict, w: dict, user: str) -> None:
    _do("Enregistrement impossible", lambda: repo.update_architecture(arch["arch_id"], "workforce", w, user))
    arch["workforce"] = w


def _versioned(fn: Callable[[], Any]) -> Any:
    from backend.eia import objectives as ob
    from backend.eia import workforce_versions as wv
    from backend.eia.autopilot import AutopilotError
    try:
        return fn()
    except (wv.VersionError, ob.ObjectiveError, AutopilotError, PermissionError) as e:
        raise HTTPException(400, str(e)) from e


@router.get("/plans/{pid}/workforce/employees/{eid}")
def workforce_employee(pid: str, eid: str, equipe_kpi: str = "sales", sess: H.UserSession = Depends(session)):
    """Fiche AI Employee : fiche de poste, Business Expertise Profile et Business Autonomy Profile (calculés, aucun appel
    modèle). Les définitions KPI viennent de la configuration d'équipe quand elle existe ; sinon elles restent des
    hypothèses à faire valider."""
    from backend.eia import autonomy as au
    from backend.eia import autopilot_service as aps
    from backend.eia import expertise as ex
    plan, arch, _r = _arch(sess, pid, owner=False)
    w = _need_wf(arch)
    spec = w["spec"]
    emp = next((e for e in spec["employes"] if e["id"] == eid), None)
    if emp is None:
        raise HTTPException(404, "AI Employee introuvable.")
    try:
        from tools.eia_kpi_tools import _team
        defs = {k["id"]: {**k, "label": k.get("label")} for k in _team(equipe_kpi).kpis}
    except Exception:  # noqa: BLE001 - configuration absente : définitions KPI = hypothèses
        defs = {}
    prof = ex.build_profile(emp, discovery=(plan or {}).get("discovery"), kpi_defs=defs, skills=w["skills"],
                            objectives=spec.get("objectifs") or [])
    pol = _versioned(lambda: aps.policy_from_env()) or au.Policy()
    mine = lambda coll, key: [x for x in spec.get(coll) or [] if x.get(key) == eid]  # noqa: E731
    return ok({"employe": emp, "fiche_poste": emp.get("fiche_poste"), "expertise": prof,
               "autonomie": au.profile(emp, spec, pol), "missions": mine("missions", "employe"),
               "livrables": mine("livrables", "producteur"),
               "objectifs": [o for o in spec.get("objectifs") or [] if o["id"] in (emp.get("objectifs") or [])]})


@router.get("/plans/{pid}/workforce/versions")
def workforce_versions(pid: str, sess: H.UserSession = Depends(session)):
    from backend.eia import workforce_versions as wv
    _, arch, _r = _arch(sess, pid, owner=False)
    return ok(wv.summary(_need_wf(arch)))


@router.post("/plans/{pid}/workforce/migrate")
def workforce_migrate(pid: str, sess: H.UserSession = Depends(session)):
    """WorkforceSpec 1.x -> 2.0 : la 1.x est archivée (retour arrière possible), identifiants conservés."""
    from backend.eia import workforce_versions as wv
    _, arch, repo = _arch(sess, pid)
    w, migrated = wv.migrate(_need_wf(arch), sess.email)
    if migrated:
        _put_wf(repo, arch, w, sess.email)
    return ok({"migree": migrated, **wv.summary(w)})


@router.post("/plans/{pid}/workforce/activate")
def workforce_activate(pid: str, sess: H.UserSession = Depends(session)):
    """Active la version en préparation (ou la spec courante) si elle est conforme ; l'ancienne est archivée."""
    from backend.eia import workforce_spec as ws
    from backend.eia import workforce_versions as wv
    _, arch, repo = _arch(sess, pid)
    w = _need_wf(arch)
    known = {t.tool_id for t in H.cached_tools()} | _builtin_ids()
    if w["preparation"]:
        w = _versioned(lambda: wv.activate(w, sess.email, known))
    elif w["spec"].get("statut") != "active":
        errs = ws.validate(w["spec"], known)
        if errs:
            raise HTTPException(400, "Version non conforme : " + " ; ".join(errs[:5]))
        w = wv.stage(None, w["spec"], sess.email) | {"skills": w["skills"], "historique": w["historique"]}
    else:
        raise HTTPException(400, "Aucune version \u00e0 activer.")
    _put_wf(repo, arch, w, sess.email)
    return ok(wv.summary(w))


@router.post("/plans/{pid}/workforce/rollback")
def workforce_rollback(pid: str, sess: H.UserSession = Depends(session)):
    from backend.eia import workforce_versions as wv
    _, arch, repo = _arch(sess, pid)
    w = _versioned(lambda: wv.rollback(_need_wf(arch), sess.email))
    _put_wf(repo, arch, w, sess.email)
    return ok(wv.summary(w))


class EvolveBody(BaseModel):
    operations: list[dict]


@router.post("/plans/{pid}/workforce/evolve")
def workforce_evolve(pid: str, body: EvolveBody, sess: H.UserSession = Depends(session)):
    """A9 — AI Workforce Builder : ajouter un AI Employee existant, modifier, déplacer, changer de manager, retirer.

    Les opérations s'appliquent à la version en préparation (l'active continue de servir) ; tout ou rien, contrôle
    de conformité par ws.validate ; l'activation reste une décision séparée (/workforce/activate)."""
    from backend.eia import workforce_versions as wv
    _, arch, repo = _arch(sess, pid)
    w = _need_wf(arch)
    visible = {a["agent_id"]: a for a in sess.agents()
               if a.get("status") == "publie" or (a.get("owner") or "").lower() == sess.email.lower()}
    ops = []
    for op in body.operations:
        op = dict(op)
        if op.get("op") == "ajouter_agent":
            given = dict(op.get("agent") or {})
            a = visible.get(str(given.get("agent_id") or ""))
            if a is None:
                raise HTTPException(404, "AI Employee introuvable ou non visible (publié ou vous appartenant).")
            op["agent"] = {"agent_id": a["agent_id"], "nom": a.get("name"), "handle": a.get("handle") or "",
                           "description": a.get("tagline") or a.get("description") or "",
                           "template": given.get("template") or ""}
        ops.append(op)
    known = {t.tool_id for t in H.cached_tools()} | _builtin_ids()
    w = _versioned(lambda: wv.evolve(w, ops, sess.email, known))
    _put_wf(repo, arch, w, sess.email)
    return ok({**wv.summary(w), "ecart": wv.diff(w)})


@router.get("/plans/{pid}/workforce/diff")
def workforce_diff(pid: str, sess: H.UserSession = Depends(session)):
    """A9 — écart version en préparation / version active, organisation éditable et modèles (lecture seule)."""
    from backend.eia import agent_models as am
    from backend.eia import workforce_versions as wv
    _, arch, _r = _arch(sess, pid, owner=False)
    w = _need_wf(arch)
    base = w["preparation"] or w["spec"]
    org = {"version": base.get("version"), "statut": base.get("statut"),
           "equipes": [{k: t.get(k) for k in ("id", "nom", "handle", "manager", "membres")} for t in base["equipes"]],
           "employes": [{"id": e["id"], "nom": (e.get("identite") or {}).get("nom"),
                         "handle": (e.get("identite") or {}).get("handle"), "role": e.get("role") or "employe",
                         "equipes": e.get("equipes"), "autonomie": e.get("autonomie"), "agent_id": e.get("agent_id"),
                         "missions": len(e.get("missions") or [])} for e in base["employes"]]}
    return ok({**wv.summary(w), "ecart": wv.diff(w), "organisation": org,
               "modeles": [{"code": k, "nom": v["nom"]} for k, v in am.CATEGORIES.items()]})


class ObjectiveBody(BaseModel):
    objectif: dict


@router.post("/plans/{pid}/workforce/objectives")
def workforce_objective(pid: str, body: ObjectiveBody, sess: H.UserSession = Depends(session)):
    """Objectif saisi -> missions et livrables (employ\u00e9s choisis par capacit\u00e9) dans une version en pr\u00e9paration."""
    from backend.eia import objectives as ob
    from backend.eia import workforce_versions as wv
    _, arch, repo = _arch(sess, pid)
    w = _need_wf(arch)
    base = w["preparation"] or w["spec"]
    plan = _versioned(lambda: ob.decompose(body.objectif, base))
    w = wv.stage(w, ob.apply(base, plan), sess.email)
    _put_wf(repo, arch, w, sess.email)
    return ok({"objectif": plan["objectif"], "missions": plan["missions"], "non_couvert": plan["non_couvert"],
               "manager": plan["manager"], **wv.summary(w)})


@router.post("/plans/{pid}/workforce/objectives/{oid}/validate")
def workforce_objective_validate(pid: str, oid: str, sess: H.UserSession = Depends(session)):
    """D\u00e9cision humaine : seul un objectif valid\u00e9 est pilot\u00e9 par l'autopilote."""
    from backend.eia import autopilot as ap
    from backend.eia import workforce_versions as wv
    _, arch, repo = _arch(sess, pid)
    w = _need_wf(arch)
    hit = False
    for part in ("spec", "preparation"):
        if w[part] and any(o["id"] == oid for o in w[part].get("objectifs") or []):
            w[part] = _versioned(lambda p=part: ap.validate_objective(w[p], oid, sess.email))
            hit = True
    if not hit:
        raise HTTPException(404, "Objectif introuvable.")
    _put_wf(repo, arch, w, sess.email)
    return ok(wv.summary(w))


class TickBody(BaseModel):
    plan_ids: list[str]
    equipe_kpi: str = "sales"              # configuration d'\u00e9quipe qui d\u00e9finit les KPI (config/teams)
    job_id: int | None = None              # job autoris\u00e9 (AI_STUDIO_JOB_ALLOWLIST) propos\u00e9 en N3


@router.post("/autopilot/tick")
def autopilot_tick(body: TickBody, sess: H.UserSession = Depends(session)):
    """Route tick unique (job planifi\u00e9 ou d\u00e9clenchement manuel) : objectifs valid\u00e9s des versions actives."""
    from backend.eia import autonomy as au
    from backend.eia import autopilot as ap
    from backend.eia import autopilot_service as aps
    from backend.eia import deliverables as dl
    from backend.runtime.artifacts import ArtifactStore
    if not body.plan_ids or len(body.plan_ids) > 10:
        raise HTTPException(400, "De 1 \u00e0 10 plans par d\u00e9clenchement.")
    if body.job_id is not None and body.job_id not in aps.job_allowlist():
        raise HTTPException(403, "Job hors de la liste blanche (AI_STUDIO_JOB_ALLOWLIST).")
    specs, repo = [], None
    for pid in body.plan_ids:
        if sess.email.lower() in aps.autopilot_principals():   # job planifié : lecture du plan, jamais de modification
            _do("Lecture du plan impossible", lambda p=pid: _svc().get(p, sess.email, True))
            repo = _do("M\u00e9moire EIA indisponible", lambda: _eia_repo(sess))
            arch = _do("Architecture illisible", lambda p=pid: repo.current_architecture(p))
        else:
            _, arch, repo = _arch(sess, pid)
        specs.append(_need_wf(arch)["spec"])
    ctx = sess.tool_context()
    fetch = _do("KPI indisponibles", lambda: aps.kpi_fetcher(ctx, body.equipe_kpi))
    aw = sess.active_workspace()
    res = _do("Autopilote indisponible", lambda: ap.tick(
        specs, fetch_for=lambda s: fetch, user=sess.email, ledger=au.TickLedger(repo),
        policy=aps.policy_from_env() or au.Policy(),
        registry=dl.DeliverableRegistry(ArtifactStore(H.app_providers().data, H.settings().full_name)),
        action_center=sess.action_center(), job_action={"job_id": body.job_id} if body.job_id else None,
        workspace_key=aw.workspace.key if aw else "", verifier=aps.job_verifier(getattr(ctx, "jobs", None))))
    return ok(res)
