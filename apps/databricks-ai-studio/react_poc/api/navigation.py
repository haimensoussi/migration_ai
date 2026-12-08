"""Navigation dynamique de DISCOVERY (RUN - TRANSFORM - GROW), servie par l'API au frontend React.

Chaque entree declare honnetement son etat :
- "operationnel" : page React branchee sur un service existant du Core ;
- "streamlit"    : fonctionnalite existante non encore migree, ouverte dans l'application Streamlit de reference ;
- "a_venir"      : capacite future, non developpee (jamais presentee comme operationnelle).
L'etat "a_venir" des capacites reservees est lu dans le registre de capacites du Core (capabilities.RESERVED),
pas code en dur : quand une capacite sera publiee, l'entree changera d'etat sans modifier le frontend.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

OPERATIONNEL, STREAMLIT, A_VENIR = "operationnel", "streamlit", "a_venir"


@dataclass(frozen=True)
class Entry:
    id: str
    label: str
    icon: str                       # nom d'icone Lucide
    route: str = ""                 # route React (etat operationnel)
    page: str = ""                  # page Streamlit de reference (etat streamlit)
    capability: str = ""            # capacite du registre Core (etat a_venir si reservee)
    core: str = ""                  # Core fonctionnel concerne (6 Cores DISCOVERY)


@dataclass(frozen=True)
class Group:
    id: str
    label: str
    icon: str
    entries: tuple[Entry, ...] = field(default_factory=tuple)
    pillar: str = ""


T, E, P, K, D, G = ("Transformation Core", "Enterprise Intelligence Core", "Physical Intelligence Core",
                    "Knowledge & Learning Core", "Decision & Automation Core", "Governance & Security Core")

MENU: tuple[Group, ...] = (
    Group("run", "RUN", "Activity", pillar="Piloter l'entreprise", entries=(
        Entry("enterprise_cockpit", "Enterprise Cockpit", "Gauge", route="/run/cockpit", core=E),
        Entry("business_cockpits", "Business Cockpits", "BarChart3", route="/run/business-cockpits", core=E),
        Entry("decision_center", "Decision Center", "Scale", route="/run/decisions", core=D),
        Entry("action_center", "Action Center", "Zap", route="/run/actions", core=D),
        Entry("learning", "Suivi et apprentissage", "GraduationCap", route="/run/learning", core=K),
        Entry("missions", "Missions et pr\u00e9dictions", "Target", route="/run/missions", core=E),
        Entry("alertes", "Alertes intelligentes", "BellRing", route="/run/alertes", core=E),
        Entry("business_portal", "Business Portal", "Store", route="/run/business-portal", core=E),
        Entry("physical_twin", "Jumeaux num\u00e9riques", "Box", capability="PHYSICAL_CORE", core=P),
    )),
    Group("transform", "TRANSFORM", "Workflow", pillar="Transformer l'entreprise", entries=(
        Entry("factory_portal", "Factory Portal", "Factory", route="/transform/factory", core=T),
        Entry("transformation_center", "Transformation Center", "Route", route="/transform/plans", core=T),
        Entry("agent_mesh", "Agent Mesh", "Network", route="/transform/mesh", core=T),
        Entry("maker_studio", "Maker Studio", "Hammer", route="/transform/maker", core=T),
        Entry("agent_builder", "Agent Builder", "Bot", route="/transform/maker/agents", core=T),
        Entry("tool_builder", "Tool Builder", "Wrench", route="/transform/maker/tools", core=T),
        Entry("flux_builder", "Flux Builder", "Workflow", route="/transform/maker/flux", core=D),
        Entry("business_skills", "Business Skills", "Puzzle", route="/transform/skills", core=K),
        Entry("eia_factory", "EIA Factory (Team Builder)", "Building2", route="/transform/eia-factory", core=E),
        Entry("enterprise_twin", "Enterprise Twin Factory", "Boxes", capability="ENT_TWIN", core=E),
        Entry("physical_twin_factory", "Physical Twin Factory", "Cpu", capability="PHYSICAL_CORE", core=P),
    )),
    Group("grow", "GROW", "TrendingUp", pillar="D\u00e9velopper l'entreprise", entries=(
        Entry("strategy_growth", "Strategy & Growth Center", "Compass", route="/grow", capability="GROWTH_STRATEGY",
              core=E),
    )),
    Group("marketplace", "Marketplace", "ShoppingBag", entries=(
        Entry("marketplace", "Marketplace", "ShoppingBag", route="/marketplace", core=K),
        Entry("sector_packs", "Sector Packs", "Package", route="/marketplace/packs", core=K),
    )),
    Group("shared", "Ressources partag\u00e9es", "Library", entries=(
        Entry("agents", "Catalogue d'agents", "Bot", route="/resources/agents", core=T),
        Entry("teams", "Catalogue d'\u00e9quipes", "Users", route="/resources/teams", core=T),
        Entry("tools", "AI Tools Center", "Wrench", route="/resources/tools", core=T),
        Entry("knowledge", "Knowledge Center", "BookOpen", route="/resources/knowledge", core=K),
    )),
    Group("governance", "Gouvernance", "ShieldCheck", entries=(
        Entry("proposals", "Validations Factory", "ClipboardCheck", route="/governance", core=G),
        Entry("capabilities", "Capacit\u00e9s", "Layers", route="/governance/capabilities", core=G),
        Entry("monitoring", "Monitoring", "LineChart", route="/governance/monitoring", core=G),
        Entry("validation", "Validation des publications", "ClipboardCheck", route="/governance/validation", core=G),
        Entry("policies", "Politiques", "FileLock", route="/governance/policies", core=G),
        # Assessment : la page Streamlit n'est qu'une annonce de phase 2 (aucune fonction) -> etat "a_venir".
        Entry("assessment", "Assessment", "ClipboardList", core=G),
        Entry("providers", "Providers et connexions", "Plug", route="/governance/providers", core=G),
    )),
)


def streamlit_url(page: str) -> str | None:
    """Lien vers la page Streamlit de reference (DISCOVERY_STREAMLIT_URL) ; None si non configure."""
    base = os.environ.get("DISCOVERY_STREAMLIT_URL", "").strip().rstrip("/")
    return f"{base}/{Path(page).stem}" if base and page else None


def reserved_capabilities() -> dict[str, dict]:
    """Capacites reservees du registre Core : {cap_id: {nom, version_cible, description}}."""
    from backend.factory.capabilities import RESERVED, RESERVEE, CapabilityRegistry
    reg = CapabilityRegistry()
    out = {}
    for r in RESERVED:
        cur = reg.get(r.cap_id)
        if cur is not None and cur.status == RESERVEE:
            out[r.cap_id] = {"nom": r.name, "version_cible": r.target_version, "description": r.description}
    return out


def entry_state(e: Entry, reserved: dict[str, dict]) -> dict:
    if e.capability and e.capability in reserved:
        r = reserved[e.capability]
        return {"etat": A_VENIR, "detail": f"{r['nom']} : {r['description']} (cible {r['version_cible']})."}
    if e.route:
        return {"etat": OPERATIONNEL, "detail": ""}
    if e.page:
        url = streamlit_url(e.page)
        return {"etat": STREAMLIT, "url": url,
                "detail": "Fonctionnalit\u00e9 existante, pas encore migr\u00e9e : disponible dans l'application Streamlit."
                          + ("" if url else " (DISCOVERY_STREAMLIT_URL non configur\u00e9)")}
    return {"etat": A_VENIR, "detail": "Capacit\u00e9 non d\u00e9velopp\u00e9e."}


def menu(workspaces: list[dict]) -> list[dict]:
    """Menu complet : Accueil, HAKIM AI, Workspaces (registre reel), puis les groupes declares."""
    reserved = reserved_capabilities()
    out = [{"id": "home", "label": "Accueil", "icon": "Home", "entries": [
               {"id": "home", "label": "Accueil", "icon": "Home", "route": "/", "etat": OPERATIONNEL, "detail": ""}]},
           {"id": "hakim", "label": "HAKIM AI", "icon": "Sparkles", "entries": [
               {"id": "hakim", "label": "HAKIM AI", "icon": "Sparkles", "route": "/hakim", "etat": OPERATIONNEL,
                "detail": ""}]},
           {"id": "workspaces", "label": "Workspaces", "icon": "LayoutGrid", "entries": [
               {"id": f"ws:{w['workspace_id']}", "label": w["nom"], "icon": "LayoutGrid",
                "route": f"/workspaces/{w['workspace_id']}", "etat": OPERATIONNEL, "detail": w.get("domaine", "")}
               for w in workspaces if w.get("statut") != "archive"]}]
    for g in MENU:
        out.append({"id": g.id, "label": g.label, "icon": g.icon, "pilier": g.pillar,
                    "entries": [{"id": e.id, "label": e.label, "icon": e.icon, "route": e.route or None,
                                 "core": e.core, **entry_state(e, reserved)} for e in g.entries]})
    return out


def coverage() -> dict:
    """Etat de la migration : nombre d'entrees par etat (pour la recette de parite fonctionnelle)."""
    reserved = reserved_capabilities()
    counts = {OPERATIONNEL: 0, STREAMLIT: 0, A_VENIR: 0}
    for g in MENU:
        for e in g.entries:
            counts[entry_state(e, reserved)["etat"]] += 1
    return counts
