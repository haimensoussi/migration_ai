"""V1 L9 (FB17, FB62) — Action Center : missions issues de décisions, actions N0-N3, exécution après validation."""
import json

import pandas as pd
import streamlit as st

from backend import action_center as AC
from ui import state

st.title("Action Center")
st.caption("Chaque action est rattachée à une décision. N0 informe, N1 recommande, N2 prépare, N3 exécute après "
           "validation dans le Centre de décisions, sous votre identité. Flux et jobs : jamais sans validation ; "
           "N4 (autonomie encadrée) n'est pas ouvert en V1.")
me = state.current_user().email
try:
    ac = state.action_center(me)
    keys, mv = state.workspace_keys(), state.may_validate(me)
except Exception as e:  # noqa: BLE001
    st.error(f"Action Center indisponible : {e}")
    st.stop()
aw = state.active_workspace()
wk = aw.workspace.key if aw else ""
t_act, t_new, t_mis = st.tabs(["Actions", "Nouvelle action", "Missions"])

with t_act:
    acts = [ac.sync(a["action_id"], me) if a["status"] in ("en_attente_validation", "validee") else a
            for a in ac.list(me, keys, mv)]
    flt = st.multiselect("Statuts", AC.STATUS, [s for s in AC.STATUS if s not in ("annulee",)], key="ac_flt")
    acts = [a for a in acts if a["status"] in flt]
    st.caption(f"{len(acts)} action(s)")
    for a in acts:
        with st.container(border=True):
            c1, c2 = st.columns([4, 2])
            c1.markdown(f"**{a['title']}** · {a['level']} {AC.LEVELS[a['level']]} · {AC.KINDS[a['kind']]} · "
                        f"`{a['status']}`")
            c1.caption(f"Décision {a.get('decision_id') or '—'} · mission {a.get('mission_id') or '—'} · "
                       f"demandeur {a['requested_by']}" + (f" · erreur : {a['error']}" if a.get("error") else ""))
            with c1.expander("Trace"):
                st.dataframe(pd.DataFrame(a["trace"]), hide_index=True, use_container_width=True)
                if a.get("result_json"):
                    st.code(a["result_json"], language="json")
            mine = a["requested_by"].lower() == me.lower()
            if mine and a["status"] in ("recommandee", "preparee") and c2.button("Soumettre (N3)", key=f"p_{a['action_id']}"):
                try:
                    ac.promote(a["action_id"], me)
                    st.rerun()
                except Exception as e:  # noqa: BLE001
                    st.error(str(e))
            if mine and a["status"] == "validee" and c2.button("Exécuter", type="primary", key=f"x_{a['action_id']}"):
                r = ac.execute(a["action_id"], me)
                (st.success if r["status"] == "executee" else st.error)(
                    "Action exécutée et tracée." if r["status"] == "executee" else f"Échec tracé : {r.get('error')}")
            if a["status"] == "en_attente_validation":
                c2.page_link("views/decisions.py", label="Centre de décisions")
            if mine and a["status"] not in AC.FINAL:
                why = c2.text_input("Motif", key=f"w_{a['action_id']}", label_visibility="collapsed",
                                    placeholder="Motif d'annulation")
                if c2.button("Annuler", key=f"c_{a['action_id']}", disabled=not why.strip()):
                    ac.cancel(a["action_id"], me, why)
                    st.rerun()

with t_new:
    decs = [d for d in state.decision_center().history(200)
            if (d.get("requested_by") or "").lower() == me.lower() or mv]
    with st.form("ac_new"):
        title = st.text_input("Action", max_chars=300)
        c1, c2 = st.columns(2)
        kind = c1.selectbox("Type", list(AC.KINDS), format_func=AC.KINDS.get)
        level = c2.selectbox("Niveau d'autonomie", list(AC.LEVELS), index=2, format_func=lambda x: f"{x} — {AC.LEVELS[x]}")
        dec = st.selectbox("Décision d'origine", [""] + [d["decision_id"] for d in decs],
                           format_func=lambda x: next((f"{d['decision_id']} · {d['title']} ({d['status']})" for d in decs
                                                       if d["decision_id"] == x), "— aucune (N0 ou N3) —"))
        flux_ids = [t.tool_id for t in state.cached_tools() if t.category == "Flux" and t.status == "publie"]
        flux = st.selectbox("Flux (type flux)", [""] + flux_ids)
        job = st.number_input("Job (type job, liste blanche)", 0, step=1)
        args = st.text_area("Paramètres (JSON)", "{}")
        ok = st.form_submit_button("Créer l'action", type="primary")
    if ok:
        try:
            p = json.loads(args or "{}")
            payload = ({"flux_id": flux, "arguments": p} if kind == "flux" else
                       {"job_id": int(job), "parameters": p} if kind == "job" else p)
            a = ac.propose(title=title, kind=kind, level=level, user=me, decision_id=dec, payload=payload,
                           workspace_key=wk)
            st.success(f"Action {a['action_id']} créée ({a['status']})"
                       + (f", décision {a['decision_id']} à valider." if level == "N3" else "."))
        except Exception as e:  # noqa: BLE001
            st.error(str(e))

with t_mis:
    st.caption("Une décision validée devient une mission ; ses tâches sont préparées (N2) puis soumises une à une.")
    okd = [d for d in state.decision_center().history(200) if d.get("status") in ("validee", "executee")
           and ((d.get("requested_by") or "").lower() == me.lower() or mv)]
    with st.form("ac_mis"):
        dsel = st.selectbox("Décision validée", [d["decision_id"] for d in okd],
                            format_func=lambda x: next(f"{d['decision_id']} · {d['title']}" for d in okd
                                                       if d["decision_id"] == x))
        mt = st.text_input("Mission", max_chars=300)
        mo = st.text_area("Objectif")
        tasks = st.text_area("Tâches (une par ligne)")
        go = st.form_submit_button("Créer la mission", disabled=not okd)
    if go:
        try:
            m = ac.mission_from_decision(dsel, me, mt or "Mission", mo, tasks.splitlines(), wk)
            st.success(f"Mission {m['mission_id']} créée avec {len(m['actions'])} tâche(s) préparée(s).")
        except Exception as e:  # noqa: BLE001
            st.error(str(e))
    ms = ac.missions(me, keys, mv)
    if ms:
        st.dataframe(pd.DataFrame(ms)[["mission_id", "decision_id", "title", "status", "owner", "created_at"]],
                     hide_index=True, use_container_width=True)
