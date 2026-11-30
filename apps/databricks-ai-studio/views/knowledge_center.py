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

t_col, t_docs, t_search, t_an = st.tabs(["Collections", "Documents", "Recherche citée", "Analyse documentaire"])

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
