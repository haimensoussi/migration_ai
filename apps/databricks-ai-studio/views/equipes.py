"""Équipes d'agents : organigramme, création, gestion (publication réservée aux administrateurs)."""
import streamlit as st

from backend import personas, teams as T
from ui import state
from ui.catalog_cards import CARD_CSS, FILIERE_STYLE, card_html, team_footer
from ui.components import esc

PER_ROW = 4

user = state.current_user()
trepo = state.team_repository()
is_admin = trepo.is_admin(user.email)
agents = [a for a in state.agents() if a.get("status") != "archive"]
by_id = {a["agent_id"]: a for a in agents}
all_teams = state.teams()
STATUS = {"brouillon": "Brouillon", "publie": "Publiée", "archive": "Archivée"}

st.title("Équipes")
st.caption("Regroupez des agents autour d'une mission. @équipe envoie la question au chef d'équipe, qui consulte "
           "les membres et rend une synthèse. " + ("Vous êtes administrateur des équipes : vous pouvez publier."
                                                    if is_admin else "La publication est faite par un administrateur."))


def label(aid: str) -> str:
    a = by_id.get(aid)
    if not a:
        return f"(agent {aid[:8]} introuvable)"
    return f"@{a.get('handle') or '?'} · {personas.display(a)}" + ("" if a.get("status") == "publie" else " (brouillon)")


def team_form(prefix: str, team: dict | None) -> tuple[dict, str]:
    t = T.normalize(team or {})
    c1, c2, c3 = st.columns([3, 2, 2])
    name = c1.text_input("Nom de l'équipe", t["name"], max_chars=T.MAX_NAME, key=f"{prefix}_name",
                         help="Ex. Qualité des données")
    handle = c2.text_input("Nom d'appel (@)", t["handle"] if team else T.normalize({"name": name})["handle"],
                           max_chars=20, key=f"{prefix}_handle_{name if not team else ''}")
    filiere = c3.selectbox("Filière", T.FILIERES, index=T.FILIERES.index(t["filiere"]), key=f"{prefix}_fil")
    mission = st.text_input("Mission (une phrase, affichée dans la liste @)", t["mission"], max_chars=T.MAX_MISSION,
                            key=f"{prefix}_mission")
    d1, d2 = st.columns([3, 2])
    owner_h = d1.text_input("Responsable humain (Data Owner / Data Steward)", t["human_owner"],
                            placeholder="prenom.nom@sncf.fr — vide = à désigner", key=f"{prefix}_owner")
    icon = d2.selectbox("Icône", T.ICONS, index=T.ICONS.index(t["icon"]), key=f"{prefix}_icon",
                        format_func=lambda x: x.replace("_", " "))
    eligible = [a["agent_id"] for a in agents if not T.is_coordinator(a)]
    members = st.multiselect("Membres", eligible, default=[m for m in t["members"] if m in eligible],
                             format_func=label, key=f"{prefix}_members", max_selections=T.MAX_MEMBERS)
    primary = st.multiselect("Équipe principale de ces membres", members,
                             default=[m for m in (t["primary"] if team else members) if m in members],
                             format_func=label, key=f"{prefix}_primary",
                             help="L'équipe est affichée sur la fiche de ces agents.")
    coords = [a["agent_id"] for a in agents if T.is_coordinator(a)]
    choices = ["aucun", "existant", "nouveau"]
    cur = "existant" if t["lead_agent_id"] else "aucun"
    mode = st.radio("Chef d'équipe", choices, index=choices.index(cur), horizontal=True, key=f"{prefix}_mode",
                    format_func={"aucun": "Aucun (un seul membre)", "existant": "Agent coordinateur existant",
                                 "nouveau": "Créer un chef (brouillon à relire)"}.get)
    lead = None
    if mode == "existant":
        if coords:
            lead = st.selectbox("Coordinateur", coords, format_func=label, key=f"{prefix}_lead",
                                index=coords.index(t["lead_agent_id"]) if t["lead_agent_id"] in coords else 0)
        else:
            st.info("Aucun agent coordinateur : choisissez « Créer un chef ».")
    data = {"team_id": (team or {}).get("team_id"), "name": name, "handle": handle, "filiere": filiere,
            "mission": mission, "human_owner": owner_h, "icon": icon, "members": members, "primary": primary,
            "lead_agent_id": lead}
    n = T.normalize(data)
    shown = f"@{n['handle']} · Équipe {n['name'] or '…'} · {len(n['members'])} agent(s)"
    st.caption(f"Aperçu dans la liste @ : {shown} — {n['mission'] or 'mission à préciser'}")
    if mode == "nouveau" and len(members) < 2:
        st.caption("Un chef n'est utile qu'à partir de deux membres.")
    return data, mode


def do_save(data: dict, mode: str, publish: bool, publish_lead: bool) -> None:
    try:
        if mode == "nouveau":
            check = T.normalize({**data, "lead_agent_id": "en-creation"})
            errs = [e for e in T.validate(check, agents, all_teams) if "Chef d'équipe introuvable" not in e]
            if errs:
                raise ValueError(" ".join(errs))
            data = {**data, "lead_agent_id": trepo.create_lead(data, user.email)}
            state.refresh_data()
            if publish_lead and is_admin:
                state.publication_service().record(data["lead_agent_id"], user.email, "equipe",
                                                   f"Chef de l'équipe {data.get('name')} publié avec l'équipe")
        try:
            tid = trepo.save(data, user.email)
        except Exception:
            if mode == "nouveau":   # pas de chef orphelin si l'équipe n'a pas pu être créée
                state.repository().set_status(data["lead_agent_id"], "archive")
                state.refresh_data()
            raise
        msg = "Équipe enregistrée en brouillon."
        if publish:
            trepo.set_status(tid, "publie", user.email)
            msg = "Équipe enregistrée et publiée."
        state.refresh_data()
        st.session_state["team_flash"] = msg + (" Chef créé en brouillon : relisez-le dans Agent Builder."
                                                if mode == "nouveau" and not publish_lead else "")
        st.rerun()
    except (ValueError, PermissionError) as e:
        st.error(str(e))


if st.session_state.get("team_flash"):
    st.success(st.session_state.pop("team_flash"))

tab_org, tab_new, tab_mine = st.tabs(["Organigramme", "Créer une équipe", "Mes équipes"])

with tab_org:
    visible = [t for t in all_teams if t["status"] == "publie" or t.get("owner") == user.email or is_admin]
    _ws = state.active_workspace()             # V1 L2 : équipes du Workspace actif (filière du domaine + transverses)
    if _ws is not None and _ws.workspace.type != "ENTERPRISE":
        from backend.workspaces import WorkspaceService
        _tree = state.workspace_service().tree()
        visible = [t for t in visible if WorkspaceService.team_visible(t, _ws.workspace, _tree)]
        st.caption(f"Workspace : {_ws.workspace.name} — équipes de la filière et équipes transverses.")
    if not visible:
        st.info("Aucune équipe pour l'instant. Créez la première dans l'onglet « Créer une équipe ».")
    def team_details(n: dict):
        """Fiche d'une équipe : responsable, chef, membres et activité (calculée à l'ouverture seulement)."""
        st.markdown(f"`@{n['handle']}` · {n['filiere']} · {STATUS.get(n['status'], n['status'])}")
        st.write(n["mission"] or "_Mission à préciser._")
        st.caption("Responsable humain : " + (n["human_owner"] or "à désigner"))
        if n["lead_agent_id"]:
            st.markdown(f"Chef d'équipe : {label(n['lead_agent_id'])}")
        for m in n["members"]:
            a = by_id.get(m, {})
            st.markdown(f"- {label(m)}" + (f" — {a.get('tagline')}" if a.get("tagline") else ""))
        try:
            act = trepo.activity(([n["lead_agent_id"]] if n["lead_agent_id"] else []) + n["members"])
            rate = f"{100 * act['succes'] / act['appels']:.0f} %" if act["appels"] else "—"
            st.caption(f"30 derniers jours : {act['conversations']} conversation(s), {act['appels']} appel(s) "
                       f"d'outils, succès {rate}")
        except Exception:  # noqa: BLE001
            st.caption("Activité indisponible.")

    dialog = getattr(st, "dialog", None) or getattr(st, "experimental_dialog", None)
    tool_cats = {tl.tool_id: tl.category for tl in state.cached_tools()}
    st.markdown(CARD_CSS, unsafe_allow_html=True)
    opened = None
    for fil in T.FILIERES:
        group = [t for t in visible if (t.get("filiere") or "Transverse") == fil]
        if not group:
            continue
        st.subheader(fil)
        for start in range(0, len(group), PER_ROW):
            cols = st.columns(PER_ROW)
            for col, t in zip(cols, group[start:start + PER_ROW]):
                n = {**T.normalize(t), "status": t["status"], "filiere": fil}
                ids = ([n["lead_agent_id"]] if n["lead_agent_id"] else []) + n["members"]
                size = len(n["members"]) + (1 if n["lead_agent_id"] else 0)
                desc = f"@{n['handle']} · {size} agent(s) · " + (n["mission"] or "Mission à préciser.")
                tag = (f'<span class="ais-badge ais-{esc(t["status"])}">'
                       f'{esc(STATUS.get(t["status"], t["status"]))}</span>')
                with col:
                    st.markdown(card_html(f"Équipe {n['name']}", desc, None,
                                          team_footer([by_id.get(i, {}).get("tool_ids") for i in ids], tool_cats),
                                          tag, FILIERE_STYLE.get(fil)), unsafe_allow_html=True)
                    if st.button("Voir l'équipe", key=f"org_{t['team_id']}", use_container_width=True):
                        opened = n
    if opened is not None and dialog:
        dialog(f"Équipe {opened['name']}", width="large")(team_details)(opened)
    elif opened is not None:
        st.divider()
        st.markdown(f"### Équipe {opened['name']}")
        team_details(opened)

with tab_new:
    data, mode = team_form("new", None)
    c1, c2, c3 = st.columns([2, 2, 3])
    if c1.button("Enregistrer en brouillon", type="primary", key="new_save"):
        do_save(data, mode, False, False)
    if is_admin:
        pl = c3.checkbox("Publier aussi le chef créé", value=False, key="new_pl") if mode == "nouveau" else False
        if c2.button("Enregistrer et publier", key="new_pub"):
            do_save(data, mode, True, pl)

with tab_mine:
    mine = [t for t in all_teams if t.get("owner") == user.email or is_admin]
    if not mine:
        st.info("Vous n'avez pas encore d'équipe.")
    else:
        tid = st.selectbox("Équipe", [t["team_id"] for t in mine], key="mine_sel",
                           format_func=lambda x: next(f"Équipe {t['name']} (@{t['handle']}) — {STATUS[t['status']]}"
                                                      for t in mine if t["team_id"] == x))
        team = next(t for t in mine if t["team_id"] == tid)
        data, mode = team_form(f"edit_{tid}", team)
        b1, b2, b3, b4 = st.columns(4)
        if b1.button("Enregistrer", type="primary", key=f"es_{tid}"):
            do_save(data, mode, False, False)
        if is_admin and team["status"] != "publie" and b2.button("Publier", key=f"ep_{tid}"):
            try:
                trepo.set_status(tid, "publie", user.email)
                state.refresh_data()
                st.session_state["team_flash"] = "Équipe publiée."
                st.rerun()
            except (ValueError, PermissionError) as e:
                st.error(str(e))
        if team["status"] == "publie" and b3.button("Retirer (brouillon)", key=f"er_{tid}"):
            trepo.set_status(tid, "brouillon", user.email)
            state.refresh_data()
            st.rerun()
        if b4.button("Archiver", key=f"ea_{tid}"):
            trepo.set_status(tid, "archive", user.email)
            state.refresh_data()
            st.session_state["team_flash"] = "Équipe archivée : ses agents sont conservés."
            st.rerun()
        if team["status"] == "publie" and not is_admin:
            st.caption("Toute modification repasse l'équipe en brouillon jusqu'à sa republication par un administrateur.")
        with st.expander("Test multi-agents (obligatoire avant publication)", expanded=False):
            from ui import team_builder_modes as TBM
            TBM.test_panel(tid, user.email)
        with st.expander("Historique des modifications"):
            st.dataframe(trepo.history(tid), use_container_width=True, hide_index=True)
