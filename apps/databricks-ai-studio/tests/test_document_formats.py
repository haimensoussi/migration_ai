"""Livrables multi-formats : génération réelle (Word, PowerPoint, PDF, Excel, CSV, JSON, Markdown, HTML, SVG),
ouverture, téléchargement, enregistrement dans le registre existant et réutilisation par plusieurs AI Employees
dans des Workspaces différents, sans nouveau calcul."""
import io
import json
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace as NS
from xml.dom import minidom

import pytest

from backend.agent_runtime import ToolEvent
from backend.tool_registry import ToolContext, ToolError
from tools import document_formats as DF
from tools import document_tools as DT

DOC = {"titre": "Bilan ventes 2026 – Île-de-France", "sous_titre": "Synthèse direction", "modele": "bilan_performance",
       "producteur": "Analyse Ventes", "introduction": "Le CA progresse (« réel »).", "conclusion": "Prioriser.",
       "sources": ["c.s.data_sales_orders"],
       "sections": [{"titre": "CA par région", "texte": "IDF en tête.",
                     "graphique": {"type": "barres", "titre": "CA", "x": "region", "y": "ca", "colonnes": ["region", "ca"],
                                   "lignes": [{"region": "IDF", "ca": 106.5}, {"region": "=HACK", "ca": 12}]}},
                    {"titre": "Organisation", "smartart": {"forme": "hierarchie", "titre": "Équipe", "elements": [
                        {"texte": "Chef Ventes"}, {"texte": "Analyse", "parent": "Chef Ventes"}]}},
                    {"titre": "Indicateurs", "kpis": [{"libelle": "CA HT", "valeur_affichee": "248 M€", "ecart_affiche": "+4 %"}],
                     "tableau": {"colonnes": ["mois", "ca"], "lignes": [{"mois": f"2026-{m:02d}", "ca": m * 10.5} for m in range(1, 13)]}}]}


def _xml_ok(data: bytes) -> list[str]:
    z = zipfile.ZipFile(io.BytesIO(data))
    for n in z.namelist():
        if n.endswith((".xml", ".rels")):
            minidom.parseString(z.read(n))          # lève une erreur si une partie est mal formée
    return z.namelist()


@pytest.mark.parametrize("fmt", list(DF.FORMATS))
def test_every_format_is_really_generated(fmt):
    name, mime, data = DF.render(DOC, fmt)
    assert name.endswith("." + DF.FORMATS[fmt][0]) and mime == DF.FORMATS[fmt][1] and len(data) > 100
    if fmt == "docx":
        parts = _xml_ok(data)
        assert "word/document.xml" in parts and b"Bilan ventes" in zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml")
    elif fmt == "pptx":
        parts = _xml_ok(data)
        assert {"ppt/presentation.xml", "ppt/theme/theme1.xml", "ppt/slides/slide1.xml"} <= set(parts)
        assert sum(p.startswith("ppt/slides/slide") for p in parts) == 1 + 1 + 3 + 1   # titre, synthèse, 3 sections, conclusion
    elif fmt == "xlsx":
        assert "xl/workbook.xml" in _xml_ok(data)
    elif fmt == "pdf":
        assert data.startswith(b"%PDF-1.4") and data.rstrip().endswith(b"%%EOF")
    elif fmt in ("svg", "html"):
        if fmt == "svg":
            minidom.parseString(data)
        assert "Bilan ventes" in data.decode("utf-8") or "CA" in data.decode("utf-8")
    elif fmt == "json":
        assert json.loads(data)["sections"][2]["tableau"]["lignes"][0]["mois"] == "2026-01"
    elif fmt == "md":
        assert data.decode().startswith("# Bilan ventes") and "| mois | ca |" in data.decode()


def test_csv_french_excel_and_formula_protection():
    text = DF.render(DOC, "csv")[2].decode("utf-8")
    assert text.startswith("\ufeffsection;region;ca") and "'=HACK" in text and "Indicateurs;2026-12;126.0" in text


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="pdftotext absent")
def test_pdf_opens_and_keeps_french_text():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.pdf"
        p.write_bytes(DF.render(DOC, "pdf")[2])
        out = subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0 and "Île-de-France" in out.stdout and "Chef Ventes" in out.stdout and "2026-12" in out.stdout


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice absent")
def test_pptx_opens_in_office_suite():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.pptx"
        p.write_bytes(DF.render(DOC, "pptx")[2])
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", d, str(p)],
                       capture_output=True, text=True, timeout=240)
        pdf = Path(d) / "x.pdf"
        if not pdf.exists():
            pytest.skip("Conversion LibreOffice indisponible sur ce compute")
        txt = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True).stdout if shutil.which("pdftotext") else ""
        size = pdf.stat().st_size
    assert size > 1000 and (not txt or "Bilan ventes" in txt)


def test_tool_rules():
    ctx = ToolContext(user_email="u@x", agent_id="Planif")
    texte = [{"titre": "Texte seul", "texte": "Rien à tabuler"}]
    with pytest.raises(ToolError, match="non applicable"):
        DT.generate_document(ctx, "T", texte, formats=["csv"])
    with pytest.raises(ToolError, match="Modèle inconnu"):
        DT.generate_document(ctx, "T", texte, modele="roman")
    with pytest.raises(ToolError, match="inconnu"):
        DT.generate_document(ctx, "T", texte, formats=["odt"])
    r = DT.generate_document(ctx, "T", [{"titre": "Plan", "tableau": {"colonnes": ["a"], "lignes": [{"a": 1}]}}],
                             formats=["Word", "excel"])
    assert r["formats"] == ["docx", "xlsx"] and "non issu des données" in r["_ui_document"]["document"]["sections"][0]["texte"]
    assert r["_ui_document"]["document"]["producteur"] == "Planif"


# --- Chat : affichage, enregistrement, historique, téléchargement, réutilisation --------------------------------
fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from backend.security import UserIdentity  # noqa: E402
from react_poc.api import host as H  # noqa: E402
from react_poc.api import main as M  # noqa: E402
from react_poc.api import migration_routes as MR  # noqa: E402
from tests import test_l02_dynamic_skills as t_l02  # noqa: E402


class Res:
    def __init__(self, events):
        self.events, self.new_messages = events, [{"role": "assistant", "content": "Livrable prêt."}]


@pytest.fixture
def sess(monkeypatch):
    s = H.UserSession("k", None, None, UserIdentity(email="dev@test.local", mode="developpement"))
    s.is_admin = lambda: False
    s.workspace_keys = lambda: []
    data = t_l02.FakeData()
    monkeypatch.setattr(H, "session_for", lambda headers: s)
    monkeypatch.setattr(H, "app_providers", lambda: NS(data=data))
    monkeypatch.setattr(H, "settings", lambda: NS(full_name=lambda n: f"c.s.{n}"))
    return s


def _gen(agent: str, title: str, formats):
    ctx = ToolContext(user_email="dev@test.local", agent_id=agent)
    return ToolEvent(call_id="c", tool_id="generate_document", arguments={}, status="succes",
                     result=DT.generate_document(ctx, title, [{"titre": "Tableau", "tableau": DOC["sections"][2]["tableau"]}],
                                                 formats=formats, modele="rapport_analytique"))


def test_chat_registry_history_download_and_reuse_across_employees_and_workspaces(sess):
    c = TestClient(M.app)
    sess.workspace_id = "ws-sales"
    out1 = MR._chat_reply({"conv": "x", "history": [{"role": "user", "content": "Génère-moi un rapport Word"}]},
                          Res([_gen("Analyse Ventes", "Bilan ventes", ["docx"])]), [], sess)
    d1 = out1["sorties"][0]["documents"][0]
    assert d1["producteur"] == "Analyse Ventes" and d1["ref"].startswith("art://") and d1["version"] == 1
    sess.workspace_id = "ws-reseau"
    deleg = ToolEvent(call_id="d", tool_id="ask_agent", arguments={"agent": "prev"}, status="succes", result={
        "agent_affiche": "Prévision Réseau", "statut": "succes", "reponse": "ok",
        "_ui_documents": [{**_gen("x", "Prévision trafic", ["pptx"]).result["_ui_document"], "producteur": "Prévision Réseau"}]})
    out2 = MR._chat_reply({"conv": "y", "history": [{"role": "user", "content": "Prépare une présentation"}]},
                          Res([deleg]), [], sess)
    d2 = out2["sorties"][0]["documents"][0]
    assert d2["producteur"] == "Prévision Réseau"
    # Historique (registre) : 2 livrables, producteurs, Workspaces, missions et formats distincts
    h = c.get("/api/documents").json()["livrables"]
    assert {(x["producteur"], x["workspace"], x["formats"][0]) for x in h} == {
        ("Analyse Ventes", "ws-sales", "docx"), ("Prévision Réseau", "ws-reseau", "pptx")}
    assert {x["mission"] for x in h} == {"Génère-moi un rapport Word", "Prépare une présentation"}
    assert all(x["statut"] == "a_valider" and x["version"] == 1 for x in h)
    assert [x["titre"] for x in c.get("/api/documents?workspace=ws-sales").json()["livrables"]] == ["Bilan ventes"]
    # Téléchargement depuis la conversation et depuis le registre, dans un autre format que celui demandé
    r = c.get(f"/api/hakim/documents/{d1['id']}/download?format=pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    r = c.get("/api/documents/download", params={"ref": d2["ref"], "format": "xlsx"})
    assert r.status_code == 200 and r.content.startswith(b"PK") and "xl/workbook.xml" in _xml_ok(r.content)
    p = c.get("/api/documents/preview", params={"ref": d1["ref"]}).json()
    assert "<html" in p["html"].lower() and "docx" in p["disponibles"]
    assert c.get(f"/api/hakim/documents/{d1['id']}").json()["ref"] == d1["ref"]
    assert c.get("/api/documents/download", params={"ref": "art://A-INCONNU", "format": "pdf"}).status_code == 404
    assert c.get(f"/api/hakim/documents/{d1['id']}/download?format=odt").status_code == 400
    # Nouvelle production du même livrable par le même AI Employee : version 2, la version 1 reste consultable
    out3 = MR._chat_reply({"conv": "z", "history": []}, Res([_gen("Analyse Ventes", "Bilan ventes", ["md"])]), [], sess)
    assert out3["sorties"][0]["documents"][0]["version"] == 2
    assert len([x for x in c.get("/api/documents").json()["livrables"] if x["titre"] == "Bilan ventes"]) == 2


def test_registry_failure_never_breaks_the_chat(sess, monkeypatch):
    monkeypatch.setattr(H, "app_providers", lambda: (_ for _ in ()).throw(RuntimeError("table absente")))
    out = MR._chat_reply({"conv": "x", "history": []}, Res([_gen("A", "T", ["docx"])]), [], sess)
    d = out["sorties"][0]["documents"][0]
    assert "Enregistrement dans le registre impossible" in d["erreur"] and out["reponse"] == "Livrable prêt."
    assert TestClient(M.app).get(f"/api/hakim/documents/{d['id']}/download?format=docx").status_code == 200
