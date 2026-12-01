"""V1 L8 (FB46, D08) — Interfaces d'extension Sector Pack : contrat publié, sans framework (framework en V2, FB47).

Un Sector Pack apporte, pour un secteur, des contenus déclaratifs que le moteur générique consomme sans être
modifié : concepts (jumeau), KPI candidats, Business Skills, Team Blueprints, termes de glossaire. Tout contenu
d'un pack est une proposition « à valider » ; un pack ne contient ni code exécutable ni seuil officiel.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

CONTRACT_VERSION = "1.0"
_ID = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
KINDS = ("concepts", "kpis", "skills", "blueprints", "glossaire")


@dataclass(frozen=True)
class PackManifest:
    pack_id: str
    name: str
    version: str
    sector: str
    contract: str = CONTRACT_VERSION
    description: str = ""
    owner: str = ""                      # responsable métier du pack
    status: str = "a_valider"            # a_valider | valide | retire


@runtime_checkable
class SectorPack(Protocol):
    manifest: PackManifest

    def concepts(self) -> list[dict]: ...      # {"id", "nom", "parent"?, "attributs": [...]}
    def kpis(self) -> list[dict]: ...          # {"id", "nom", "definition", "formule"?, "statut": "à valider"}
    def skills(self) -> list[dict]: ...        # {"id", "nom", "objectif", "outils": [...]}
    def blueprints(self) -> list[dict]: ...    # {"id", "nom", "description", "roles": [{"role", "fonctions"}]}
    def glossaire(self) -> list[dict]: ...     # {"terme", "definition"}


@dataclass
class _Registry:
    packs: dict = field(default_factory=dict)


REGISTRY = _Registry()


def validate(pack) -> list[str]:
    """Contrôles du contrat (FB46). Une liste vide = pack conforme."""
    errs = []
    if not isinstance(pack, SectorPack):
        return ["Le pack n'implémente pas le contrat SectorPack (manifest + 5 méthodes)."]
    m = pack.manifest
    if not _ID.match(m.pack_id or ""):
        errs.append("pack_id : minuscules, chiffres et _ (3 à 41 caractères).")
    if not _SEMVER.match(m.version or ""):
        errs.append("version : format x.y.z attendu.")
    if m.contract.split(".")[0] != CONTRACT_VERSION.split(".")[0]:
        errs.append(f"Contrat {m.contract} incompatible avec {CONTRACT_VERSION}.")
    if not m.name or not m.sector:
        errs.append("name et sector obligatoires.")
    for kind in KINDS:
        try:
            items = getattr(pack, kind)()
        except Exception as e:  # noqa: BLE001 - un pack défaillant est refusé, le moteur continue
            errs.append(f"{kind} : erreur {type(e).__name__}.")
            continue
        if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
            errs.append(f"{kind} : liste d'objets attendue.")
            continue
        key = "terme" if kind == "glossaire" else "id"
        ids = [i.get(key) for i in items]
        if any(not x for x in ids) or len(set(ids)) != len(ids):
            errs.append(f"{kind} : identifiants ({key}) obligatoires et uniques.")
        for i in items:
            if any(callable(v) for v in i.values()):
                errs.append(f"{kind} : aucun code exécutable dans un pack.")
                break
        if kind == "kpis" and any(i.get("seuil") is not None and i.get("statut") != "à valider" for i in items):
            errs.append("kpis : un seuil ne peut être livré que « à valider ».")
    return errs


def register(pack) -> None:
    errs = validate(pack)
    if errs:
        raise ValueError("Sector Pack refusé : " + " ".join(errs))
    REGISTRY.packs[pack.manifest.pack_id] = pack


def unregister(pack_id: str) -> None:
    REGISTRY.packs.pop(pack_id, None)


def packs() -> list:
    return list(REGISTRY.packs.values())


def contributions(kind: str) -> list[dict]:
    """Contenus de tous les packs enregistrés pour un type, avec leur origine (consommés par la Marketplace)."""
    if kind not in KINDS:
        raise ValueError(kind)
    out = []
    for p in packs():
        for i in getattr(p, kind)():
            out.append({**i, "pack_id": p.manifest.pack_id, "pack": p.manifest.name, "statut_pack": p.manifest.status,
                        "validation": "à valider"})
    return out
