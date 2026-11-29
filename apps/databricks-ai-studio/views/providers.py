"""Provider Management Center (V0.3, lot V3-12) : inventaire, santé, métriques et profil du Workspace."""
import streamlit as st

from backend.providers.errors import ProviderError
from backend.providers.profiles import ProfileStore
from backend.providers.resolver import _global_provider
from backend.services import provider_center as pc
from ui import state

st.title("Providers")
st.caption("Python First — Databricks Default — OpenAI Enabled — Azure & NVIDIA Ready")
s = state.settings()
user = state.current_user()
is_admin = user.email.lower() in s.tool_admins

tab_inv, tab_health, tab_metrics, tab_profile = st.tabs(["Inventaire", "Santé", "Métriques", "Profil du Workspace"])
with tab_inv:
    st.dataframe(pc.catalogue_rows(), use_container_width=True, hide_index=True)
    st.caption("validé : activable par un profil · disponible : implémenté, en attente de recette · "
               "test : hors ligne uniquement · prévu : non développé")
with tab_health:
    if st.button("Contrôler la santé des Providers de ma session"):
        try:
            st.dataframe(pc.health_rows(state.user_providers()), use_container_width=True, hide_index=True)
        except Exception as e:  # noqa: BLE001 - affichage
            st.error(f"Contrôle impossible : {type(e).__name__}")
with tab_metrics:
    rows = pc.metrics_rows()
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info("Aucun appel mesuré depuis le démarrage de l'App.")
with tab_profile:
    store = ProfileStore(state.app_providers().data, s.full_name("provider_profiles"))
    ws_id = st.text_input("Workspace", value="default")
    try:
        current = store.get(ws_id)
    except ProviderError as e:
        current = None
        st.warning(f"Profil illisible : {e}")
    st.caption("Sans profil, la configuration globale de l'App s'applique.")
    with st.form("profile"):
        def _label(f):
            return lambda v: v or f"configuration globale ({_global_provider(f, s)})"
        providers = {f: st.selectbox(pc.FAMILY_LABELS[f], [""] + pc.activable(f), format_func=_label(f),
                                     index=([""] + pc.activable(f)).index((current.providers.get(f, "") if current else ""))
                                     if (current.providers.get(f, "") if current else "") in pc.activable(f) else 0,
                                     disabled=not is_admin) for f in ("data", "llm", "embedding", "vector_store", "storage")}
        models = {"llm": st.text_input("Modèle LLM (fournisseur:modèle)", value=(current.models.get("llm", "") if current else ""),
                                       disabled=not is_admin),
                  "embedding": st.text_input("Modèle d'embedding", value=(current.models.get("embedding", "") if current else ""),
                                             disabled=not is_admin)}
        secrets = {"openai": st.text_input("Référence du secret OpenAI (env:NOM ou secret:scope/clé)",
                                           value=(current.secrets.get("openai", "") if current else ""),
                                           disabled=not is_admin)}
        if st.form_submit_button("Enregistrer", disabled=not is_admin):
            try:
                pc.save_profile(store, ws_id, providers, models, secrets, actor=user.email, is_admin=is_admin)
                st.success("Profil enregistré.")
            except (ProviderError, ValueError) as e:
                st.error(str(e))
    if not is_admin:
        st.info("Lecture seule : seuls les administrateurs modifient les Providers.")
