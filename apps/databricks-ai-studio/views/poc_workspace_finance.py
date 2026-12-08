"""POC UX — Accueil Workspace (Finance) : en-tête, 4 dimensions, Business Cockpit, Agent Mesh interactif, ressources, activités.

Sélection par défaut : le Workspace dont le nom ou le domaine contient « finance » ; sinon le Workspace actif. Aucun Workspace :
état vide guidé, aucune donnée fictive.
"""
import streamlit as st

from backend.factory import cockpits as CK
from backend.factory import portal_model as PM
from ui import denf_components as C
from ui import denf_mesh as MESH
from ui import denf_pages as P
from ui import denf_shell as S
from ui import state
from ui import workspace_header as WH

try:
    svc, reg = state.factory_service(), state.org_registry()
    workspaces = svc.workspaces()
    user = state.current_user().email
except Exception as e:  # noqa: BLE001
    st.error(f"Workspace Factory indisponible : {e}")
    st.stop()

ids = [w["workspace_id"] for w in workspaces]
if ids and st.session_state.get(WH.KEY) not in ids:
    fin = [w for w in workspaces if "finance" in f"{w['nom']} {w.get('domaine', '')}".lower()]
    st.session_state[WH.KEY] = (fin or workspaces)[0]["workspace_id"]
wid = st.session_state.get(WH.KEY) if ids else None
if not wid:
    S.begin(["Factory", "Workspace"], S.Context("Accueil Workspace"), user).markdown(
        C.empty_state("Aucun Workspace pour l'instant", "Créez-en un depuis le Factory Portal."), unsafe_allow_html=True)
    st.stop()

m = svc.engine.get(wid)
org = reg.find(m.org_ref)
model = PM.workspace_home(svc, wid, org)
# UX11 : noeud du mesh selectionne (valeur du composant en session) -> ressource du contexte HAKIM
picked0, names = st.session_state.get(f"dn_mesh_{wid}"), {}
if org and picked0:
    try:
        names = {n["id"]: n["name"] for n in MESH.payload(org)["nodes"]}
    except ValueError:
        names = {}
ctx = S.Context("Accueil Workspace", wid, m.name, resource=names.get(picked0), suggestions=["Résumer ce Workspace", "Quels KPI suivre ?", "Expliquer l'organisation des agents"])
main = S.begin([("Factory Portal", "views/poc_factory_portal.py"), (m.name, None)], ctx, user, workspaces)
with main:
    # Titre + sous-titre + boutons action
    st.markdown(P.workspace_banner(model["bandeau"]), unsafe_allow_html=True)
    S.action_links(P.ACTIONS)
    # 4 KPI (dimensions) horizontaux avec accents colors conformes a la charte
    dims = model["dimensions"]
    _DIM_CFG = {
        "Intelligence":  ("smart_toy",  "purple", "left"),
        "Donn\u00e9es":    ("database",   "green",  "left"),
        "Performances":  ("speed",      "green",  "left"),
        "Collaboration": ("groups",     "orange", "left"),
    }
    dim_tiles = ""
    for name, d in dims.items():
        ic, acc, side = _DIM_CFG.get(name, ("widgets", "green", "left"))
        dim_tiles += C.kpi_tile(name, d["valeur"], d.get("libelle", ""), acc, side, ic)
    # Arbitrage 4 : KPI du Business Cockpit calcules a l'ouverture (droits de l'utilisateur), une fois par Workspace
    key = f"dn_cockpit_{wid}"
    head, btn = st.columns([3, 1])
    head.markdown(C.section("Business Cockpit", "KPI disponibles \u00b7 statut \u00e0 valider"), unsafe_allow_html=True)
    if btn.button("Recalculer", key="dn_calc", use_container_width=True) or key not in st.session_state:
        if org:
            try:
                client = state.sql_result_cache(state.current_user().email, state.user_providers().data)
                with st.spinner("Calcul des KPI\u2026"):
                    st.session_state[key] = CK.business_cockpit(m, org, client)
            except Exception as e:  # noqa: BLE001 - erreur conservee : pas de nouvel essai a chaque rerun
                st.session_state[key] = {"kpis": [], "info": f"KPI indisponibles : {e}"}
        else:
            st.session_state[key] = CK.business_cockpit(m, None, None)
    res = st.session_state.get(key)
    st.markdown(P.business_kpi_tiles(res), unsafe_allow_html=True)
    st.markdown(C.section("Les 4 dimensions") + f'<div class="dn-grid">{dim_tiles}</div>', unsafe_allow_html=True)
    if res and res.get("kpis"):
        with st.expander("D\u00e9tail des KPI (sources, s\u00e9ries, statut)"):
            st.markdown(P.business_kpis(res), unsafe_allow_html=True)
    st.markdown(C.section("Agent Mesh", f"Manager principal : {model['principal']} · organisation conçue par AG10, à valider"
                          if model["principal"] else ""), unsafe_allow_html=True)
    data, picked = MESH.select(org, key=f"dn_mesh_{wid}")
    if data is None:
        st.markdown(C.empty_state("Organisation non générée", "L'EIA Architect (AG10) la conçoit à partir des données, depuis le Factory Portal."),
                    unsafe_allow_html=True)
    elif picked:   # UX06 : noeud clique -> page existante correspondante
        node = next(n for n in data["nodes"] if n["id"] == picked)
        target = MESH.NODE_PAGES.get(node["type"])
        c1, c2 = st.columns([3, 2])
        c1.markdown(f"**{C.esc(node['name'])}** \u00b7 {C.esc(node.get('role') or node['type'])} \u2014 contexte transmis \u00e0 HAKIM")
        if not (target and S._link(target[0], f"Ouvrir dans {target[1]}", ":material/open_in_new:", c2)):
            c2.caption("Pas de page d\u00e9di\u00e9e pour ce type de n\u0153ud.")
    dims2 = model["dimensions"]
    # Ressources en liste (style reference image DISCOVERY_02)
    intel = dims2.get("Intelligence", {}).get("valeur")
    collab = dims2.get("Collaboration", {}).get("valeur")
    # Cible None = pas de page existante pour cette ressource : ligne non cliquable plutot qu'un lien approximatif
    S.resource_links("Ressources", [("Sources de donn\u00e9es", len(m.sources), ":material/database:", None),
                                    ("Agents", intel, ":material/smart_toy:", "views/agent_catalog.py"),
                                    ("\u00c9quipes", collab, ":material/groups:", "views/equipes.py"),
                                    ("Capacit\u00e9s activ\u00e9es", len(m.caps()), ":material/extension:", None)])
    st.markdown(C.section("Activit\u00e9s") + C.activity_list(model["travaux"]), unsafe_allow_html=True)
