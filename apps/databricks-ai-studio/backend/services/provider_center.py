"""Logique du Provider Management Center (V0.3, lot V3-12), testable sans Streamlit."""
from __future__ import annotations

from typing import Any, Mapping

from backend.providers import factory as F
from backend.providers.health import check, describe_capabilities
from backend.providers.profiles import ProfileStore, WorkspaceProviderProfile
from backend.services.observability import RECORDER

FAMILY_LABELS = {"data": "Données", "llm": "Modèles (LLM)", "catalog": "Catalogue", "identity": "Identité",
                 "storage": "Stockage", "embedding": "Embeddings", "vector_store": "Vector Store", "jobs": "Jobs"}
STATUS_ORDER = {"validé": 0, "disponible": 1, "test": 2, "prévu": 3}


def catalogue_rows() -> list[dict[str, str]]:
    rows = [{"Famille": FAMILY_LABELS.get(c["family"], c["family"]), "Provider": c["name"], "Statut": c["status"],
             "Détail": c["detail"]} for c in F.catalogue()]
    return sorted(rows, key=lambda r: (list(FAMILY_LABELS.values()).index(r["Famille"])
                                       if r["Famille"] in FAMILY_LABELS.values() else 99,
                                       STATUS_ORDER.get(r["Statut"], 9), r["Provider"]))


def activable(family: str) -> list[str]:
    return [c["name"] for c in F.catalogue() if c["family"] == family and c["status"] == "validé"]


def supervision_rows(bundle: Any, settings: Any = None, host: Any = None, profile: Any = None) -> list[dict[str, Any]]:
    """V0.3 : santé de TOUTES les familles (data, llm, catalog, identity, storage, embedding, vector_store, jobs).
    data/llm/jobs : Providers de la session ; autres familles : Provider résolu (profil ou global) construit pour
    la même identité. Chaque famille est contrôlée indépendamment."""
    from backend.providers.resolver import resolve_provider
    from backend.providers.supervision import supervise_all

    def build(f):
        if f in ("data", "llm", "jobs"):
            kind = {"data": "data_kind", "llm": "llm_kind", "jobs": "data_kind"}[f]
            return getattr(bundle, kind, "") or "", getattr(bundle, f, None)
        if f == "catalog" and getattr(bundle, "data", None) is not None and hasattr(bundle.data, "catalog"):
            return bundle.data_kind, bundle.data.catalog
        name = resolve_provider(f, settings, profile).provider
        return name, F.build_one(f, name, settings, host, bundle.identity)
    return [{"Famille": FAMILY_LABELS[s.family], "Provider": s.name, "État": s.state, "Latence (ms)": s.latency_ms,
             "Détail": s.detail, "Contrôlé à": s.checked_at} for s in supervise_all(build, settings)]


def health_rows(bundle: Any) -> list[dict[str, Any]]:
    out = []
    for family, kind_attr in (("data", "data_kind"), ("llm", "llm_kind"), ("jobs", "data_kind")):
        provider = getattr(bundle, family, None)
        if provider is None:
            continue
        st = check(family, getattr(bundle, kind_attr, "") or "", provider)
        out.append({"Famille": FAMILY_LABELS[family], "Provider": st.name, "État": st.state,
                    "Latence (ms)": st.latency_ms, "Détail": st.detail,
                    "Capacités": ", ".join(k for k, v in describe_capabilities(provider).items() if v is True)})
    return out


def metrics_rows() -> list[dict[str, Any]]:
    return [{"Famille": FAMILY_LABELS.get(m["family"], m["family"]), "Provider": m["provider"],
             "Opération": m["operation"], "Appels": m["calls"], "Erreurs": m["errors"],
             "p50 (ms)": m["p50_ms"], "p95 (ms)": m["p95_ms"], "Jetons": m["tokens"]} for m in RECORDER.summary()]


def save_profile(store: ProfileStore, workspace_id: str, providers: Mapping[str, str], models: Mapping[str, str],
                 secrets: Mapping[str, str], *, actor: str, is_admin: bool) -> WorkspaceProviderProfile:
    clean = lambda d: {k: v.strip() for k, v in d.items() if v and v.strip()}
    return store.save(WorkspaceProviderProfile(workspace_id, clean(providers), clean(models), clean(secrets)),
                      actor=actor, is_admin=is_admin)


def supervision_history() -> list[dict[str, Any]]:
    from backend.providers.supervision import JOURNAL
    return [{"Contrôlé à": s.checked_at, "Famille": FAMILY_LABELS.get(s.family, s.family), "Provider": s.name,
             "État": s.state, "Latence (ms)": s.latency_ms, "Détail": s.detail} for s in reversed(JOURNAL.history())]


def to_json(value: Any) -> str:
    import json
    return json.dumps(dict(value or {}), ensure_ascii=False, indent=1) if value else "{}"


def _obj(text: Any, label: str) -> dict:
    import json
    if isinstance(text, Mapping):
        return dict(text)
    try:
        v = json.loads(text or "{}")
    except ValueError:
        raise ValueError(f"{label} : JSON invalide.") from None
    if not isinstance(v, dict):
        raise ValueError(f"{label} : objet JSON attendu.")
    return v


def connection_from_form(base: Any, technology: str, **fields: Any):
    """Construit une connexion à partir du formulaire (identifiant créé à la première configuration)."""
    import dataclasses
    import uuid
    from backend.providers.connections import Connection
    fields["resources"] = _obj(fields.get("resources"), "Ressources")
    fields["params"] = _obj(fields.get("params"), "Paramètres")
    fields["port"], fields["retries"] = int(fields.get("port") or 443), int(fields.get("retries") or 0)
    fields["timeout_s"] = float(fields.get("timeout_s") or 30)
    fields = {k: (v.strip() if isinstance(v, str) else v) for k, v in fields.items()}
    cid = base.connection_id or f"cx_{uuid.uuid4().hex[:12]}"
    return dataclasses.replace(base, connection_id=cid, technology=technology, **fields).check() \
        if isinstance(base, Connection) else None


def connection_rows(conns: list) -> list[dict[str, Any]]:
    return [{"Nom": c.name, "Technologie": c.technology, "Workspace": c.workspace_id, "Endpoint": c.endpoint,
             "Port": c.port, "Auth": c.auth_method, "Secret (référence)": c.secret_ref or "—", "Statut": c.status,
             "Active": "oui" if c.enabled else "non",
             "Dernier test": ("réussi" if c.last_test.get("ok") else f"échec : {c.last_test.get('cause')}")
             if c.last_test else "—", "Validée par": c.validated_by or "—"} for c in conns]
