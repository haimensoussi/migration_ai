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

tab_inv, tab_conn, tab_health, tab_metrics, tab_profile = st.tabs(
    ["Inventaire", "Connexions", "Santé", "Métriques", "Profil du Workspace"])
with tab_inv:
    st.dataframe(pc.catalogue_rows(), use_container_width=True, hide_index=True)
    st.caption("validé : activable par un profil · disponible : implémenté, en attente de recette · "
               "test : hors ligne uniquement · prévu : non développé")
with tab_health:
    st.caption("Toutes les familles : données, modèles, catalogue, identité, stockage, embeddings, Vector Store, jobs.")
    if st.button("Contrôler la santé des Providers de ma session"):
        try:
            from types import SimpleNamespace
            w, sql, _ = state.user_session()
            st.dataframe(pc.supervision_rows(state.user_providers(), state.provider_settings(),
                                             SimpleNamespace(workspace=w, sql=sql)),
                         use_container_width=True, hide_index=True)
        except Exception as e:  # noqa: BLE001 - affichage
            st.error(f"Contrôle impossible : {type(e).__name__}")
    hist = pc.supervision_history()
    if hist:
        with st.expander(f"Journal de supervision ({len(hist)} contrôles)"):
            st.dataframe(hist, use_container_width=True, hide_index=True)
with tab_conn:
    from backend.providers import connections as cx
    cstore = cx.ConnectionStore(state.app_providers().data, s.full_name("provider_connections"))
    st.caption("Configurer → Tester → Valider → Activer → Superviser. Aucune valeur secrète : références "
               "env:NOM ou secret:scope/clé uniquement.")
    conns = cstore.list()
    st.dataframe(pc.connection_rows(conns), use_container_width=True, hide_index=True)
    labels = {c.connection_id: f"{c.name} ({c.technology}, {c.status})" for c in conns}
    choice = st.selectbox("Connexion", ["(nouvelle)"] + list(labels), format_func=lambda k: labels.get(k, k))
    cur = next((c for c in conns if c.connection_id == choice), None)
    tech = st.selectbox("Technologie", list(cx.TECHNOLOGIES), format_func=lambda k: cx.TECHNOLOGIES[k].label,
                        index=list(cx.TECHNOLOGIES).index(cur.technology) if cur else 0,
                        disabled=cur is not None or not is_admin)
    t = cx.TECHNOLOGIES[tech]
    base = cur or cx.new_connection(tech, "", connection_id="")
    with st.form("connexion"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Nom", value=base.name)
        ws = c2.text_input("Workspace associé", value=base.workspace_id)
        endpoint = c1.text_input("URL / endpoint", value=base.endpoint)
        port = c2.number_input("Port", 1, 65535, int(base.port))
        protocol = c1.text_input("Protocole", value=base.protocol)
        api_version = c2.text_input("Version de l'API", value=base.api_version)
        auth = c1.selectbox("Authentification", list(t.auth), index=list(t.auth).index(base.auth_method)
                            if base.auth_method in t.auth else 0)
        secret = c2.text_input("Référence du secret", value=base.secret_ref, placeholder="secret:ai-studio/openai-key")
        tenant = c1.text_input("Tenant ID", value=base.tenant_id)
        client = c2.text_input("Client ID", value=base.client_id)
        res = st.text_area(f"Ressources (JSON : {', '.join(t.resources) or 'aucune attendue'})",
                           value=pc.to_json(base.resources))
        params = st.text_area("Paramètres spécifiques (JSON)", value=pc.to_json(base.params))
        c3, c4 = st.columns(2)
        timeout = c3.number_input("Timeout (s)", 1.0, 600.0, float(base.timeout_s))
        retries = c4.number_input("Reprises", 0, 10, int(base.retries))
        st.caption(f"Documentation : {t.doc} · Flux : {t.flow}")
        if st.form_submit_button("1. Configurer (enregistrer)", disabled=not is_admin):
            try:
                c = pc.connection_from_form(base, tech, name=name, workspace_id=ws, endpoint=endpoint, port=port,
                                            protocol=protocol, api_version=api_version, auth_method=auth,
                                            secret_ref=secret, tenant_id=tenant, client_id=client, resources=res,
                                            params=params, timeout_s=timeout, retries=retries)
                cstore.configure(c, actor=user.email, is_admin=is_admin)
                state.active_connections.clear()
                st.success("Connexion enregistrée (statut : configuree).")
                st.rerun()
            except (ProviderError, ValueError) as e:
                st.error(str(e))
    if cur is not None:
        b1, b2, b3, b4 = st.columns(4)
        try:
            if b1.button("2. Tester", disabled=not is_admin):
                result = cx.test_connection(cur)
                cstore.record_test(cur, result, actor=user.email, is_admin=is_admin)
                (st.success if result["ok"] else st.error)(
                    f"Test {'réussi' if result['ok'] else 'en échec'} ({result['duree_ms']} ms) {result['conseil']}")
                st.json(result)
            if b2.button("3. Valider", disabled=not is_admin):
                cstore.validate(cur, actor=user.email, is_admin=is_admin)
                st.rerun()
            if b3.button("4. Activer", disabled=not is_admin):
                cstore.activate(cur, actor=user.email, is_admin=is_admin)
                state.active_connections.clear()
                st.rerun()
            if b4.button("Désactiver", disabled=not is_admin):
                cstore.deactivate(cur, actor=user.email, is_admin=is_admin)
                state.active_connections.clear()
                st.rerun()
        except (ProviderError, ValueError) as e:
            st.error(str(e))
        if cur.last_test:
            with st.expander("5. Superviser : dernier test"):
                st.json(dict(cur.last_test))
with tab_metrics:
    from backend.runtime.identity_audit import AUDIT
    from backend.runtime.metering import LEDGER
    usage = LEDGER.summary()
    if usage:
        st.markdown("**Jetons et coûts par agent** (coût évalué seulement si AI_STUDIO_MODEL_PRICES est renseigné)")
        st.dataframe(usage, use_container_width=True, hide_index=True)
    alerts = AUDIT.rows(only_alerts=True)
    st.markdown(f"**Audit d'identité** : {len(AUDIT.rows())} appel(s) d'outils tracé(s), {len(alerts)} écart(s).")
    if alerts:
        st.dataframe(alerts, use_container_width=True, hide_index=True)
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
