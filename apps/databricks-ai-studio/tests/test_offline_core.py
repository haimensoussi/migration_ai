"""R10 — DISCOVERY hors ligne : processus isolé (SDK Databricks bloqué, réseau coupé, sans credentials, fournisseurs
choisis par configuration). Les statuts attendus reflètent l'état RÉEL mesuré : les échecs dus au SQL propre à
Databricks étaient attendus en V0.1 (dette V0.2) ; V0.3 : 18/18 étapes ok. Toute évolution (correction ou régression) fait
échouer test_scenarios_match_measured_status et impose de mettre à jour EXPECTED en connaissance de cause."""
import json
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]

# Statut constaté en R10 (ok = opérationnel ; partiel = ok avec instructions SQL en échec ; erreur = bloqué).
EXPECTED = {
    "current_user utilisateur vs service": "ok",
    "créer 3 agents (brouillon)": "ok",                      # V0.3 : current_timestamp() traduit (CURRENT_TIMESTAMP)
    "consulter agents + configuration": "ok",
    "créer une équipe": "ok",                                # V0.3 : chef d'équipe fourni par le harnais
    "consulter les équipes": "ok",
    "execute_sql top 5 régions": "ok",
    "render_map gares": "ok",
    "generate_report": "ok",
    "utilisateur -> table non accordée (provider)": "ok",
    "outil execute_sql -> table non accordée": "ok",
    "utilisateur -> table de configuration (agents)": "ok",
    "service -> données métier": "ok",
    "HAKIM mono-agent (SQL + carte)": "ok",
    "HAKIM multi-agents (délégation)": "ok",
    "exécution EIA + mission": "ok",
    "découverte + plan": "ok",                               # V0.3 : current_timestamp() traduit
    "décision deny/allow + journal": "ok",                   # V0.3 : journal policy_decisions écrit
    "création d'organisation": "ok",                         # V0.3 : MERGE mono-ligne traduit
}


@pytest.fixture(scope="module")
def offline():
    env = {"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1",       # aucun credential transmis
           "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}                  # JSON accentue : UTF-8 sous Windows aussi
    if os.name == "nt":   # Windows : Python ne demarre pas sans SYSTEMROOT (aucune donnee d'identification)
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ})
    r = subprocess.run([sys.executable, str(ROOT / "tests" / "offline_harness.py")], cwd=ROOT, env=env,
                       capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    return json.loads(r.stdout)


def test_isolation_no_sdk_no_network_no_credentials(offline):
    iso = offline["isolation"]
    assert iso["providers"] == ["memory", "mock"]
    assert iso["modules_interdits_charges"] == [] and iso["env_databricks"] == []
    assert iso["reseau_bloque"] == []          # aucune tentative de connexion
    assert iso["imports_bloques"] == []        # le Core n'a même pas tenté d'importer le SDK


def test_scenarios_match_measured_status(offline):
    assert {s["etape"]: s["statut"] for s in offline["etapes"]} == EXPECTED


def test_hakim_results(offline):
    by = {s["etape"]: json.loads(s["resultat"]) for s in offline["etapes"] if s["scenario"] == "hakim"}
    mono = by["HAKIM mono-agent (SQL + carte)"]
    assert mono["outils"] == ["execute_sql", "render_map"] and mono["statuts_outils"] == ["succes", "succes"]
    multi = by["HAKIM multi-agents (délégation)"]
    assert [o[1] for o in multi["sous_agent_outils"]] == ["render_map"]     # agent persisté (identifiant généré)
    assert multi["routes"] == ["Rôle de superviseur", "Carto Réseau", "Carto Réseau", "Rôle de superviseur"]


def test_top5_from_reproducible_dataset(offline):
    top = json.loads(next(s["resultat"] for s in offline["etapes"] if s["etape"] == "execute_sql top 5 régions"))
    assert [(r["region"], r["nb_gares"]) for r in top] == [("Île-de-France", 8), ("Grand Est", 6), ("Hauts-de-France", 5),
                                                           ("Auvergne-Rhône-Alpes", 4), ("Nouvelle-Aquitaine", 3)]


def test_identities_separated(offline):
    ids = {s["etape"]: s["identites"] for s in offline["etapes"]}
    assert ids["execute_sql top 5 régions"] == ["alice@sncf.fr"]
    assert ids["exécution EIA + mission"] == ["app"]
    assert {j["identite"] for j in offline["journal"]} <= {"admin", "app", "alice@sncf.fr"}


def test_every_failure_is_a_known_databricks_construct(offline):
    """Chaque échec SQL constaté relève d'une construction Databricks inventoriée (aucun échec inexpliqué)."""
    for j in offline["journal"]:
        if j["statut"] == "echec":
            assert any(k in j["instruction"].lower() for k in ("current_timestamp()", "merge into")), j["instruction"][:200]
