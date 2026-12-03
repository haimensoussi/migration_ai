"""V1 L1 — Navigation DISCOVERY en 6 espaces (aucun changement fonctionnel des pages)."""
from __future__ import annotations

# (espace, [(fichier, titre, icône)]) : chaque page apparaît exactement une fois.
SPACES: list[tuple[str, list[tuple[str, str, str]]]] = [
    ("Accueil", [("views/accueil.py", "Accueil", ":material/home:"),
                 ("views/hakim.py", "HakimAI", ":material/assistant:"),
                 ("views/hakim_voix.py", "HakimAI Voix", ":material/mic:")]),
    ("Factory", [("views/factory_home.py", "Accueil Factory", ":material/factory:"),          # V1.1 I5a
                 ("views/workspace_home.py", "Accueil Workspace", ":material/space_dashboard:"),
                 ("views/factory_portal.py", "Factory Portal", ":material/precision_manufacturing:"),  # V1.1 I5b
                 ("views/business_portal.py", "Business Portal", ":material/business_center:"),
                 ("views/factory_cockpit.py", "Cockpits", ":material/monitoring:")]),            # V1.1 I5c
    ("Transformer", [("views/transformation.py", "Transformation", ":material/route:")]),
    ("Construire", [("views/team_builder.py", "Team Builder", ":material/group_add:"),
                    ("views/business_skills.py", "Business Skills", ":material/psychology:"),
                    ("views/knowledge_center.py", "Knowledge Center", ":material/library_books:"),
                    ("views/equipes.py", "Équipes", ":material/groups:"),
                    ("views/agent_builder.py", "Agent Builder", ":material/construction:"),
                    ("views/mes_agents.py", "Mes agents", ":material/work:"),
                    ("views/agent_catalog.py", "Catalogue d'agents", ":material/category:"),
                    ("views/chat.py", "Chat & Test", ":material/forum:"),
                    ("views/tool_catalog.py", "Tool Builder", ":material/handyman:"),
                    ("views/flux.py", "Flux Builder", ":material/account_tree:"),
                    ("views/marketplace.py", "Marketplace", ":material/storefront:")]),
    ("Piloter", [("views/cockpit.py", "Cockpit", ":material/monitoring:"),
                 ("views/decisions.py", "Centre de décisions", ":material/gavel:"),
                 ("views/action_center.py", "Action Center", ":material/bolt:"),
                 ("views/missions.py", "Missions", ":material/task_alt:"),
                 ("views/notifications.py", "Notifications", ":material/notifications:"),
                 ("views/validation.py", "Validation", ":material/verified:")]),
    ("Jumeaux", [("views/agent_mesh.py", "Agent Mesh", ":material/hub:")]),
    ("Gouverner", [("views/assessment.py", "Assessment Center", ":material/fact_check:"),
                   ("views/learning.py", "Apprentissage", ":material/school:"),
                   ("views/monitoring.py", "Monitoring", ":material/monitoring:"),
                   ("views/parametres.py", "Paramètres", ":material/settings:"),
                   ("views/providers.py", "Providers", ":material/settings_input_component:")]),
]
DEFAULT_PAGE = "views/accueil.py"


def nav_position(version: str) -> str:
    """Barre horizontale (« top ») à partir de Streamlit 1.46 ; sinon menu latéral groupé par espace."""
    try:
        major, minor = (int(x) for x in version.split(".")[:2])
    except ValueError:
        return "sidebar"
    return "top" if (major, minor) >= (1, 46) else "sidebar"


def build_pages(page_factory, profile: str = "technique"):
    """{espace: [page]} construit avec page_factory(fichier, titre, icône, défaut).

    V1 L2 (FB22) : le profil « metier » ne voit pas les pages techniques (non enregistrées, donc non ouvrables)."""
    from backend.workspaces import TECHNICAL_PAGES
    hidden = TECHNICAL_PAGES if profile == "metier" else set()
    out = {space: [page_factory(f, title, icon, f == DEFAULT_PAGE) for f, title, icon in items if f not in hidden]
           for space, items in SPACES}
    return {k: v for k, v in out.items() if v}
