"""V1 L7a : Knowledge Center — formats, extraction localisée, ingestion incrémentale, permissions par collection,
recherche citée (plein texte BM25 et Vector Search filtré), reranking, résumé / comparaison, outils HAKIM."""
import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend import hakim
from backend.knowledge import extraction as X
from backend.knowledge.center import KnowledgeCenter, bm25, snippet, terms
from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from backend.providers.memory_extra import MemoryStorage
from backend.tool_registry import ToolError

ROOT = Path(__file__).resolve().parents[1]
T = lambda n: f"dataops_dev.ai_studio.{n}"  # noqa: E731
VOL = "/Volumes/dataops_dev/ai_studio/documents/"
PARSED = {"document": {"elements": [
    {"bbox": [{"page_id": 0}], "content": "Projet DEMO-001 renouvellement de voie", "type": "title"},
    {"bbox": [{"page_id": 0}], "content": "Budget prévisionnel : 24 millions d'euros.", "type": "text"},
    {"bbox": [{"page_id": 1}], "content": "Risque principal : circulation maintenue pendant les travaux.", "type": "text"},
    {"bbox": [{"page_id": 1}], "content": "page 2", "type": "page_footer"}]}, "error_status": None}


def xlsx(rows):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   '<sheet name="Gares" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        body = "".join(f'<row r="{i}">' + "".join(f'<c r="{chr(65 + j)}{i}" t="inlineStr"><is><t>{v}</t></is></c>'
                                                 for j, v in enumerate(r)) + "</row>" for i, r in enumerate(rows, 1))
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/'
                   f'2006/main"><sheetData>{body}</sheetData></worksheet>')
    return b.getvalue()


class Parser:
    def __init__(self):
        self.calls = []

    def query(self, sql, params=None, row_limit=None):
        self.calls.append(sql)
        return {"rows": [{"parsed": json.dumps(PARSED)}]}


@pytest.fixture
def kc():
    db = MemoryDatabase()
    db.load_script((ROOT / "database/knowledge_schema.sql").read_text(encoding="utf-8"))
    db.grant("app", "dataops_dev.ai_studio.*")
    return KnowledgeCenter(InMemoryDataProvider(db, "app"), T, storage=MemoryStorage((VOL,)), parser_data=Parser(),
                           root=VOL)


def test_formats_and_extraction():
    assert X.file_format("a.PDF") == "pdf" and X.file_format("b.pptx") == "powerpoint" and X.file_format("c.exe") is None
    pages = X.from_parsed(PARSED, "pdf")
    assert [p for p, _ in pages] == ["page 1", "page 2"] and "page 2" not in pages[1][1]
    assert X.from_parsed(PARSED, "powerpoint")[0][0] == "diapositive 1"
    with pytest.raises(ValueError):
        X.from_parsed({"error_status": "corrompu"})
    blocks = X.from_xlsx(xlsx([["Gare", "Voyageurs"]] + [[f"G{i}", str(i * 100)] for i in range(1, 31)]))
    assert blocks[0][0] == "feuille Gares, lignes 2-26" and "Gare : G1; Voyageurs : 100" in blocks[0][1]
    assert blocks[1][0] == "feuille Gares, lignes 27-31"


def test_upload_index_search_cited(kc):
    c = kc.create_collection("Projets", "a@sncf.fr", "workspace", "domain:gares")
    d = kc.upload(c["collection_id"], "demo 001.pdf", b"%PDF", "a@sncf.fr", ["domain:gares"])
    r = kc.index_document(d["doc_id"])
    assert r["status"] == "indexe" and r["chunks"] == 2 and r["localisations"] == 2
    res = kc.search("Quel est le budget prévisionnel ?", "b@sncf.fr", ["domain:gares"])
    top = res["resultats"][0]
    assert res["moteur"] == "plein_texte" and top["citation"] == "[demo 001.pdf, page 1]" and "24 millions" in top["extrait"]
    assert kc.search("previsionnel", "b@sncf.fr", ["domain:gares"])["resultats"][0]["localisation"] == "page 1"
    assert top["lien"].endswith(f"{c['collection_id']}/demo 001.pdf") and top["ref"] == 1
    x = kc.upload(c["collection_id"], "Gares.xlsx", xlsx([["Gare", "Voyageurs"], ["Lyon", "1200"]]), "a@sncf.fr",
                  ["domain:gares"])
    kc.index_document(x["doc_id"])
    assert kc.search("voyageurs Lyon", "a@sncf.fr", [])["resultats"][0]["citation"] == "[Gares.xlsx, feuille Gares, lignes 2-2]"


def test_permissions_kc5(kc):
    priv = kc.create_collection("Privée", "a@sncf.fr", "prive")
    ws = kc.create_collection("PTE", "a@sncf.fr", "workspace", "domain:pte")
    ent = kc.create_collection("Référentiel", "a@sncf.fr", "entreprise")
    for c in (priv, ws, ent):
        kc.index_document(kc.upload(c["collection_id"], f"{c['name']}.txt", b"budget voie travaux", "a@sncf.fr",
                                    ["domain:pte"])["doc_id"])
    seen = {r["collection"] for r in kc.search("budget", "b@sncf.fr", ["domain:gares"])["resultats"]}
    assert seen == {"Référentiel"}
    assert {r["collection"] for r in kc.search("budget", "b@sncf.fr", ["domain:pte"])["resultats"]} == {"PTE", "Référentiel"}
    assert len(kc.search("budget", "a@sncf.fr", [])["resultats"]) == 3
    assert len(kc.search("budget", "z@sncf.fr", [], admin=True)["resultats"]) == 3
    with pytest.raises(DataPermissionError):
        kc.search("budget", "b@sncf.fr", [], collections=[priv["collection_id"]])
    with pytest.raises(DataPermissionError):
        kc.upload(ent["collection_id"], "x.txt", b"x", "b@sncf.fr", [])
    with pytest.raises(DataPermissionError):
        kc.analyse([kc.documents([priv["collection_id"]])[0]["doc_id"]], "b@sncf.fr", [])
    with pytest.raises(ProviderConfigError):
        kc.create_collection("W", "a@sncf.fr", "workspace", "")


def test_incremental_and_deletion_kc7(kc):
    c = kc.create_collection("C", "a@sncf.fr", "prive")
    d = kc.upload(c["collection_id"], "n.txt", b"voie ferree budget", "a@sncf.fr", [])
    kc.index_document(d["doc_id"])
    again = kc.upload(c["collection_id"], "n.txt", b"voie ferree budget", "a@sncf.fr", [])
    assert again["inchange"] and again["doc_id"] == d["doc_id"]
    changed = kc.upload(c["collection_id"], "n.txt", b"signalisation", "a@sncf.fr", [])
    assert not changed["inchange"] and changed["status"] == "depose"
    kc.index_document(d["doc_id"])
    assert kc.search("budget", "a@sncf.fr", [])["resultats"] == []
    kc.delete_document(d["doc_id"], "a@sncf.fr", [])
    assert kc.search("signalisation", "a@sncf.fr", [])["resultats"] == [] and kc.documents([c["collection_id"]]) == []
    with pytest.raises(ProviderConfigError):
        kc.upload(c["collection_id"], "virus.exe", b"x", "a@sncf.fr", [])


def test_extraction_error_is_traced(kc):
    c = kc.create_collection("C", "a@sncf.fr", "prive")
    d = kc.upload(c["collection_id"], "vide.txt", b"   ", "a@sncf.fr", [])
    r = kc.index_document(d["doc_id"])
    assert r["status"] == "erreur" and "aucun texte" in r["error"]
    assert kc.documents([c["collection_id"]])[0]["status"] == "erreur"


def test_vector_engine_filters_and_double_check(kc):
    c = kc.create_collection("C", "a@sncf.fr", "prive")
    calls = []

    class V:
        def query(self, index, vector=None, text=None, k=5, filters=None):
            calls.append(filters)
            return [{"id": "x#0", "text": "budget voie", "score": 0.9,
                     "metadata": {"doc_id": "x", "collection_id": c["collection_id"], "file_name": "a.pdf", "location": "page 3"}},
                    {"id": "y#0", "text": "budget secret", "score": 0.95,
                     "metadata": {"doc_id": "y", "collection_id": "C-AUTRE", "file_name": "s.pdf", "location": "page 1"}}]
    kc.vector, kc.index = V(), "dataops_dev.ai_studio.kc_chunks_index"
    res = kc.search("budget", "a@sncf.fr", [])
    assert res["moteur"] == "vector_search_hybride" and calls[0] == {"collection_id": [c["collection_id"]]}
    assert [r["citation"] for r in res["resultats"]] == ["[a.pdf, page 3]"]


def test_ranking_helpers():
    assert terms("Quel est le budget de la voie ?") == ["budget", "voie"]
    docs = [{"content": "budget budget voie"}, {"content": "rien"}, {"content": "voie"}]
    assert [d["content"] for _, d in bm25(docs, "budget voie")] == ["budget budget voie", "voie"]
    long = "x " * 400 + "budget important " + "y " * 400
    assert "budget" in snippet(long, "budget") and len(snippet(long, "budget")) < 700


def test_analyse_modes(kc):
    c = kc.create_collection("C", "a@sncf.fr", "prive")
    ids = [kc.upload(c["collection_id"], f"d{i}.pdf", b"%PDF", "a@sncf.fr", [])["doc_id"] for i in range(2)]
    for i in ids:
        kc.index_document(i)
    r = kc.analyse(ids[:1], "a@sncf.fr", [])
    assert r["mode"] == "resume" and r["documents"][0]["extraits"][0]["citation"] == "[d0.pdf, page 1]"
    assert "Compare" in kc.analyse(ids, "a@sncf.fr", [], mode="comparaison")["consigne"]
    with pytest.raises(ProviderConfigError):
        kc.analyse(ids[:1], "a@sncf.fr", [], mode="comparaison")


def test_hakim_tools(kc):
    from tools import knowledge_tools as KT
    from tools.hakim_tools import Platform
    c = kc.create_collection("C", "a@sncf.fr", "entreprise")
    kc.index_document(kc.upload(c["collection_id"], "n.txt", b"budget de la voie", "a@sncf.fr", [])["doc_id"])
    plat = Platform(repo=None, teams=None, user="b@sncf.fr", knowledge=(kc, [], False))
    ctx = SimpleNamespace(platform=plat)
    assert KT.lister_collections(ctx)["collections"][0]["indexes"] == 1
    assert KT.rechercher_documents(ctx, "budget")["resultats"][0]["citation"] == "[n.txt, document]"
    with pytest.raises(ToolError):
        KT.rechercher_documents(ctx, "budget", collections=["C-INCONNUE"])
    with pytest.raises(ToolError):
        KT.lister_collections(SimpleNamespace(platform=Platform(repo=None, teams=None, user="x")))
    by = {t.tool_id: t for t in hakim.TOOLS}
    assert all(by[t].read_only for t in ("lister_collections", "rechercher_documents", "analyser_documents"))
    assert "[document, page]" in hakim.config("m").instructions
    assert '"views/knowledge_center.py", "Knowledge Center"' in (ROOT / "ui/navigation.py").read_text(encoding="utf-8")
