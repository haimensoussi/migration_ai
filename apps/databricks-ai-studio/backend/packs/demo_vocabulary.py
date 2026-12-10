"""EIA Factory L01 — Pack de vocabulaire de démonstration (contrat Sector Pack, glossaire avec alias).

Le Data Mesh générique (mesh_architect.label) ne contient plus aucun vocabulaire métier : les libellés de domaines
et de sous-domaines viennent du glossaire des Sector Packs enregistrés (terme + alias). Ce pack reprend, à
l'identique, l'ancien dictionnaire mesh_architect.LABELS des données fictives de démonstration (Sales, Marketing,
Supply Chain, Gares). Sans pack, le libellé est le mot de la table mis en forme. Propositions « à valider ».
"""
from backend.sector_packs import PackManifest

# (terme, alias) dans l'ordre de l'ancien dictionnaire : la résolution par préfixe reste identique.
TERMS = (
    ("Ventes", ("sales", "sale", "vente", "ventes")),
    ("Commandes", ("order", "orders", "commandes")),
    ("Opportunités", ("opportunities", "opportunity")),
    ("Force de vente", ("representatives", "representative", "reps")),
    ("Objectifs", ("targets", "target")),
    ("Clients", ("customers", "customer", "clients")),
    ("Produits", ("products", "product")),
    ("Marketing", ("marketing",)),
    ("Campagnes", ("campaign", "campaigns")),
    ("Interactions clients", ("interactions",)),
    ("Fournisseurs", ("suppliers", "fournisseurs")),
    ("Supply Chain", ("sc",)),
    ("Gares", ("gares",)),
    ("Fréquentation", ("frequentation",)),
    ("Maintenance", ("maintenance",)),
    ("Matériel roulant", ("rames",)),
    ("Ponctualité", ("ponctualite",)),
    ("Régularité", ("regularite",)),
)


class DemoVocabularyPack:
    manifest = PackManifest(pack_id="demo_vocabulary", name="Vocabulaire de démonstration", version="1.0.0",
                            sector="Démonstration", description="Libellés des données fictives de démonstration.",
                            owner="", status="a_valider")

    def concepts(self):
        return []

    def kpis(self):
        return []

    def skills(self):
        return []

    def blueprints(self):
        return []

    def glossaire(self):
        return [{"terme": t, "definition": f"Libellé de démonstration ({', '.join(a)}).", "alias": list(a)}
                for t, a in TERMS]


PACK = DemoVocabularyPack()
