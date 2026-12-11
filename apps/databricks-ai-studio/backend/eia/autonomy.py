"""MIG03 — Business Autonomy Profile et garde-fous d'exécution (appliqués par le code, jamais par le seul prompt).

* Niveaux N0-N4 par mission et type d'action ; N5 désactivé (refus systématique).
* N4 : uniquement des types d'action réversibles (tâche, notification interne) ET présents sur la liste fermée
  configurée (vide par défaut). Un job, un flux ou toute action irréversible reste N3 (validation humaine).
* Budget : appels modèle, coût, missions par déclenchement, profondeur de délégation ; dépassement = arrêt tracé.
* TickLedger : idempotence (une seule exécution par clé de créneau) et prévention des exécutions concurrentes,
  sur le journal eia_events existant (EiaRepository.log / events) ; aucune nouvelle table.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from typing import Any, Iterable

LEVELS = ("N0", "N1", "N2", "N3", "N4")
DISABLED = ("N5",)
REVERSIBLE_KINDS = ("tache", "notification")
DEFAULT_LIMITS = {"appels_modele_par_mission": 8, "missions_par_tick": 5, "cout_max_par_tick": 2.0,
                  "profondeur_delegation": 2, "actions_n4_par_tick": 3}


class AutonomyError(PermissionError):
    pass


@dataclass
class Policy:
    n4_allowlist: frozenset = frozenset()          # {(type, cle d'action)} ; cle "*" = tout ce type
    limits: dict = field(default_factory=lambda: dict(DEFAULT_LIMITS))

    @classmethod
    def from_config(cls, cfg: dict | None) -> "Policy":
        cfg = cfg or {}
        allow = set()
        for a in cfg.get("n4") or []:
            kind, key = (a.get("type"), a.get("action") or "*") if isinstance(a, dict) else (str(a).split(":") + ["*"])[:2]
            if kind not in REVERSIBLE_KINDS:
                raise AutonomyError(f"N4 refusé pour le type {kind!r} : seules les actions réversibles "
                                    f"({', '.join(REVERSIBLE_KINDS)}) sont préautorisables.")
            allow.add((kind, key))
        return cls(frozenset(allow), {**DEFAULT_LIMITS, **(cfg.get("limites") or {})})

    def authorize(self, level: str, kind: str, action: str = "") -> dict:
        if level in DISABLED:
            raise AutonomyError("N5 (adaptation autonome) est désactivé.")
        if level not in LEVELS:
            raise AutonomyError(f"Niveau d'autonomie inconnu : {level}")
        if level == "N4":
            if kind not in REVERSIBLE_KINDS:
                raise AutonomyError(f"Action {kind!r} interdite en N4 : non réversible, validation humaine (N3).")
            if (kind, action) not in self.n4_allowlist and (kind, "*") not in self.n4_allowlist:
                raise AutonomyError(f"Action {kind}:{action or '*'} hors de la liste N4 préautorisée.")
        return {"niveau": level, "validation_humaine": level == "N3", "execute": level in ("N3", "N4")}

    def level_for(self, mission_level: str, kind: str, action: str = "") -> str:
        """Niveau effectif d'une action : N4 seulement si la mission l'autorise ET la politique l'accepte."""
        if mission_level == "N4":
            try:
                self.authorize("N4", kind, action)
                return "N4"
            except AutonomyError:
                return "N3"
        return mission_level if mission_level in LEVELS else "N1"


class Budget:
    def __init__(self, limits: dict | None = None):
        self.limits = {**DEFAULT_LIMITS, **(limits or {})}
        self.used = {"appels_modele": 0, "cout": 0.0, "missions": 0, "actions_n4": 0}

    def consume(self, what: str, n: float = 1) -> None:
        cap = {"appels_modele": "appels_modele_par_mission", "cout": "cout_max_par_tick", "missions": "missions_par_tick",
               "actions_n4": "actions_n4_par_tick"}[what]
        if self.used[what] + n > self.limits[cap]:
            raise AutonomyError(f"Limite atteinte : {cap} = {self.limits[cap]}")
        self.used[what] += n

    def check_delegation(self, depth: int) -> None:
        if depth > self.limits["profondeur_delegation"]:
            raise AutonomyError(f"Délégation trop profonde ({depth}) : boucle ou délégation non contrôlée bloquée.")


def profile(employee: dict, spec: dict, policy: Policy) -> dict:
    """Business Autonomy Profile déduit des missions (aucun seuil inventé : seuls ceux des objectifs saisis)."""
    ms = [m for m in spec.get("missions") or [] if m["employe"] == employee["id"]]
    objs = [o for o in spec.get("objectifs") or [] if o["id"] in (employee.get("objectifs") or [])]
    return {"objectifs_permanents": [o["id"] for o in objs],
            "perimetre": {"domaines": (employee.get("contexte") or {}).get("domaines", []),
                          "tables": (employee.get("contexte") or {}).get("tables", [])},
            "kpi_surveilles": list(employee.get("kpi") or []),
            "declencheurs": sorted({m["declencheur"] for m in ms}),
            "missions_recurrentes": [m["id"] for m in ms if m["type"] == "recurrente"],
            "missions_evenementielles": [m["id"] for m in ms if m["type"] == "evenementielle"],
            "seuils": [{"objectif": o["id"], "kpi": o.get("kpi_ref"), "cible": o.get("valeur_cible"),
                        "variation_cible_pct": o.get("variation_cible_pct")} for o in objs if o.get("origine") == "saisi"],
            "niveaux": {m["id"]: m["autonomie"] for m in ms},
            "permissions": {"outils": list(employee.get("outils") or []), "donnees": "droits de l'utilisateur mandant",
                            "n4": sorted(f"{k}:{a}" for k, a in policy.n4_allowlist)},
            "limites": dict(policy.limits), "escalade": "AI Manager puis HAKIM puis responsable humain",
            "validation_humaine": "obligatoire pour N3, décisions irréversibles, engagements financiers",
            "n5": "désactivé"}


class TickLedger:
    """Idempotence et exclusion mutuelle des déclenchements, sur eia_events (EiaRepository)."""

    def __init__(self, repo: Any, stale_minutes: int = 60):
        self.repo, self.stale = repo, stale_minutes

    @staticmethod
    def slot(now: dt.datetime, every: str = "jour") -> str:
        return now.strftime("%Y-%m-%dT%H" if every == "heure" else "%Y-%m-%d")

    def state(self, key: str, now: dt.datetime | None = None) -> str:
        evs = self.repo.events(key)
        types = [e.get("event_type") for e in evs]
        if "tick_termine" in types:
            return "termine"
        starts = [str(e.get("created_at") or "") for e in evs if e.get("event_type") == "tick_demarre"]
        if starts:
            t = now or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
            limit = (t - dt.timedelta(minutes=self.stale)).strftime("%Y-%m-%d %H:%M:%S")
            # exécution interrompue (crash) : verrou périmé, reprise autorisée une fois le délai écoulé
            return "en_cours" if max(starts).replace("T", " ")[:19] > limit else "perime"
        return "libre"

    def claim(self, key: str, actor: str, now: dt.datetime | None = None) -> bool:
        st = self.state(key, now)
        if st not in ("libre", "perime"):
            return False
        if st == "perime":
            self.repo.log("autopilot", key, "tick_repris", actor, {"motif": "verrou périmé"})
        self.repo.log("autopilot", key, "tick_demarre", actor, {})
        return True

    def done(self, key: str, actor: str, payload: Any) -> None:
        self.repo.log("autopilot", key, "tick_termine", actor, json.loads(json.dumps(payload, default=str))
                      if not isinstance(payload, (str, bytes)) else {"resume": payload})

    def fail(self, key: str, actor: str, error: str) -> None:
        """Erreur technique : le créneau est clôturé en échec (pas de relance en boucle) ; relance = nouveau créneau."""
        self.repo.log("autopilot", key, "tick_termine", actor, {"statut": "erreur_technique", "erreur": error[:1000]})


def kinds_allowed_n4() -> Iterable[str]:
    return REVERSIBLE_KINDS
