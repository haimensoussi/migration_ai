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
