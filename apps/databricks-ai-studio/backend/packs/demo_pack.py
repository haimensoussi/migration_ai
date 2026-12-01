"""Pack factice (FB46) : démontre et teste le contrat Sector Pack. Contenu générique et fictif ; il ne décrit aucun
objet, règle ni seuil SNCF Réseau."""
from backend.sector_packs import PackManifest


class DemoPack:
    manifest = PackManifest(pack_id="demo_pack", name="Pack factice — démonstration", version="0.1.0",
                            sector="Démonstration", description="Contenus fictifs pour tester le contrat.",
                            owner="", status="a_valider")

    def concepts(self):
        return [{"id": "site", "nom": "Site", "attributs": ["identifiant", "nom", "localisation"]},
                {"id": "equipement", "nom": "Équipement", "parent": "site", "attributs": ["identifiant", "type"]}]

    def kpis(self):
        return [{"id": "disponibilite_equipement", "nom": "Disponibilité d'un équipement",
                 "definition": "Part du temps où l'équipement est utilisable (définition à valider).",
                 "statut": "à valider"}]

    def skills(self):
        return [{"id": "demo_suivi_equipements", "nom": "Suivre l'état des équipements",
                 "objectif": "Lister les équipements et leurs anomalies", "outils": ["execute_sql", "render_kpi"]}]

    def blueprints(self):
        return [{"id": "demo_equipe_suivi", "nom": "Équipe factice de suivi d'équipements",
                 "description": "Modèle de démonstration du contrat Sector Pack.",
                 "roles": [{"role": "Analyste des équipements", "fonctions": "exploration données KPI anomalies"},
                           {"role": "Rapporteur", "fonctions": "synthèse rapport"}]}]

    def glossaire(self):
        return [{"terme": "Équipement (démo)", "definition": "Objet physique suivi par le pack factice."}]


PACK = DemoPack()
