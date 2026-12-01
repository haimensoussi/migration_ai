"""V1 L9 (FB10) — Cockpit KPI par domaine : valeurs, tendances, prévisions et alertes (lecture seule)."""
import datetime as dt

import pandas as pd
import streamlit as st

from backend import cockpit as CP
from backend.eia.adapters import SqlKpiSource
from ui import eia_ui as ui
from ui import state

st.title("Cockpit")
st.caption("KPI de votre domaine : dernière valeur, variations, tendance, prévision et alertes. Lecture seule, avec vos "
           "droits ; les seuils et prévisions gardent leur statut (« à valider » tant qu'ils ne sont pas validés).")
cfg, repo, sql, user = ui.context()
h = st.slider("Horizon de prévision (mois)", 1, 6, 3)
cache = state.sql_result_cache(user, state.user_providers().data)
if st.button("Rafraîchir", help="Vide le cache des résultats (5 minutes)"):
    cache.store.clear()
with st.spinner("Lecture des KPI…"):
    cp = CP.cockpit(cfg, SqlKpiSource(cache), dt.date.today(), h)
c1, c2, c3, c4 = st.columns(4)
c1.metric("KPI", len(cp["kpis"]))
c2.metric("Alertes", cp["alertes"])
c3.metric("Critiques", cp["critiques"])
c4.metric("Seuils", cp["statut_seuils"])
st.caption(f"Cache des résultats : {cache.hits} réutilisé(s), {cache.misses} lu(s).")
for card in cp["kpis"]:
    with st.container(border=True):
        a, b = st.columns([2, 3])
        a.markdown(f"**{card['libelle']}** ({card['unite'] or '—'})")
        if "valeur" in card:
            a.metric(card.get("periode", ""), f"{card['valeur']:,.2f}".replace(",", " "),
                     None if card.get("variation_mensuelle_pct") is None else f"{card['variation_mensuelle_pct']:+.1f} %")
            a.caption(f"Tendance : {card['tendance']} · source : {card.get('source') or '—'}")
        for e in card["erreurs"]:
            a.warning(e)
        if card.get("serie"):
            df = pd.DataFrame(card["serie"]).set_index("periode")
            pv = card.get("prevision") or {}
            if pv.get("points"):
                f = pd.DataFrame(pv["points"])
                col = "period" if "period" in f.columns else f.columns[0]
                val = "value" if "value" in f.columns else ("forecast" if "forecast" in f.columns else f.columns[1])
                df = df.join(f.set_index(col)[[val]].rename(columns={val: "prévision"}), how="outer")
            b.line_chart(df)
            if pv.get("indisponible"):
                b.caption(f"Prévision indisponible : {pv['indisponible']}")
            elif pv:
                b.caption(f"Prévision {pv['methode']} · {'fiable' if pv['fiable'] else 'à interpréter avec prudence'}"
                          f" · {pv.get('note') or ''}")
        for al in card.get("alertes") or []:
            (st.error if al["severite"] == "critique" else st.warning if al["severite"] == "attention" else st.info)(
                f"{al['titre']} — {al['message']}")
