"""MIG08 — Job L3 de recette, SANS impact métier.

Déclenché par l'Action Center (type job, liste blanche AI_STUDIO_JOB_ALLOWLIST) après validation humaine d'une
action N3 proposée par l'autopilote. Il ne modifie aucune donnée : il relit le KPI mesuré (CA HT des commandes,
hors annulées et retournées, même requête que config/teams/sales.json) et affiche un compte rendu JSON.
Son état final (SUCCESS) est la preuve L3 vérifiée par l'autopilote (API Jobs runs/get).

Paramètres de job (facultatifs, transmis par l'Action Center) : n'importe quelle clé ; ils sont seulement journalisés.
"""
import json
import sys

from pyspark.sql import SparkSession

TABLE = "`dataops_dev`.`ai_studio`.`data_sales_orders`"


def main(argv: list[str]) -> dict:
    spark = SparkSession.builder.getOrCreate()
    rows = spark.sql(f"SELECT order_month AS period, SUM(total_amount_ht) AS value FROM {TABLE} "
                     "WHERE status NOT IN ('annulee','retournee') GROUP BY order_month ORDER BY period").collect()
    if not rows:
        raise RuntimeError("Aucune donnée Sales lue : échec volontaire (pas de preuve L3).")
    out = {"job": "discovery-autopilot-l3-test", "impact_metier": "aucun (lecture seule)", "parametres": argv,
           "mois_lus": len(rows), "dernier_mois": str(rows[-1]["period"]), "ca_dernier_mois": float(rows[-1]["value"])}
    print(json.dumps(out, ensure_ascii=False))
    return out


if __name__ == "__main__":
    main(sys.argv[1:])
