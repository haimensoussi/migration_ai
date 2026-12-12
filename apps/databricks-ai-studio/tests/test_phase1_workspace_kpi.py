"""Phase 1 — C : KPI principal choisi et validé ; jamais de sélection automatique ; alternatives si historique court."""
import pytest

from backend.factory import workspace_kpi as WK

CANDS = [
    {"id": "total_sales_opportunities_amount_estimat", "label": "Montant estimé opportunités", "table": "c.s.opp",
     "historique_mois": 24, "previsible": True},
    {"id": "total_sales_orders_total_amount_ht", "label": "CA HT", "table": "c.s.orders", "historique_mois": 24,
     "previsible": True},
    {"id": "total_declivite_cpk", "label": "CPK", "table": "c.x_bronze.t", "historique_mois": 1},
    {"id": "nb_court", "label": "Nombre", "table": "c.s.t", "historique_mois": 6},
]


def test_choice_is_explicit_and_traced():
    rec = WK.choose(CANDS, "total_sales_orders_total_amount_ht", "owner@x")
    assert rec["id"] == "total_sales_orders_total_amount_ht" and rec["statut"] == "valide"
    assert rec["valide_par"] == "owner@x" and rec["valide_le"] and rec["avertissements"] == []
    assert WK.principal({"_kpi_principal": rec}) == rec
    assert WK.principal({}) is None and WK.principal({"_kpi_principal": {**rec, "statut": "a_valider"}}) is None


def test_insufficient_history_is_refused_with_reason():
    with pytest.raises(WK.KpiChoiceError, match="Historique insuffisant"):
        WK.choose(CANDS, "total_declivite_cpk", "u")
    with pytest.raises(WK.KpiChoiceError, match="KPI inconnu"):
        WK.choose(CANDS, "absent", "u")
    assert WK.choose(CANDS, "nb_court", "u")["avertissements"]          # < 13 mois : avertissement, pas refus


def test_candidates_view_flags_eligibility():
    v = {c["id"]: c for c in WK.candidates_view(CANDS)}
    assert v["total_declivite_cpk"]["eligible"] is False and "1 mois" in v["total_declivite_cpk"]["raison"]
    assert v["total_sales_orders_total_amount_ht"]["eligible"] is True


def test_alternatives_other_kpis_and_sibling_layers():
    alt = WK.alternatives(CANDS, "total_declivite_cpk", ["dataops_dev.description_du_reseau_bronze.t"],
                          lambda cat: ["description_du_reseau_bronze", "description_du_reseau_silver",
                                       "description_du_reseau_gold", "autre"])
    assert [a["id"] for a in alt["kpi"]][0] in {"total_sales_orders_total_amount_ht", "total_sales_opportunities_amount_estimat"}
    assert "total_declivite_cpk" not in [a["id"] for a in alt["kpi"]]
    assert alt["schemas"] == ["dataops_dev.description_du_reseau_silver", "dataops_dev.description_du_reseau_gold"]


def test_sibling_schemas_never_invented():
    assert WK.sibling_schemas(["c.s_bronze.t"], lambda cat: ["s_bronze"]) == []
    assert WK.sibling_schemas(["c.ventes.t"], lambda cat: ["ventes_silver"]) == []

    def boom(cat):
        raise PermissionError("no")
    assert WK.sibling_schemas(["c.s_bronze.t"], boom) == []
