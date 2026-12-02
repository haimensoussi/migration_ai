"""V1.1 L20 — Workspaces de démonstration générés dynamiquement (S69-S73).

Descripteurs data/demos/<cle>/workspace.json : nom, domaine, objectifs, sources (tables Unity Catalog, « à valider »).
Un descripteur ne contient ni agent, ni équipe, ni donnée : l'organisation est générée par AG10 à partir de la
structure des sources (Zero Data Ingestion).
build() : WF-CREATE (proposition + validation humaine) -> découverte (fonction fournie par l'appelant, droits de
l'utilisateur) -> generate_org (AG10) -> apply_org (référence dans le manifeste, après validation humaine).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Callable

from backend.eia_factory import OrgError, OrgRegistry, apply_org, generate_org

DEMO_DIR = Path(__file__).resolve().parents[2] / "data" / "demos"
DEMOS = ("finance", "hr", "project", "sncf_network")
ALLOWED_KEYS = {"cle", "nom", "domaine", "description", "objectifs", "sources", "statut_sources"}
_TABLE = re.compile(r"^[A-Za-z0-9_]+\.[A-Za-z0-9_]+\.[A-Za-z0-9_]+$")


def check(d: dict) -> list[str]:
    """Problèmes d'un descripteur (vide si conforme)."""
    errs = [f"clé non autorisée : {k}" for k in d if k not in ALLOWED_KEYS]
    for k in ("cle", "nom", "domaine"):
        if not str(d.get(k) or "").strip():
            errs.append(f"{k} manquant")
    if not d.get("objectifs"):
        errs.append("au moins un objectif")
    srcs = d.get("sources") or []
    if not srcs:
        errs.append("au moins une source")
    errs += [f"source invalide : {s}" for s in srcs if not _TABLE.match(str(s))]
    return errs


def load(key: str, base: Path = DEMO_DIR) -> dict:
    if key not in DEMOS:
        raise KeyError(f"Démonstration inconnue : {key}")
    d = json.loads((base / key / "workspace.json").read_text(encoding="utf-8"))
    errs = check(d)
    if errs:
        raise ValueError(f"Descripteur {key} non conforme : " + "; ".join(errs))
    return d


def descriptors(base: Path = DEMO_DIR) -> list[dict]:
    return [load(k, base) for k in DEMOS]


def build(service, registry: OrgRegistry, key: str, discover: Callable[[list[str]], dict], approved_by: str,
          owner: str = "", base: Path = DEMO_DIR):
    """Crée (ou reprend) le Workspace de démonstration, génère et lie son organisation. Retourne (manifeste, org)."""
    d = load(key, base)
    m = service.find(d["nom"])
    if m is None:
        p = service.workflows.propose("create", owner or approved_by, set(), None, name=d["nom"], domain=d["domaine"],
                                      objectives=d["objectifs"], sources=d["sources"])
        run = service.workflows.approve(p.proposal_id, approved_by)
        if run.status != "reussi":
            raise OrgError(f"Création du Workspace {d['nom']} en échec : {run.detail}")
        m = service.engine.get(p.workspace_id)
    found = discover(list(d["sources"]))
    disc, cands = found if isinstance(found, tuple) else (found, None)
    org = generate_org(m.workspace_id, disc, cands, objectives=d["objectifs"], enterprise=d["nom"], owner=m.owner)
    return apply_org(service.engine, registry, m.workspace_id, org, approved_by), org
