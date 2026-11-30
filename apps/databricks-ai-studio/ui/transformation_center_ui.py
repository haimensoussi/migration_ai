"""V1 L5 — Bandeau de chaque onglet du Transformation Center : agents, provenance, portes de validation."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from backend import business_skills as BS
from backend import provenance as PV
from backend import transformation_center as TC
from ui import state

GATE_LABEL = {"a_soumettre": "À soumettre", "en_attente": "En attente", "validee": "Validée", "refusee": "Refusée",
              "variante": "Variante demandée", "executee": "Validée", "cloturee": "Clôturée"}


def states(plan: dict, stages: list[dict]) -> tuple[list[dict], object]:
    try:
        center = state.decision_center()
        gates = TC.gate_statuses(center, plan["plan_id"])
    except Exception:  # noqa: BLE001
        center, gates = None, {}
    return TC.tab_states(stages, gates), center


def header(tab: dict, plan: dict, me: str, owner: bool, center, all_states: list[dict], prov: dict | None = None):
    c1, c2 = st.columns([3, 2])
    c1.caption(f"Étape du cycle : {tab['cycle']} · agents : {', '.join(tab['agents'])} · résultat : {tab['resultat']}")
    if prov:
        c2.markdown(f"Provenance : {PV.badge(prov)}", help="; ".join(prov["sources"][:5] + prov["hypotheses"][:5])
                    or "Aucune source indiquée")
    for p in tab["portes"]:
        with st.container(border=True):
            a, b = st.columns([3, 1])
            a.markdown(f"**Porte {p['vr']} — {p['titre']}** · {GATE_LABEL.get(p['statut'], p['statut'])}"
                       + (" · second regard" if p["second_regard"] else ""))
            if p["statut"] in ("en_attente", "variante"):
                a.caption("Décision dans le Centre de décisions (Piloter).")
            elif not p["soumission_possible"] and p["statut"] not in TC.PASSED:
                a.caption(f"Soumission impossible : {p['raison']}.")
            if owner and p["soumission_possible"]:
                if b.button("Soumettre", key=f"gate_{p['vr']}", use_container_width=True, type="primary"):
                    try:
                        aw = state.active_workspace()
                        TC.submit_gate(center, plan, all_states, p["vr"], me,
                                       workspace_key=aw.workspace.key if aw else "")
                        st.session_state["transfo_flash"] = f"Porte {p['vr']} soumise au Centre de décisions."
                        st.rerun()
                    except Exception as e:  # noqa: BLE001
                        st.error(str(e))
            elif p["statut"] in ("en_attente", "variante") and b.button("Ouvrir", key=f"open_{p['vr']}",
                                                                        use_container_width=True):
                st.switch_page("views/decisions.py")


def share_discovery(plan: dict, me: str, owner: bool) -> None:
    if not (owner and plan.get("discovery")):
        return
    if st.button("Partager la découverte dans le Workspace", help="OPT-13 : résumé réutilisable par référence"):
        try:
            from backend.runtime.artifacts import ArtifactStore
            aw = state.active_workspace()
            d = plan["discovery"]
            prov = PV.for_discovery(d)
            summary = {"plan": plan.get("name"), "tables": [t.get("full_name") or t.get("name")
                                                             for t in d.get("tables", [])][:200],
                       "constats": d.get("findings", [])[:50], "provenance": prov}
            art = ArtifactStore(state.app_providers().data, state.settings().full_name).share(
                kind="decouverte", title=f"Découverte — {plan.get('name')}", owner=me, payload=summary,
                workspace_key=aw.workspace.key if aw else "", visibility="workspace" if aw else "prive",
                nature=prov["nature"], source_ref=f"plan:{plan['plan_id']}")
            st.success(f"Découverte partagée : {art['ref']}")
        except Exception as e:  # noqa: BLE001
            st.error(f"Partage impossible : {e}")


def skills_section(key: str = "tc") -> None:
    """FB05 + FB06 : Business Skills (vue métier) et Find Skills interne."""
    profile = state.user_profile()
    from tools.catalog import BUILTIN_TOOLS
    try:
        specs = list(state.cached_tools())
    except Exception:  # noqa: BLE001
        specs = []
    known = {s.tool_id for s in specs}
    specs += [t for t in BUILTIN_TOOLS if t.tool_id not in known]
    st.markdown("**Business Skills** (propositions à valider)")
    st.dataframe(pd.DataFrame(BS.business_view({s.tool_id for s in specs}, profile)), hide_index=True,
                 use_container_width=True)
    st.markdown("**Find Skills** : réutiliser, adapter ou créer")
    need = st.text_input("Besoin métier (opportunité validée)", key=f"need_{key}",
                         placeholder="ex. prévoir la fréquentation des gares d'Île-de-France")
    if need.strip():
        try:
            agents, teams = state.agents(), state.teams()
        except Exception:  # noqa: BLE001
            agents, teams = [], []
        r = BS.find_skills(need, specs, agents, teams)
        st.markdown(f"Proposition : **{ {'reutiliser': 'Réutiliser', 'adapter': 'Adapter', 'creer': 'Créer'}[r['decision_proposee']] }**"
                    f" — {r['argument']} {PV.badge(r['provenance'])}")
        st.caption(r["validation"])
        if r["candidats"]:
            st.dataframe(pd.DataFrame(r["candidats"]), hide_index=True, use_container_width=True)
