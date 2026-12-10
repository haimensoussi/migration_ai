"""EIA Factory L02 — Pack de démonstration des Business Skills SK01-SK09 (contrat Sector Pack).

Les fiches SK01-SK09 (business_skills.SKILLS, domaine Gares, « à valider ») restent disponibles pour la page Business
Skills ; le moteur générique (skills_engine) ne les connaît que si ce pack est enregistré. Aucune copie : le pack
lit les fiches existantes. Non enregistré par défaut.
"""
from backend import business_skills as BS
from backend.sector_packs import PackManifest


class DemoSkillsPack:
    manifest = PackManifest(pack_id="demo_skills_gares", name="Business Skills de démonstration (SK01-SK09)",
                            version="1.0.0", sector="Démonstration", description="Fiches 06_Business_Skills, à valider.",
                            owner="", status="a_valider")

    def concepts(self):
        return []

    def kpis(self):
        return []

    def skills(self):
        return [{"id": s.skill_id.lower(), "nom": s.name, "objectif": f"{s.kind} : {s.outputs}", "domaine": s.domain,
                 "outils": list(s.tools), "statut_fiche": s.declared} for s in BS.SKILLS]

    def blueprints(self):
        return []

    def glossaire(self):
        return []


PACK = DemoSkillsPack()
