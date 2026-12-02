"""V1.1 L10 — Asset Generator (WF-AG04, service Python) : assets initiaux d'un Workspace, par référence.

Les assets du Core pointent vers les implémentations V1 existantes (payload_ref = module Python) : rien n'est
dupliqué. La génération est idempotente : relancée sur un Workspace complet, elle ne crée pas de révision.
"""
from __future__ import annotations

from backend.factory.assets import Asset, AssetRegistry
from backend.factory.lifecycle import DEFAULT_CONFIG

CORE_ASSETS = (
    Asset("tool", "execute_sql_read", "1.0.0", "Lecture SQL gouvernée", payload_ref="backend.sql_guard"),
    Asset("tool", "generate_report", "1.0.0", "Génération de rapports Excel", payload_ref="tools.excel_tools"),
    Asset("tool", "forecast", "1.0.0", "Prévision", payload_ref="backend.eia.forecast"),
    Asset("tool", "anomaly_detect", "1.0.0", "Détection d'anomalies et alertes", payload_ref="backend.eia.alerting"),
    Asset("skill", "kpi_analysis", "1.0.0", "Analyse des KPI", payload_ref="backend.eia.kpi"),
    Asset("skill", "business_skills", "1.0.0", "Catalogue de Business Skills", payload_ref="backend.business_skills"),
    Asset("engine", "eia_engine", "1.0.0", "Moteur EIA", payload_ref="backend.eia.engine"),
    Asset("blueprint", "team_blueprints", "1.0.0", "Team Blueprints", payload_ref="backend.team_design"),
)
STANDARD_REFS = tuple(f"{a.kind}:{a.asset_id}@latest" for a in CORE_ASSETS)


def bootstrap(registry: AssetRegistry) -> int:
    """Publie les assets du Core (idempotent). Retourne le nombre d'assets publiés au total."""
    for a in CORE_ASSETS:
        registry.publish(a)
    return registry.count()


class AssetGenerator:
    def __init__(self, engine):
        self.engine = engine
        bootstrap(engine.assets)

    def generate(self, workspace_id: str, actor: str = "WF-AG04") -> tuple[object, list[str]]:
        """Associe les assets standard et initialise les registres. Retourne (manifeste, références ajoutées)."""
        m = self.engine.get(workspace_id)
        add = [r for r in STANDARD_REFS if r not in m.assets]
        cfg = {**DEFAULT_CONFIG, **m.cfg()}
        if not add and cfg == m.cfg():
            return m, []
        for r in add:
            self.engine.assets.resolve(r, workspace_id)
        new = m.evolve(assets=[*m.assets, *add], config=cfg)
        return self.engine.store.save(new, "assets", f"{len(add)} références par {actor}"), add
