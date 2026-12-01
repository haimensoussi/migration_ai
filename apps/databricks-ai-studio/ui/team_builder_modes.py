"""V1 L6 — Team Builder : trois modes, même brouillon, même organigramme éditable et même écran de test (TB1)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from backend import provenance as PV
from backend import team_design as TD
from backend import teams as TM
from backend.runtime import team_testing as TT
from ui import state

K = "tb_draft"


def mode_selector() -> str:
    labels = list(TD.MODES.values())
    pick = st.radio("Mode de construction", labels, horizontal=True, key="tb_mode",
                    help="Les trois modes produisent le même brouillon d'équipe, testé avant publication.")
    return next(k for k, v in TD.MODES.items() if v == pick)


def _agents() -> list[dict]:
    return [a for a in state.agents() if a.get("status") != "archive"]


def _label(by: dict, aid: str | None) -> str:
    return (by.get(aid) or {}).get("name", aid or "—") if aid else "—"


def objective_form(me: str) -> None:
    with st.expander("Proposer une équipe depuis un objectif", expanded=False):
        obj = st.text_area("Objectif métier ou cible EIA validée", key="tb_obj", height=70)
        fil = st.selectbox("Filière", TM.FILIERES, key="tb_obj_fil")
        if st.button("Proposer", disabled=not obj.strip(), key="tb_obj_go"):
            st.session_state[K] = TD.assisted(obj, _agents(), filiere=fil, owner=me).as_dict()


def manual_form(me: str) -> None:
    agents = _agents()
    by = {a["agent_id"]: a for a in agents}
    leads = [a["agent_id"] for a in agents if TM.is_coordinator(a)]
    plain = [a["agent_id"] for a in agents if not TM.is_coordinator(a)]
    with st.form("tb_manual"):
        name = st.text_input("Nom de l'équipe")
        mission = st.text_input("Mission", max_chars=TM.MAX_MISSION)
        fil = st.selectbox("Filière", TM.FILIERES)
        lead = st.selectbox("Chef d'équipe (agent coordinateur)", [None] + leads, format_func=lambda x: _label(by, x))
        members = st.multiselect("Membres", plain, format_func=lambda x: _label(by, x), max_selections=TM.MAX_MEMBERS)
        c1, c2 = st.columns(2)
        mx = c1.number_input("Échanges délégués au plus", 1, 12, TD.DEFAULT_LIMITS["max_echanges"])
        sec = c2.number_input("Durée maximale (s)", 30, 600, TD.DEFAULT_LIMITS["max_secondes"])
        if st.form_submit_button("Composer le brouillon", type="primary"):
            st.session_state[K] = TD.manual(name, mission, lead, members, fil, me,
                                            limits={"max_echanges": int(mx), "max_secondes": int(sec)}).as_dict()


def blueprint_form(me: str) -> None:
    bps = TD.blueprints()
    pick = st.selectbox("Team Blueprint", [b["id"] for b in bps], format_func=lambda i: next(b["nom"] for b in bps
                                                                                            if b["id"] == i))
    bp = next(b for b in bps if b["id"] == pick)
    st.caption(bp["description"])
    st.dataframe(pd.DataFrame(bp["roles"]), hide_index=True, use_container_width=True)
    fil = st.selectbox("Filière", TM.FILIERES, key="tb_bp_fil")
    if st.button("Adapter ce modèle", type="primary"):
        st.session_state[K] = TD.from_blueprint(pick, _agents(), filiere=fil, owner=me).as_dict()


def editor(me: str) -> None:
    """Brouillon commun : organigramme éditable, enregistrement, test, modèle réutilisable."""
    d = st.session_state.get(K)
    if not d:
        return
    agents = _agents()
    by = {a["agent_id"]: a for a in agents}
    team = d["equipe"]
    st.divider()
    st.subheader(f"Brouillon — {team['name'] or 'sans nom'}")
    st.caption(f"Mode : {d['mode_libelle']} · source : {d['source'] or '—'} · provenance : "
               f"{PV.badge(d['provenance']) if d.get('provenance') else '—'}")
    for g in d.get("roles_a_creer") or []:
        st.warning(g)
    chart = TD.org(team, agents, d.get("roles"))
    if chart["noeuds"]:
        st.graphviz_chart(TD.dot(chart), use_container_width=True)
    if team["members"]:      # FB32 : sélection + actions (glisser-déposer non natif, RK06)
        sel = st.selectbox("Nœud sélectionné", team["members"], format_func=lambda x: _label(by, x), key="tb_node")
        a = by.get(sel) or {}
        st.caption(f"Rôle : {d['roles'].get(sel, 'membre')} · outils : {', '.join(a.get('tool_ids') or []) or '—'} · "
                   f"statut : {a.get('status', '?')}")
        cols = st.columns(5)
        acts = [("Monter", lambda t: TD.move(t, sel, -1)), ("Descendre", lambda t: TD.move(t, sel, 1)),
                ("Principal", lambda t: TD.toggle_primary(t, sel)), ("Retirer", lambda t: TD.remove_member(t, sel))]
        for col, (lab, fn) in zip(cols, acts):
            if col.button(lab, key=f"tb_{lab}", use_container_width=True):
                d["equipe"] = fn(team)
                st.rerun()
        _collections_panel(sel, a, me)             # V1 L7b (FB40) : collections attachées à l'agent
        if cols[4].button("Demander à HAKIM", key="tb_ask", use_container_width=True):
            st.session_state["hakim_prefill"] = (f"Dans l'équipe « {team['name']} », explique le rôle de "
                                                 f"{_label(by, sel)} et propose une amélioration (sans rien modifier).")
            st.switch_page("views/hakim.py")
    others = [x["agent_id"] for x in agents if x["agent_id"] not in team["members"] and not TM.is_coordinator(x)
              and x["agent_id"] != team["lead_agent_id"]]
    c1, c2 = st.columns(2)
    add = c1.selectbox("Ajouter un membre", [None] + others, format_func=lambda x: _label(by, x), key="tb_add")
    if c1.button("Ajouter", disabled=not add):
        d["equipe"] = TD.add_member(team, add)
        st.rerun()
    leads = [x["agent_id"] for x in agents if TM.is_coordinator(x)]
    lead = c2.selectbox("Chef d'équipe", [None] + leads, format_func=lambda x: _label(by, x), key="tb_lead",
                        index=([None] + leads).index(team["lead_agent_id"]) if team["lead_agent_id"] in leads else 0)
    if lead != team["lead_agent_id"] and c2.button("Changer de chef"):
        d["equipe"] = TD.set_lead(team, lead)
        st.rerun()
    errs = TM.validate(TM.normalize(team), state.agents(), state.teams())
    for e in errs:
        st.error(e)
    saved = d.get("team_id")
    if saved:
        cur = next((t for t in state.teams() if t["team_id"] == saved), None)
        if cur:
            df = TD.diff(cur, team)
            if any([df["ajoutes"], df["retires"], df["chef"], df["ordre_modifie"], df["champs"]]):
                st.info(f"Écarts avec la version enregistrée : {df}")
    if st.button("Enregistrer le brouillon", type="primary", disabled=bool(errs)):
        try:
            tid = state.team_repository().save({**team, "team_id": saved}, me,
                                               note=f"Team Builder ({d['mode_libelle']})")
            d["team_id"] = tid
            state.teams(force=True)
            st.success("Brouillon enregistré. Testez l'équipe avant de demander sa publication (TB2).")
        except Exception as e:  # noqa: BLE001
            st.error(str(e))
    if saved:
        test_panel(saved, me)
        if st.button("Enregistrer comme Team Blueprint (TB4)"):
            try:
                from backend.runtime.artifacts import ArtifactStore
                aw = state.active_workspace()
                art = ArtifactStore(state.app_providers().data, state.settings().full_name).share(
                    kind="blueprint", title=f"Modèle — {team['name']}", owner=me,
                    payload=TD.to_blueprint(team, agents, d.get("roles")), workspace_key=aw.workspace.key if aw else "",
                    visibility="workspace" if aw else "prive", nature="reel", source_ref=f"team:{saved}")
                st.success(f"Modèle enregistré : {art['ref']} (à valider avant la Marketplace).")
            except Exception as e:  # noqa: BLE001
                st.error(str(e))


def _ask_team(team: dict):
    repo = state.repository()
    target = TM.target_agent(TM.normalize(team))
    cfg = repo.get_config(target) if target else None
    if cfg is None:
        raise ValueError("Équipe sans agent cible (chef ou membre unique) : test impossible.")

    def ask(q: str) -> dict:
        rt, run_cfg, _ = state.build_runtime_for(cfg, conversation_id="team-test")
        res = rt.run(run_cfg, [{"role": "user", "content": q}])
        ev = [{"outil": e.tool_id, "statut": e.status,
               "agent": e.tool_id[6:] if str(e.tool_id).startswith("agent:") else None} for e in res.events]
        return {"texte": res.final_text or "", "evenements": ev, "en_attente": bool(res.pending)}
    return ask


def test_panel(team_id: str, me: str) -> None:
    """Écran de test commun (FB33, OPT-09) : scénarios rejoués, rapport historisé, condition de publication."""
    team = next((t for t in state.teams(force=False) if t["team_id"] == team_id), None)
    if team is None:
        return
    st.markdown("**Test multi-agents avant publication**")
    agents = state.agents()
    rows = [{"question": s.question, "mots_attendus": ", ".join(s.attendus), "membres": ", ".join(s.membres)}
            for s in TT.default_scenarios(team, agents)]
    edited = st.data_editor(pd.DataFrame(rows), num_rows="dynamic", use_container_width=True, key=f"tt_{team_id}")
    if st.button("Lancer le test", key=f"tt_go_{team_id}"):
        scs = [TT.Scenario(str(r["question"]), [w.strip() for w in str(r.get("mots_attendus") or "").split(",") if w.strip()],
                           [m.strip() for m in str(r.get("membres") or "").split(",") if m.strip()])
               for r in edited.to_dict("records") if str(r.get("question") or "").strip()]
        try:
            with st.spinner("Scénarios en cours…"):
                rep = TT.run(team, scs, _ask_team(team))
            state.team_repository().record_test(team_id, me, rep)
            (st.success if rep["reussi"] else st.error)(rep["synthese"])
            st.dataframe(pd.DataFrame([{"question": s["question"], "reussi": s["reussi"], **s["controles"]}
                                       for s in rep["scenarios"]]), hide_index=True, use_container_width=True)
        except Exception as e:  # noqa: BLE001
            st.error(f"Test impossible : {e}")
    try:
        ok, why = TT.publish_ready(state.team_repository().test_history(team_id), team)
        (st.success if ok else st.info)(why)
    except Exception:  # noqa: BLE001
        pass


def _collections_panel(agent_id: str, agent: dict, me: str) -> None:
    """FB40 : collections du Knowledge Center attachées à l'agent sélectionné (droits de l'utilisateur, RK07)."""
    from backend.knowledge.access import KNOWLEDGE_TOOL
    with st.expander("Collections documentaires de l'agent"):
        try:
            keys, admin = state.workspace_keys(), state.knowledge_admin(me)
            vis = {c["collection_id"]: c["name"] for c in state.knowledge_center().visible(me, keys, admin)}
            ext = state.agent_extensions()
            cur = ext.get(agent_id)
        except Exception as e:  # noqa: BLE001
            st.caption(f"Knowledge Center indisponible : {e}")
            return
        owner = (agent.get("owner") or "").lower()
        hidden = [c for c in cur["collections"] if c not in vis]
        if hidden:
            st.caption(f"{len(hidden)} collection(s) attachée(s) non accessible(s) avec vos droits : l'agent ne vous "
                       "en servira aucun extrait.")
        new = st.multiselect("Collections", list(vis), [c for c in cur["collections"] if c in vis],
                             format_func=vis.get, key=f"tb_kc_{agent_id}", disabled=owner not in ("", me.lower()) and not admin)
        if KNOWLEDGE_TOOL not in (agent.get("tool_ids") or []):
            st.caption("L'agent n'a pas l'outil « Rechercher dans les documents » : ajoutez-le dans Agent Builder "
                       "pour qu'il exploite ces collections.")
        if st.button("Enregistrer les collections", key=f"tb_kc_save_{agent_id}"):
            try:
                ext.save(agent_id, cur.get("workspace_key", ""), sorted(set(new) | set(hidden)), me, list(vis) + hidden,
                         keys + ([cur["workspace_key"]] if cur.get("workspace_key") else []),
                         agent_owner=agent.get("owner", ""), admin=admin)
                st.success("Collections enregistrées.")
            except Exception as e:  # noqa: BLE001
                st.error(str(e))
