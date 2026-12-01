"""V1 L7a — Knowledge Center : collections, dépôt de documents, indexation, recherche citée, analyse documentaire."""
import pandas as pd
import streamlit as st

from backend.knowledge import center as KC
from ui import state

st.title("Knowledge Center")
st.caption("Documents de référence (PDF, Word, PowerPoint, Excel, texte) déposés par collection. Chaque réponse cite "
           "ses sources [document, page] ; aucun extrait n'est servi hors des collections auxquelles vous avez accès.")

try:
    _, _, ident = state.user_session()
    me = ident.email
    kc = state.knowledge_center()
    keys, admin = state.workspace_keys(), state.knowledge_admin(me)
    cols = kc.visible(me, keys, admin)
except Exception as e:  # noqa: BLE001
    st.error(f"Knowledge Center indisponible : {e}")
    st.stop()
flash = st.session_state.pop("kc_flash", None)
if flash:
    st.success(flash)
st.caption(f"Moteur de recherche : {'Vector Search hybride (' + kc.index + ')' if kc.index else 'plein texte (index Vector Search non configuré)'}")
VIS = {"prive": "Privée", "workspace": "Workspace", "entreprise": "Entreprise"}
STATUS = {"depose": "Déposé", "indexe": "Indexé", "erreur": "Erreur", "supprime": "Supprimé"}
by_id = {c["collection_id"]: c for c in cols}

t_col, t_docs, t_search, t_an, t_eval, t_agent = st.tabs(["Collections", "Documents", "Recherche citée",
                                                          "Analyse documentaire", "Évaluation", "Knowledge Agent"])

with t_col:
    if cols:
        st.dataframe(pd.DataFrame([{"Collection": c["name"], "Visibilité": VIS[c["visibility"]],
                                    "Workspace": c["workspace_key"] or "—", "Propriétaire": c["owner"],
                                    "Identifiant": c["collection_id"]} for c in cols]),
                     hide_index=True, use_container_width=True)
    else:
        st.info("Aucune collection accessible.")
    with st.form("kc_new"):
        st.markdown("**Nouvelle collection**")
        name = st.text_input("Nom")
        desc = st.text_input("Description")
        aw = state.active_workspace()
        vis = st.selectbox("Visibilité", list(VIS), format_func=VIS.get, index=1 if aw else 0,
                           help="Workspace : membres du Workspace actif ; Entreprise : tous les utilisateurs.")
        if st.form_submit_button("Créer", type="primary"):
            try:
                c = kc.create_collection(name, me, vis, aw.workspace.key if aw else "", desc)
                st.session_state["kc_flash"] = f"Collection créée : {c['name']}."
                st.rerun()
            except Exception as e:  # noqa: BLE001
                st.error(str(e))

with t_docs:
    writable = [c for c in cols if kc.can_write(c, me, keys, admin)]
    if not cols:
        st.info("Créez d'abord une collection.")
    else:
        cid = st.selectbox("Collection", [c["collection_id"] for c in cols], format_func=lambda x: by_id[x]["name"],
                           key="kc_doc_col")
        docs = kc.documents([cid])
        if docs:
            st.dataframe(pd.DataFrame([{"Document": d["file_name"], "Format": d["format"], "Statut": STATUS[d["status"]],
                                        "Passages": d["chunks"], "Erreur": d["error"] or "", "Déposé par": d["uploaded_by"],
                                        "Identifiant": d["doc_id"]} for d in docs]), hide_index=True,
                         use_container_width=True)
        if by_id[cid] in writable:
            files = st.file_uploader("Déposer des documents", accept_multiple_files=True,
                                     type=[e.lstrip(".") for e in KC.X.FORMATS])
            if files and st.button("Déposer et indexer", type="primary"):
                msgs = []
                for f in files:
                    try:
                        d = kc.upload(cid, f.name, f.getvalue(), me, keys, admin)
                        if d.get("inchange"):
                            msgs.append(f"{f.name} : inchangé (déjà indexé)")
                            continue
                        with st.spinner(f"Extraction et indexation : {f.name}"):
                            r = kc.index_document(d["doc_id"])
                        msgs.append(f"{f.name} : {STATUS[r['status']]}" + (f" ({r['chunks']} passages)" if r.get("chunks")
                                                                          else f" — {r.get('error', '')}"))
                    except Exception as e:  # noqa: BLE001
                        msgs.append(f"{f.name} : échec — {e}")
                st.session_state["kc_flash"] = " · ".join(msgs)
                st.rerun()
            sel = st.selectbox("Document", [None] + [d["doc_id"] for d in docs], key="kc_doc_sel",
                               format_func=lambda x: "—" if x is None else next(d["file_name"] for d in docs
                                                                                 if d["doc_id"] == x))
            c1, c2 = st.columns(2)
            if sel and c1.button("Réindexer"):
                r = kc.index_document(sel)
                st.session_state["kc_flash"] = f"Réindexation : {STATUS[r['status']]} {r.get('error', '')}"
                st.rerun()
            if sel and c2.button("Supprimer (fichier et passages)"):
                kc.delete_document(sel, me, keys, admin)
                st.session_state["kc_flash"] = "Document supprimé ; ses passages ne sont plus servis."
                st.rerun()
        else:
            st.caption("Lecture seule : dépôt réservé au propriétaire et aux membres du Workspace de la collection.")

with t_search:
    q = st.text_input("Question", key="kc_q")
    pick = st.multiselect("Collections (vide : toutes celles accessibles)", list(by_id), format_func=lambda x: by_id[x]["name"])
    k = st.slider("Nombre d'extraits", 1, 10, 5)
    rr = st.toggle("Reranking", value=True)
    if q.strip():
        try:
            res = kc.search(q, me, keys, admin, pick or None, k=k, use_rerank=rr)
            if not res["resultats"]:
                st.info("Aucun extrait pertinent dans les collections accessibles.")
            for r in res["resultats"]:
                with st.container(border=True):
                    st.markdown(f"**[{r['ref']}] {r['citation']}** · {r['collection']} · score {r['score']}")
                    st.write(r["extrait"])
                    st.caption(r["lien"])
            if res["resultats"] and st.button("Répondre avec HAKIM (réponse citée)"):
                st.session_state["hakim_prefill"] = (f"Réponds à partir du Knowledge Center, avec citations : {q}")
                st.switch_page("views/hakim.py")
        except Exception as e:  # noqa: BLE001
            st.error(str(e))

with t_an:
    all_docs = [d for d in kc.documents(list(by_id)) if d["status"] == "indexe"]
    mode = st.radio("Analyse", ["resume", "comparaison"], horizontal=True,
                    format_func={"resume": "Résumé", "comparaison": "Comparaison"}.get)
    chosen = st.multiselect("Documents indexés", [d["doc_id"] for d in all_docs], max_selections=5,
                            format_func=lambda x: next(d["file_name"] for d in all_docs if d["doc_id"] == x))
    if chosen and st.button("Analyser avec HAKIM", type="primary"):
        names = ", ".join(next(d["file_name"] for d in all_docs if d["doc_id"] == x) for x in chosen)
        st.session_state["hakim_prefill"] = (f"{'Résume' if mode == 'resume' else 'Compare'} les documents {names} "
                                             f"({', '.join(chosen)}) avec analyser_documents, chaque point cité.")
        st.switch_page("views/hakim.py")


# -- V1 L7b : évaluation sur jeu de référence, Knowledge Agent -------------------------------------------------
from backend.knowledge import access as KA  # noqa: E402
from backend.knowledge import evaluation as KE  # noqa: E402

with t_eval:
    st.caption("Mesure la qualité de la recherche sur un jeu de référence (question, document et page attendus) : "
               "rang du bon passage, citation exacte, couverture, et absence de fuite hors droits. Seuils proposés "
               f"(à valider par le Data Office) : {KE.PROPOSED_THRESHOLDS}.")
    sets = KE.available_sets()
    e1, e2, e3 = st.columns([2, 3, 1])
    sname = e1.selectbox("Jeu de référence", sets, key="kc_eval_set")
    ecols = e2.multiselect("Collections évaluées", list(by_id), format_func=lambda x: by_id[x]["name"], key="kc_eval_cols")
    k = e3.number_input("k", 1, 10, 5, key="kc_eval_k")
    if sname:
        ref = KE.load_set(sname)
        st.caption(f"{ref['description']} · {len(ref['cas'])} cas")
    if st.button("Lancer l'évaluation", type="primary", disabled=not (sname and ecols)):
        with st.spinner("Évaluation en cours…"):
            rep = KE.run(lambda q: kc.search(q, me, keys, admin, ecols, k=int(k)), ref["cas"], k=int(k))
            try:
                rid = state.evaluation_log().record(sname, ecols, me, rep, "vector" if kc.index else "plein_texte")
                st.success(f"Évaluation {rid} enregistrée.")
            except Exception as e:  # noqa: BLE001
                st.warning(f"Évaluation non enregistrée : {e}")
        m = rep["metriques"]
        c = st.columns(5)
        for col, (lab, key) in zip(c, [("hit@1", "hit_at_1"), (f"hit@{m['k']}", "hit_at_k"), ("MRR", "mrr"),
                                       ("Couverture", "couverture_mots"), ("Fuites", "fuites")]):
            col.metric(lab, m[key])
        (st.success if m["conforme_aux_seuils_proposes"] else st.warning)(
            "Conforme aux seuils proposés" if m["conforme_aux_seuils_proposes"] else "En dessous des seuils proposés")
        st.dataframe(pd.DataFrame(rep["cas"]), hide_index=True, use_container_width=True)
    try:
        hist = state.evaluation_log().history()
        if hist:
            st.markdown("**Historique**")
            st.dataframe(pd.DataFrame(hist), hide_index=True, use_container_width=True)
    except Exception:  # noqa: BLE001
        pass

with t_agent:
    st.caption("Crée en brouillon un agent documentaire relié à vos collections : un seul outil en lecture, réponses "
               "citées [document, page], extraits traités comme des données (anti-injection). Il ne voit jamais plus "
               "que l'utilisateur qui l'interroge. Publication : circuit de validation habituel.")
    a1, a2 = st.columns(2)
    aname = a1.text_input("Prénom de l'agent", "Agent documentaire", max_chars=80, key="kc_ag_name")
    acols = a2.multiselect("Collections", list(by_id), format_func=lambda x: by_id[x]["name"], key="kc_ag_cols")
    if st.button("Créer le Knowledge Agent (brouillon)", type="primary", disabled=not acols):
        try:
            from backend import personas as _pp
            meta, cfg = KA.preset(aname, [by_id[c]["name"] for c in acols], state.settings().default_model,
                                  handle=_pp.suggest_handle(aname))
            aid = state.repository().create_agent(meta, cfg, me, "brouillon")
            aw = state.active_workspace()
            state.agent_extensions().save(aid, aw.workspace.key if aw else "", acols, me,
                                          [c["collection_id"] for c in cols], keys)
            state.refresh_data()
            st.success(f"Agent {aname} créé en brouillon ({aid}). Testez-le dans Chat & Test, puis soumettez-le "
                       "depuis Agent Builder.")
        except Exception as e:  # noqa: BLE001
            st.error(f"Création impossible : {e}")
