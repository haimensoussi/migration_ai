"""V1 L10 (FB18) — Learning Center : bilans prévu / réalisé, enseignements à valider, mémoire par Workspace."""
import pandas as pd
import streamlit as st

from backend import learning as LN
from ui import state

st.title("Apprentissage")
st.caption("Chaque mission clôturée donne un bilan prévu / réalisé ; les enseignements proposés sont validés par un "
           "valideur (second regard) avant d'entrer dans la mémoire du Workspace, réutilisée par HakimAI. " + LN.LIMIT)
me = state.current_user().email
try:
    lc = state.learning_center()
    keys, mv = state.workspace_keys(), state.may_validate(me)
except Exception as e:  # noqa: BLE001
    st.error(f"Learning Center indisponible : {e}")
    st.stop()
aw = state.active_workspace()
wk = aw.workspace.key if aw else ""
t_bil, t_val, t_mem = st.tabs(["Bilans", "Enseignements à valider", "Mémoire"])


def _propose_form(bilan: dict, key: str):
    with st.form(f"ln_f_{key}"):
        title = st.text_input("Titre", bilan.get("titre") or "", max_chars=300)
        ens = st.text_area("Enseignement (une phrase réutilisable)")
        c1, c2 = st.columns(2)
        kind = c1.selectbox("Type", list(LN.KINDS), format_func=LN.KINDS.get)
        scope = c2.selectbox("Portée", list(LN.SCOPES), index=0 if wk else 2)
        if st.form_submit_button("Proposer l'enseignement"):
            try:
                r = lc.propose(title=title, enseignement=ens, kind=kind, user=me, source_kind=bilan["source_kind"],
                               source_id=str(bilan.get("source_id") or ""), constat=" ".join(bilan.get("constats") or []),
                               bilan=bilan, scope=scope, workspace_key="" if scope == "entreprise" else wk)
                st.success(f"Enseignement {r['lesson_id']} proposé : il sera validé par un valideur.")
            except Exception as e:  # noqa: BLE001
                st.error(str(e))


with t_bil:
    st.markdown("**Missions de l'Action Center**")
    try:
        ac = state.action_center(me)
        ms = ac.missions(me, keys, mv)
    except Exception as e:  # noqa: BLE001
        ms = []
        st.caption(f"Action Center indisponible : {e}")
    if not ms:
        st.info("Aucune mission de l'Action Center.")
    for m in ms[:20]:
        b = LN.bilan_action_mission(m, ac.list(me, keys, mv, mission_id=m["mission_id"]))
        with st.expander(f"{m['title']} · prévu {b['prevu']} · réalisé {b['realise']} · "
                         f"{'évaluable' if b['evaluable'] else 'non terminée'}"):
            st.write(" ".join(b["constats"]) or "Aucun constat.")
            st.caption(f"Taux de réalisation : {b['taux_realisation']} · délai moyen : {b['delai_moyen_h']} h · "
                       f"décision {b['decision_id']}")
            if b["evaluable"]:
                _propose_form(b, m["mission_id"])
    st.markdown("**Missions EIA** (bilan LEARN : référence figée vs observation)")
    mid = st.text_input("Identifiant de mission EIA clôturée", key="ln_eia")
    if mid and st.button("Calculer le bilan", key="ln_eia_go"):
        try:
            from backend.eia import engine
            from backend.eia.adapters import SqlKpiSource
            from ui import eia_ui
            cfg, repo, sql, _ = eia_ui.context()
            st.session_state["ln_eia_b"] = LN.bilan_eia_mission(engine.learn_mission(cfg, repo, SqlKpiSource(sql), mid))
        except Exception as e:  # noqa: BLE001
            st.error(str(e))
    eb = st.session_state.get("ln_eia_b")
    if eb:
        st.write(" ".join(eb["constats"]))
        st.caption(eb["limite"])
        _propose_form(eb, "eia")

with t_val:
    box = lc.inbox(me, keys, mv)
    if not box:
        st.info("Aucun enseignement en attente.")
    for r in box:
        with st.container(border=True):
            st.markdown(f"**{r['title']}** · {LN.KINDS.get(r['kind'], r['kind'])} · portée {r['scope']} · "
                        f"proposé par {r['proposed_by']}")
            st.write(r["enseignement"])
            st.caption(f"Constat : {r.get('constat') or '—'} · source {r['source_kind']} {r['source_id']}")
            if mv and r["proposed_by"].lower() != me.lower():
                c1, c2, c3 = st.columns([1, 1, 3])
                why = c3.text_input("Motif", key=f"ln_w_{r['lesson_id']}", label_visibility="collapsed",
                                    placeholder="Motif (obligatoire pour refuser)")
                if c1.button("Valider", type="primary", key=f"ln_ok_{r['lesson_id']}"):
                    lc.decide(r["lesson_id"], me, "valide", why, mv)
                    st.rerun()
                if c2.button("Refuser", key=f"ln_ko_{r['lesson_id']}", disabled=not why.strip()):
                    lc.decide(r["lesson_id"], me, "refuse", why, mv)
                    st.rerun()
            else:
                st.caption("En attente d'un valideur (second regard).")

with t_mem:
    q = st.text_input("Rechercher dans la mémoire", key="ln_q")
    mem = lc.memory(keys, q, k=50)
    uses = lc.reuse_counts()
    st.caption(f"{len(mem)} enseignement(s) validé(s) visible(s) · Workspaces : {', '.join(keys) or '—'} + entreprise")
    for r in mem:
        with st.container(border=True):
            c1, c2 = st.columns([4, 1])
            c1.markdown(f"**{r['lesson_id']} · {r['title']}** · {LN.KINDS.get(r['kind'], r['kind'])} · {r['scope']} · "
                        f"validé par {r.get('validated_by')} · réutilisé {uses.get(r['lesson_id'], 0)} fois")
            c1.write(r["enseignement"])
            if c2.button("Réutiliser", key=f"ln_re_{r['lesson_id']}", use_container_width=True):
                lc.reuse(r["lesson_id"], me, "Learning Center", keys, wk)
                st.success("Réutilisation enregistrée.")
            if mv and r["scope"] != "entreprise" and c2.button("Remonter", key=f"ln_up_{r['lesson_id']}",
                                                                use_container_width=True):
                n_ = lc.promote(r["lesson_id"], me, mv)
                st.success(f"Proposé au périmètre {n_['scope']} ({n_['lesson_id']}), à revalider.")
