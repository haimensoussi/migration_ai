"""C03 — EIA Factory native du Workspace (le Workspace est la racine fonctionnelle).

Aucun nouveau moteur : la découverte, l'architecture (AG10), la WorkforceSpec, la simulation, la validation et
l'activation restent celles du Transformation Center et de l'EIA Factory existants. Pour fonctionner, ces moteurs ont
besoin d'un plan : le Workspace crée donc lui-même un plan *technique*, rattaché par context.workspace_id et marqué
context._technique, invisible pour l'utilisateur. Un plan par Workspace = isolation de la découverte, de
l'architecture, des AI Employees, des objectifs, des missions et des livrables (tous rangés par plan).

Règles :
- un Workspace ne réutilise jamais un plan existant (aucun rattachement par sources communes) ;
- v1 : découverte par Databricks Unity Catalog avec l'identité de l'utilisateur ; les autres connexions sont
  enregistrées et affichées, sans découverte ;
- plusieurs catalogues et schémas : une découverte par schéma, puis fusion (liens probables : intra-schéma).
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

TECH_KEY = "_technique"
DEFAULT_CONNECTION = "databricks-uc"
STEPS = (("discovery", "Discovery"), ("architecture", "AI Workforce Architecture"),
         ("simulation_validation", "Simulation & Validation"), ("build_deploy", "Build & Deploy"))
MAX_TABLES = 30                     # même borne de coût que transformation.MAX_TABLES, pour tout le domaine
_PART = re.compile(r"^[A-Za-z0-9_\-]{1,255}$")


class FactoryError(ValueError):
    pass


def _ctx(v: Any) -> dict:
    if isinstance(v, dict):
        return v
    try:
        return json.loads(v) if v else {}
    except (TypeError, ValueError):
        return {}


# --- Connexions ---------------------------------------------------------------------------------------------------
def connections(conns: list | None = None) -> list[dict]:
    """Connexion par défaut (Unity Catalog, identité de l'utilisateur) + connexions du référentiel (affichées)."""
    out = [{"id": DEFAULT_CONNECTION, "nom": "Databricks Unity Catalog (votre identité)", "technologie": "databricks",
            "statut": "active", "decouverte": True, "detail": "Découverte avec vos droits Unity Catalog."}]
    for c in conns or []:
        out.append({"id": c.connection_id, "nom": c.name or c.connection_id, "technologie": c.technology,
                    "statut": c.status, "decouverte": False,
                    "detail": "Enregistrée ; découverte non disponible en v1 (Databricks Unity Catalog uniquement)."})
    return out


def check_connection(connection_id: str, conns: list | None = None) -> dict:
    cid = connection_id or DEFAULT_CONNECTION
    c = next((x for x in connections(conns) if x["id"] == cid), None)
    if c is None:
        raise FactoryError(f"Connexion inconnue : {cid}")
    if not c["decouverte"]:
        raise FactoryError(f"{c['nom']} : {c['detail']}")
    return c


# --- Domaine de données -------------------------------------------------------------------------------------------
def group_sources(sources: Any) -> dict[tuple[str, str], list[str]]:
    """Tables complètes catalog.schema.table -> {(catalogue, schéma): [tables]} (ordre conservé, sans doublon)."""
    groups: dict[tuple[str, str], list[str]] = {}
    seen = set()
    for s in sources or ():
        parts = str(s).strip().split(".")
        if len(parts) != 3 or not all(_PART.match(p) for p in parts):
            raise FactoryError(f"Source invalide : « {s} » (format attendu : catalogue.schema.table).")
        key = ".".join(parts).lower()
        if key in seen:
            continue
        seen.add(key)
        groups.setdefault((parts[0], parts[1]), []).append(parts[2])
    n = sum(len(v) for v in groups.values())
    if not n:
        raise FactoryError("Domaine de données vide : sélectionnez au moins une table.")
    if n > MAX_TABLES:
        raise FactoryError(f"{n} tables dans le domaine : {MAX_TABLES} au maximum.")
    return groups


def merge_discoveries(parts: list[dict]) -> dict:
    """Fusion de découvertes par schéma (même contrat que transformation.discover)."""
    if not parts:
        raise FactoryError("Aucune découverte à fusionner.")
    if len(parts) == 1:
        return parts[0]
    out = dict(parts[0])
    for k in ("tables", "liens_probables", "constats", "donnees_sensibles"):
        out[k] = [x for p in parts for x in (p.get(k) or [])]
    out["perimetre"] = " ; ".join(str(p.get("perimetre") or "") for p in parts)
    out["selections"] = [p.get("selection") for p in parts]
    warns = [p["avertissement_etiquettes"] for p in parts if p.get("avertissement_etiquettes")]
    if warns:
        out["avertissement_etiquettes"] = " ; ".join(warns)
    out["limite_fusion"] = "Liens probables recherchés à l'intérieur de chaque schéma (pas entre schémas)."
    return out


# --- Plan technique (invisible) -----------------------------------------------------------------------------------
def technical_plan(plans: list[dict], workspace_id: str) -> dict | None:
    """Plan technique du Workspace parmi les plans visibles (jamais un plan métier existant)."""
    own = [p for p in plans or [] if (c := _ctx(p.get("context"))).get("workspace_id") == workspace_id
           and (c.get(TECH_KEY) or {}).get("workspace_id") == workspace_id and p.get("status") != "archive"]
    return sorted(own, key=lambda p: str(p.get("created_at") or ""))[-1] if own else None


def ensure_plan(tc, manifest: Any, user: str, plans: list[dict], connection_id: str = "", conns: list | None = None,
                now: Callable[[], str] | None = None) -> tuple[dict, bool]:
    """Plan technique du Workspace, créé au besoin (TransformationService existant). Idempotent."""
    existing = technical_plan(plans, manifest.workspace_id)
    if existing:
        return existing, False
    conn = check_connection(connection_id, conns)
    group_sources(manifest.sources)                                  # domaine valide avant toute écriture
    p = tc.create(f"Workspace · {manifest.name}"[:120], user)
    pid = p["plan_id"]
    tc._set_internal(pid, user, "workspace_id", manifest.workspace_id)
    tc._set_internal(pid, user, TECH_KEY, {"workspace_id": manifest.workspace_id, "connexion": conn["id"],
                                          "sources": list(manifest.sources),
                                          "cree_le": now() if now else p.get("created_at", "")})
    fields = {"secteur": manifest.domain, "objectifs": "\n".join(manifest.objectives or ())}
    tc.set_context(pid, user, {k: v for k, v in fields.items() if v})
    return tc.get(pid, user, True), True


def discover(tc, plan_id: str, user: str, sources: Any, run: Callable[[str, str, list[str]], dict]) -> dict:
    """Découverte du domaine : une découverte par schéma (moteur existant), fusion, enregistrement sur le plan."""
    groups = group_sources(sources)
    (cat, sch), first = next(iter(groups.items()))
    tc.set_perimeter(plan_id, user, cat, sch, first)
    tc._set_internal(plan_id, user, "_perimetres", [{"catalogue": c, "schema": s, "tables": t}
                                                    for (c, s), t in groups.items()])
    merged = merge_discoveries([run(c, s, t) for (c, s), t in groups.items()])
    tc.set_discovery(plan_id, user, merged)
    ok = [t for t in merged.get("tables") or [] if "erreur" not in t]
    return {"schemas": len(groups), "tables": len(ok), "tables_en_erreur": len(merged.get("tables") or []) - len(ok),
            "liens": len(merged.get("liens_probables") or []), "constats": len(merged.get("constats") or [])}


def go_live(arch: dict | None, team_status: dict[str, str], *, owner: bool, team_admin: bool,
            blockers: dict[str, list[str]] | None = None) -> dict:
    """B — Mise en service : étapes restantes, responsable, validation requise et droit d'agir de l'utilisateur.

    Lecture seule : chaque ligne renvoie vers l'action existante (aucune n'est déclenchée ici). Les validations ne
    sont jamais contournées : publication des équipes par un administrateur, activation par le propriétaire."""
    arch = arch or {}
    status = arch.get("status") or ""
    dep = arch.get("deployment") or {}
    spec = (arch.get("workforce") or {}).get("spec") or {}
    teams = [t for t in dep.get("equipes") or [] if t.get("team_id")]
    org_ok = status in ("eia_valide", "deployee")
    built = bool(dep.get("agents")) and status == "deployee"
    published = bool(teams) and all(team_status.get(t["team_id"]) == "publie" for t in teams)
    active = spec.get("statut") == "active"
    rows = [
        ("organisation", "Organisation validée", org_ok, "Propriétaire du Workspace", owner,
         "Valider l'organisation (BUILD · Simulation & Validation)", bool(spec)),
        ("brouillons", "AI Employees construits en brouillon", built, "Propriétaire du Workspace", owner,
         "Construire les AI Employees (BUILD · Build & Deploy)", org_ok),
        ("publication", "AI Team publiée", published, "Administrateur des équipes", team_admin,
         "Publier l'équipe (Administration · Validation des publications)", built),
        ("activation", "Version de l'AI Workforce activée", active, "Propriétaire du Workspace", owner,
         "Activer la version (BUILD · Versions et activation)", built and published),
    ]
    out, blocked = [], False
    for key, title, done, who, can, action, ready in rows:
        etat = "fait" if done else ("bloque" if blocked or not ready else "a_faire")
        out.append({"id": key, "titre": title, "etat": etat, "responsable": who,
                    "peut_agir": bool(can and etat == "a_faire"), "validation": action,
                    "equipes": [{"handle": t.get("handle"), "statut": team_status.get(t["team_id"], "inconnu")}
                                for t in teams] if key == "publication" else [],
                    # Recette UX (SC05) : prérequis réels de la publication (AI Employees publiés, test multi-agents),
                    # lus sur les contrôles existants (teams.publish_errors, team_testing.publish_ready).
                    "blocages": [b for t in teams for b in (blockers or {}).get(t["team_id"], [])]
                    if key == "publication" and not done else []})
        blocked = blocked or not done
    return {"lignes": out, "operationnelle": all(r["etat"] == "fait" for r in out),
            "reste": [r["titre"] for r in out if r["etat"] != "fait"]}


def next_action(etapes: list[dict], live: dict | None, *, executed: int = 0, to_validate: int = 0,
                objectives_validated: int = 0, factory: bool = True) -> dict:
    """LOT01 — Prochaine action déterministe d'un Workspace (aucun LLM), calculée sur ses états réels.

    Ordre : initialisation, Discovery, architecture, validation, Build & Deploy, publication, activation, première
    mission, validation des livrables, objectif, pilotage. Renvoie {code, titre, detail, onglet}."""
    def act(code, titre, detail, onglet):
        return {"code": code, "titre": titre, "detail": detail, "onglet": onglet}
    if not factory:
        return act("initialiser", "Initialiser l'EIA Factory", "Choisir la connexion aux données du Workspace.", "BUILD")
    st = {e.get("id"): e.get("statut") for e in etapes or []}
    if st.get("discovery") != "fait":
        return act("discovery", "Lancer Discovery", "Découvrir les données du domaine (étape 1).", "BUILD")
    if st.get("architecture") != "fait":
        return act("architecture", "Construire l'AI Workforce", "Concevoir l'architecture des AI Employees (étape 2).", "BUILD")
    if st.get("simulation_validation") != "fait":
        return act("validation", "Valider l'organisation", "Simulation & Validation (étape 3) : décision humaine.", "BUILD")
    if st.get("build_deploy") != "fait":
        return act("build", "Construire les AI Employees", "Build & Deploy (étape 4) : création en brouillon.", "BUILD")
    rows = {r["id"]: r for r in (live or {}).get("lignes") or []}
    pub, actv = rows.get("publication") or {}, rows.get("activation") or {}
    if pub and pub.get("etat") != "fait":
        bl = pub.get("blocages") or []
        return act("publication", "Demander la publication" if bl else "Publication en attente",
                   ("Prérequis : " + " · ".join(bl)) if bl else f"Décision de : {pub.get('responsable')}.", "BUILD")
    if actv and actv.get("etat") != "fait":
        return act("activation", "Activer la version de l'AI Workforce", "BUILD · Mise en service · Versions et activation.", "BUILD")
    if executed == 0:
        return act("premiere_mission", "Lancer la première mission", "WORK · Mission Center : choisir un AI Employee et une mission.", "WORK")
    if to_validate:
        return act("livrables", "Consulter et valider les livrables", f"{to_validate} livrable(s) à valider (WORK · Mission Center).", "WORK")
    if objectives_validated == 0:
        return act("objectif", "Définir un objectif", "MANAGE : choisir un KPI, fixer une cible, la faire valider.", "MANAGE")
    return act("pilotage", "Piloter les objectifs", "MANAGE : suivi des écarts ; Autopilot prêt mais non planifié tant qu'aucun "
               "déclencheur réel n'est configuré.", "MANAGE")


def state(plan: dict | None, arch: dict | None) -> dict:
    """État des 4 étapes de l'EIA Factory du Workspace, lu sur le plan technique et son architecture."""
    arch = arch or {}
    status = arch.get("status") or ""
    wf = arch.get("workforce") or {}
    has_disc = bool(plan and plan.get("discovery"))
    has_eia = bool((arch.get("eia") or {}).get("agents"))
    st = {"discovery": "fait" if has_disc else "a_faire",
          "architecture": "fait" if has_eia else ("en_cours" if arch.get("mesh") else "a_faire"),
          "simulation_validation": ("fait" if status in ("eia_valide", "deployee")
                                    else "en_cours" if wf.get("spec") else "a_faire"),
          "build_deploy": "fait" if status == "deployee" else "a_faire"}
    nxt = next((k for k, _ in STEPS if st[k] != "fait"), None)
    return {"etapes": [{"id": k, "titre": t, "statut": st[k]} for k, t in STEPS], "prochaine_etape": nxt,
            "architecture": {"arch_id": arch.get("arch_id"), "statut": status} if arch else None}
