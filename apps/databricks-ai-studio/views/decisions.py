"""V1 L4 (FB09) — Centre de décisions : une seule boîte, priorisée ; historique attribué ; décisions de politique."""
import json

import pandas as pd
import streamlit as st

from backend import write_classes as WC
from ui import state

st.title("Centre de décisions")
st.caption("Toutes les validations au même endroit (RV1). Les actions sensibles (M3) exigent un second regard : "
           "le demandeur ne valide pas sa propre décision. Aucune acceptation tacite.")

user = state.current_user().email
can = state.may_validate(user)
center = state.decision_center()
STATUS = {"en_attente": "En attente", "variante": "Variante demandée", "validee": "Validée, à exécuter",
          "refusee": "Refusée", "executee": "Exécutée", "cloturee": "Clôturée"}

if st.session_state.get("dec_flash"):
    st.success(st.session_state.pop("dec_flash"))

t_inbox, t_hist, t_pol, t_cls = st.tabs(["À traiter", "Historique", "Décisions de politique", "Classes d'écriture"])

with t_inbox:
    try:
        rows = center.inbox(user, may_validate=can)
    except Exception as e:  # noqa: BLE001
        rows = []
        st.error(f"Centre de décisions indisponible : {e}")
    if not rows:
        st.info("Aucune décision en attente.")
    m1 = [r for r in rows if r["write_class"] == "M1" and r["je_peux_valider"]]
    if len(m1) > 1 and can:
        with st.expander(f"Validation par lot ({len(m1)} décisions M1 de faible risque, RV7)"):
            sel = st.multiselect("Décisions", [r["decision_id"] for r in m1])
            if st.button("Valider le lot", disabled=not sel):
                try:
                    center.decide_batch(sel, user, "validee", "Validation par lot", may_validate=can)
                    st.session_state["dec_flash"] = f"{len(sel)} décision(s) validée(s)."
                    st.rerun()
                except Exception as e:  # noqa: BLE001
                    st.error(str(e))
    for r in rows:
        esc = r["escalade"]
        with st.container(border=True):
            st.markdown(f"**{r['title']}** · `{r['decision_id']}` · {r['write_class']} · "
                        f"{STATUS.get(r['status'], r['status'])}" + (" · second regard" if r.get("second_regard") else ""))
            st.caption(f"Demandeur : {r['requested_by']} · origine : {r.get('origin') or '—'} · "
                       f"Workspace : {r.get('workspace_key') or '—'} · échéance : {r.get('due_at')}"
                       + (f" · {esc['libelle']}" if esc.get("niveau") else ""))
            try:
                fiche = json.loads(r.get("fiche_json") or "{}")
            except json.JSONDecodeError:
                fiche = {}
            if fiche:
                st.json(fiche, expanded=False)
            if r["status"] == "variante" and r.get("decision_comment"):
                st.warning(f"Variante demandée : {r['decision_comment']}")
            if r["status"] == "validee" and r["moi_demandeur"]:
                st.info("Décision validée : relancez la demande dans HakimAI (ou Chat & Test) puis confirmez ; "
                        "l'action sera exécutée une fois, sous votre identité.")
                if st.button("Relancer dans HakimAI", key=f"run_{r['decision_id']}"):
                    st.session_state["hakim_prefill"] = (f"La décision {r['decision_id']} ({r['title']}) est validée : "
                                                         f"exécute-la avec les mêmes arguments : {r.get('payload_json')}")
                    st.switch_page("views/hakim.py")
            if r["status"] == "variante" and r["moi_demandeur"]:
                if st.button("Renvoyer à HakimAI avec le commentaire (RV6)", key=f"var_{r['decision_id']}"):
                    st.session_state["hakim_prefill"] = (f"Variante demandée pour {r['decision_id']} ({r['title']}) : "
                                                         f"{r.get('decision_comment')}. Propose une nouvelle version.")
                    st.switch_page("views/hakim.py")
            if r["je_peux_valider"]:
                c = st.text_input("Motif / commentaire", key=f"c_{r['decision_id']}")
                b1, b2, b3 = st.columns(3)
                for col, verdict, label in ((b1, "validee", "Valider"), (b2, "refusee", "Refuser"),
                                            (b3, "variante", "Demander une variante")):
                    if col.button(label, key=f"{verdict}_{r['decision_id']}", use_container_width=True,
                                  type="primary" if verdict == "validee" else "secondary"):
                        try:
                            center.decide(r["decision_id"], user, verdict, c, may_validate=can)
                            st.session_state["dec_flash"] = f"Décision {r['decision_id']} : {STATUS[verdict]}."
                            st.rerun()
                        except Exception as e:  # noqa: BLE001
                            st.error(str(e))

with t_hist:   # RV5 : horodatée et attribuée
    try:
        hist = center.history(300)
    except Exception:  # noqa: BLE001
        hist = []
    if not can:
        hist = [h for h in hist if (h.get("requested_by") or "").lower() == user.lower()]
    if hist:
        cols = ["decision_id", "title", "write_class", "status", "requested_by", "decided_by", "decision_comment",
                "created_at", "decided_at", "executed_at"]
        st.dataframe(pd.DataFrame(hist)[[c for c in cols if c in hist[0]]], hide_index=True, use_container_width=True)
    else:
        st.info("Aucune décision enregistrée.")

with t_pol:
    if not can:
        st.info("Réservé aux valideurs et administrateurs.")
    else:
        try:
            gate = state.policy_gate()
            st.caption(f"Moteur de politiques : mode « {gate.mode} » (AI_STUDIO_POLICY_MODE). Les refus et les "
                       "actions M sont journalisés.")
            pol = state.app_providers().data.query(
                f"SELECT decided_at, principal, action, resource, allowed, enforced, mode, policy_id, reason FROM "
                f"{state.settings().full_name('policy_decisions')} ORDER BY decided_at DESC LIMIT 200").get("rows") or []
            st.dataframe(pd.DataFrame(pol), hide_index=True, use_container_width=True) if pol else \
                st.info("Aucune décision de politique journalisée.")
        except Exception as e:  # noqa: BLE001
            st.error(f"Journal des politiques illisible : {e}")

with t_cls:   # FB42 : chaque action déclare sa classe
    st.dataframe(pd.DataFrame([{"classe": k, "libelle": WC.LABELS[k], **WC.RULES[k]} for k in WC.CLASSES]),
                 hide_index=True, use_container_width=True)
    st.dataframe(pd.DataFrame(sorted(({"outil": t, "classe": c} for t, c in WC.EXPLICIT.items()),
                                     key=lambda x: (x["classe"], x["outil"]))), hide_index=True, use_container_width=True)
