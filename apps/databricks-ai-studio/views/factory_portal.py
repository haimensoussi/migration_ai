"""V1.1 L12 — Factory Portal : création guidée (S44), supervision (S45), validation humaine inline (S46),
organisation par l'EIA Factory (S51-S53) et génération des 4 Workspaces de démonstration (L20)."""
import pandas as pd
import streamlit as st

from backend import org_chart as OC
from backend.factory import demos as D
from backend.factory import portal_ops as PO
from backend.factory.discovery import user_discovery
from ui import state
from ui.components import esc
from ui.wf_status import badge, label, timeline

st.title("Factory Portal")
try:
    svc, reg = state.factory_service(), state.org_registry()
    me = state.current_user().email
    r = PO.roles(state.team_repository().is_admin(me))
except Exception as e:  # noqa: BLE001 - affichage
    st.error(f"Workspace Factory indisponible : {e}")
    st.stop()

FLASH = "wf_flash"
if FLASH in st.session_state:
    level, msg = st.session_state.pop(FLASH)
    (st.success if level == "ok" else st.error)(msg)


def flash(level: str, msg: str) -> None:
    st.session_state[FLASH] = (level, msg)
    st.rerun()


def discover():
    """Découverte avec les droits de l'utilisateur connecté (statistiques agrégées, aucune ligne copiée)."""
    from tools.common import reader, table_lister
    ctx = state.tool_context()
    return user_discovery(table_lister(ctx), reader(ctx))


t_create, t_sup, t_org, t_demo = st.tabs(["Créer", "Supervision et validation", "Organisation (EIA Factory)",
                                          "Démonstrations"])

with t_create:
    st.caption("Modèle generic@1.4.0. La création est proposée, puis exécutée après validation humaine "
               "(onglet Supervision et validation).")
    with st.form("wf_create"):
        name = st.text_input("Nom du Workspace")
        domain = st.text_input("Domaine")
        objectives = st.text_area("Objectifs (un par ligne)")
        sources = st.text_area("Sources (catalogue.schéma.table, une par ligne)")
        if st.form_submit_button("Proposer la création", type="primary"):
            try:
                p = PO.propose_create(svc, me, r, name, domain, objectives, sources)
                if p.blocking():
                    st.error("Proposition bloquée : " + "; ".join(p.blocking()))
                else:
                    st.success(f"Proposition {p.proposal_id} en attente de validation.")
            except Exception as e:  # noqa: BLE001
                st.error(str(e))

with t_sup:
    choice = st.selectbox("État", ["tous", *PO.STATUS_FILTERS], format_func=lambda s: "Tous" if s == "tous" else label(s))
    rows = PO.supervision(svc, None if choice == "tous" else choice)
    if not rows:
        st.caption("Aucune proposition.")
    for row in rows:
        pid = row["proposition"]
        with st.container(border=True):
            st.markdown(f"**{esc(row['workflow'])}** · {esc(row['workspace'])} · {badge(row['statut'])} · "
                        f"proposé par {esc(row['propose_par'])}", unsafe_allow_html=True)
            if row["blocages"]:
                st.caption("Blocages : " + row["blocages"])
            if row["motif"]:
                st.caption("Motif : " + row["motif"])
            if PO.can_decide(svc, pid, me, r):
                c1, c2, c3 = st.columns([1, 1, 3])
                reason = c3.text_input("Motif du refus", key=f"motif_{pid}")
                if c1.button("Valider", key=f"ok_{pid}", type="primary", disabled=bool(row["blocages"])):
                    try:
                        run = PO.decide(svc, pid, me, r, True)
                        flash("ok" if run.status == "reussi" else "ko", f"{row['workflow']} : {label(run.status)} {run.detail}")
                    except Exception as e:  # noqa: BLE001
                        st.error(str(e))
                if c2.button("Refuser", key=f"ko_{pid}"):
                    try:
                        PO.decide(svc, pid, me, r, False, reason)
                        flash("ok", f"{row['workflow']} refusé.")
                    except Exception as e:  # noqa: BLE001
                        st.error(str(e))
    st.subheader("Exécutions")
    done = PO.runs(svc)
    if not done:
        st.caption("Aucune exécution.")
    for run in done[:20]:
        st.markdown(f"{badge(run['statut'])} {esc(run['workspace'])} {timeline(run['code'], run['etapes'])}"
                    + (f"<div class='ais-muted'>{esc(run['detail'])}</div>" if run["detail"] else ""),
                    unsafe_allow_html=True)

with t_org:
    st.caption("L'EIA Architect (AG10) conçoit l'organisation à partir de la structure des sources du Workspace, "
               "lues avec vos droits. Aucun agent prédéfini. La liaison au Workspace est une décision humaine.")
    ws = svc.workspaces()
    if not ws:
        st.info("Aucun Workspace pour l'instant.")
    else:
        names = {w["workspace_id"]: w["nom"] for w in ws}
        wid = st.selectbox("Workspace", list(names), format_func=lambda i: names[i], key="org_ws")
        m = svc.engine.get(wid)
        st.caption(f"Sources : {', '.join(m.sources) or 'aucune'}")
        if m.org_ref:
            st.caption(f"Organisation liée : {m.org_ref}" + ("" if reg.known(m.org_ref) else
                       " (contenu non chargé : organisation introuvable dans eia_architectures, régénérez-la)"))
        if st.button("Générer l'organisation (AG10)"):
            try:
                with st.spinner("Découverte des sources et conception de l'organisation…"):
                    st.session_state["org_preview"] = PO.generate_org(svc, wid, discover())
            except Exception as e:  # noqa: BLE001
                st.error(str(e))
        org = st.session_state.get("org_preview")
        if org and org["workspace_id"] == wid:
            eia = org["eia"]
            st.caption(f"{len(eia.get('agents') or {})} agents · {len(eia.get('equipes') or [])} équipes · à valider")
            for w in org.get("avertissements") or []:
                st.warning(str(w))
            st.markdown(f'<div style="overflow:auto">{OC.svg(org)}</div>', unsafe_allow_html=True)
            if st.button("Valider et lier au Workspace", type="primary"):
                try:
                    PO.link_org(svc, reg, wid, org, me, r)
                    note = PO.register_kpis(state.kpi_registry(), wid, org, me)
                    st.session_state.pop("org_preview", None)
                    flash("ok", "Organisation liée au Workspace et sauvegardée." + (f" {note}" if note else ""))
                except Exception as e:  # noqa: BLE001
                    st.error(str(e))

with t_demo:
    st.caption("Les 4 Workspaces de démonstration sont créés par la Factory, puis leur organisation est générée par "
               "AG10 à partir de la structure de leurs sources, lues avec vos droits.")
    st.dataframe(pd.DataFrame([{"Workspace": d["nom"], "Domaine": d["domaine"], "Sources": len(d["sources"]),
                                "Statut des sources": d["statut_sources"]} for d in D.descriptors()]),
                 hide_index=True, use_container_width=True)
    ok = st.checkbox("Je valide la création des 4 Workspaces et la liaison de leur organisation (sources à valider)")
    if st.button("Générer les démonstrations", type="primary", disabled=not ok):
        with st.spinner("Création des Workspaces et conception des organisations…"):
            res = PO.generate_demos(svc, reg, discover(), me, kpis=state.kpi_registry())
        st.dataframe(pd.DataFrame(res), hide_index=True, use_container_width=True)
