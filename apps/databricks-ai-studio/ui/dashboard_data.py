"""Lectures d'indicateurs pour l'accueil (requêtes en lecture seule sur les tables de configuration).

Placées dans la couche interface pour ne pas modifier le backend ; elles réutilisent le client SQL
du service principal de l'App, limité au schéma de configuration.
"""
from __future__ import annotations

import datetime as dt

import streamlit as st

from backend.providers.dialect import dialect_of
from ui import state


def _q(sql: str) -> list[dict]:
    repo = state.repository()
    return repo.sql.query(sql.replace("{P}", repo.s.prefix))["rows"]


def trends_agents_sql(d) -> str:
    """R8 (E5) : agents créés depuis le début du mois, fragments du dialecte du fournisseur."""
    return f"""SELECT count(*) AS n FROM {{P}}.`agents`
              WHERE status <> 'archive' AND created_at >= {d.month_start()}"""


def trends_conversations_sql(d) -> str:
    s30, s60 = d.since_days(30), d.since_days(60)
    return f"""SELECT
        count(DISTINCT CASE WHEN created_at >= {s30} THEN conversation_id END) AS n30,
        count(DISTINCT CASE WHEN created_at < {s30} AND created_at >= {s60} THEN conversation_id END) AS p30
        FROM {{P}}.`conversations`"""


@st.cache_data(ttl=60, show_spinner=False)
def trends() -> dict:
    a = _q(trends_agents_sql(dialect_of(state.repository().sql)))[0]
    c = _q(trends_conversations_sql(dialect_of(state.repository().sql)))[0]
    n30, p30 = int(c["n30"] or 0), int(c["p30"] or 0)
    conv = f"{(n30 - p30) / p30 * 100:+.0f} %" if p30 else (f"+{n30} sur 30 j" if n30 else "")
    return {"agents_mois": int(a["n"] or 0), "conversations": conv}


@st.cache_data(ttl=60, show_spinner=False)
def activity_7_days() -> list[dict]:
    d = dialect_of(state.repository().sql)      # R6 : fragments du dialecte du fournisseur
    day = d.date_of("created_at")
    rows = _q(f"""SELECT {day} AS jour, count(DISTINCT conversation_id) AS n
                 FROM {{P}}.`conversations` WHERE created_at >= {d.days_ago_date(6)} GROUP BY {day}""")
    by_day = {str(r["jour"]): int(r["n"] or 0) for r in rows}
    today = dt.date.today()
    days = [today - dt.timedelta(days=i) for i in range(6, -1, -1)]
    return [{"jour": d, "conversations": by_day.get(d.isoformat(), 0)} for d in days]
