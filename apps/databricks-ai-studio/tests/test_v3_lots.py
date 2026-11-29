"""V0.3 — lots V3-02 à V3-12 : Catalog/Identity, routage, Storage, Embedding, Vector Store, documents,
Power Automate, observabilité, Provider Management Center, voix (hors ligne, sans SDK ni réseau)."""
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.providers import factory as F
from backend.providers.errors import (CapabilityNotSupported, DataError, DataNotFound, DataPermissionError,
                                      LLMError, ProviderConfigError)
from backend.providers.embedding import EmbeddingProvider
from backend.providers.identity import IdentityProvider
from backend.providers.memory_extra import HashEmbeddingProvider, InMemoryVectorStore, MemoryStorage
from backend.providers.memory_llm import MockLLMProvider, say
from backend.providers.router import RoutingLLMProvider
from backend.providers.storage import StorageProvider, check_path
from backend.providers.vector_store import VectorStoreProvider
from backend.services.documents import DocumentService, chunk_text
from backend.services.observability import MetricsRecorder
from backend.services.power_automate_gateway import PowerAutomateGateway

ROOT = Path(__file__).resolve().parents[1]


# --- V3-02 ------------------------------------------------------------------------------------------------------
def test_sdk_modules_import_without_databricks_sdk():
    code = ("import builtins\nreal = builtins.__import__\n"
            "def guard(n, *a, **k):\n"
            "    if n.split('.')[0] == 'databricks': raise ImportError(n)\n"
            "    return real(n, *a, **k)\n"
            "builtins.__import__ = guard\n"
            "import backend.sql_client, backend.model_client, backend.security\nprint('ok')")
    r = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True,
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr


def test_catalog_and_identity_families_are_validated():
    assert F.status("catalog", "databricks") == "validé" and F.status("identity", "databricks") == "validé"
    ident = F.build_one("identity", "memory", None or SimpleNamespace(), SimpleNamespace(), "u@sncf.fr")
    assert isinstance(ident, IdentityProvider) and ident.whoami().email == "u@sncf.fr"
    assert F.build_one("identity", "memory", None, SimpleNamespace(), "app").whoami().kind == "service"


def test_databricks_identity_uses_warehouse_user():
    from backend.providers.databricks_identity import DatabricksIdentityProvider
    data = SimpleNamespace(current_user=lambda: "vrai@sncf.fr")
    ws = SimpleNamespace(current_user=SimpleNamespace(me=lambda: SimpleNamespace(display_name="Vrai Nom")))
    info = DatabricksIdentityProvider(data, ws, "en-tete@faux.fr").whoami()
    assert (info.email, info.display_name, info.kind) == ("vrai@sncf.fr", "Vrai Nom", "utilisateur")


# --- V3-06 ------------------------------------------------------------------------------------------------------
def test_no_routing_until_another_llm_is_validated():
    assert F.routing_targets("databricks") == [] and F.routing_targets("mock") == []


def test_router_keeps_default_and_refuses_unvalidated(monkeypatch):
    default = MockLLMProvider([say("défaut")], models=("databricks-claude-sonnet-4-6",))
    built = []
    r = RoutingLLMProvider("databricks", default, lambda n: built.append(n) or MockLLMProvider([say(n)], models=("gpt-4.1",)))
    assert r.chat("databricks-claude-sonnet-4-6", [{"role": "user", "content": "x"}])["message"]["content"] == "défaut"
    with pytest.raises(ProviderConfigError, match="non validé"):
        r.chat("openai:gpt-4.1", [{"role": "user", "content": "x"}])
    assert built == []
    monkeypatch.setattr(F, "_VALIDATED", set(F._VALIDATED) | {("llm", "openai")})
    out = r.chat("openai:gpt-4.1", [{"role": "user", "content": "x"}])
    assert out["message"]["content"] == "openai" and built == ["openai"]
    assert F.routing_targets("databricks") == ["openai"]


def test_router_records_metrics():
    rec = MetricsRecorder()
    r = RoutingLLMProvider("mock", MockLLMProvider([say("a")], models=("m",)), lambda n: None, rec)
    r.chat("m", [{"role": "user", "content": "x"}])
    assert rec.summary()[0]["provider"] == "mock" and rec.summary()[0]["calls"] == 1


def test_call_model_is_measured():
    from backend.llm_calls import call_model
    from backend.services.observability import RECORDER
    RECORDER.clear()
    call_model(MockLLMProvider([say("ok")]), "mock-chat", [{"role": "user", "content": "x"}])
    s = RECORDER.summary()
    assert s and s[0]["family"] == "llm" and s[0]["operation"] == "chat" and s[0]["errors"] == 0


# --- V3-04 ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", ["/Volumes/autre/x.txt", "/Volumes/test/../secret", "relatif.txt", "/Volumes/test/a';"])
def test_paths_outside_roots_are_refused(path):
    with pytest.raises((DataPermissionError, ProviderConfigError)):
        check_path(path, ("/Volumes/test/",))


def test_memory_storage_contract():
    st = MemoryStorage()
    assert isinstance(st, StorageProvider)
    st.write("/Volumes/test/docs/a.txt", b"bonjour")
    with pytest.raises(ProviderConfigError):
        st.write("/Volumes/test/docs/a.txt", b"x")
    assert st.read("/Volumes/test/docs/a.txt") == b"bonjour" and st.exists("/Volumes/test/docs/a.txt")
    assert [f["name"] for f in st.list("/Volumes/test/docs")] == ["a.txt"]
    st.delete("/Volumes/test/docs/a.txt")
    with pytest.raises(DataNotFound):
        st.read("/Volumes/test/docs/a.txt")


def test_databricks_storage_maps_files_api_and_errors():
    from backend.providers.databricks_storage import DatabricksVolumeStorage
    class NotFound(Exception):
        pass
    calls = []
    api = SimpleNamespace(
        upload=lambda p, f, overwrite=False: calls.append(("up", p, f.read(), overwrite)),
        download=lambda p: SimpleNamespace(contents=io.BytesIO(b"data")),
        list_directory_contents=lambda p: [SimpleNamespace(path=p + "/a", name="a", is_directory=False, file_size=4)],
        delete=lambda p: calls.append(("del", p)),
        get_metadata=lambda p: (_ for _ in ()).throw(NotFound("404")))
    st = DatabricksVolumeStorage(api, ["/Volumes/c/s/v/"])
    st.write("/Volumes/c/s/v/a", b"xy", overwrite=True)
    assert calls[0] == ("up", "/Volumes/c/s/v/a", b"xy", True) and st.read("/Volumes/c/s/v/a") == b"data"
    assert st.list("/Volumes/c/s/v")[0]["size"] == 4 and st.exists("/Volumes/c/s/v/a") is False
    with pytest.raises(DataPermissionError):
        st.read("/Volumes/autre/x")


# --- V3-07 ------------------------------------------------------------------------------------------------------
def test_hash_embedding_and_vector_store_contracts():
    emb, vs = HashEmbeddingProvider(), InMemoryVectorStore()
    assert isinstance(emb, EmbeddingProvider) and isinstance(vs, VectorStoreProvider)
    texts = ["régularité des TER en Grand Est", "fréquentation des gares franciliennes", "maintenance des voies"]
    vecs = emb.embed(texts, "x")
    assert len(vecs) == 3 and len(vecs[0]) == 64
    vs.upsert("ix", [{"id": str(i), "text": t, "vector": v, "metadata": {"n": i % 2}} for i, (t, v) in enumerate(zip(texts, vecs))])
    q = emb.embed(["gares franciliennes"], "x")[0]
    assert vs.query("ix", vector=q, text="gares franciliennes", k=1)[0]["id"] == "1"
    assert vs.query("ix", text="gares", k=5, filters={"n": 0}) == []
    assert vs.delete("ix", ["1", "zz"]) == 1
    with pytest.raises(ProviderConfigError):
        vs.query("ix")


def test_databricks_embedding_and_vector_adapters():
    from backend.providers.databricks_embedding import DatabricksEmbeddingProvider
    from backend.providers.databricks_vector import DatabricksVectorStore
    serving = SimpleNamespace(query=lambda name, input: SimpleNamespace(
        data=[SimpleNamespace(embedding=[0.1, 0.2]) for _ in input]))
    assert DatabricksEmbeddingProvider(serving).embed(["a", "b"], "databricks-qwen3-embedding-0-6b") == [[0.1, 0.2]] * 2
    bad = SimpleNamespace(query=lambda name, input: SimpleNamespace(data=[]))
    with pytest.raises(LLMError):
        DatabricksEmbeddingProvider(bad).embed(["a"], "m")
    seen = {}
    idx = SimpleNamespace(query_index=lambda **kw: seen.update(kw) or SimpleNamespace(
        result=SimpleNamespace(data_array=[["d1", "texte", "{\"doc\": 1}", 0.9]])),
        upsert_data_vector_index=lambda **kw: seen.update(up=json.loads(kw["inputs_json"])),
        delete_data_vector_index=lambda **kw: seen.update(dl=kw["primary_keys"]))
    vs = DatabricksVectorStore(idx)
    hits = vs.query("cat.sch.ix", vector=[0.1], text="q", k=3, filters={"doc": 1})
    assert hits == [{"id": "d1", "text": "texte", "metadata": {"doc": 1}, "score": 0.9}]
    assert seen["query_type"] == "HYBRID" and seen["num_results"] == 3 and json.loads(seen["filters_json"]) == {"doc": 1}
    assert vs.upsert("ix", [{"id": "a", "text": "t", "vector": [1.0]}]) == 1 and seen["up"][0]["metadata"] == "{}"
    assert vs.delete("ix", ["a"]) == 1 and seen["dl"] == ["a"]


def test_openai_embedding_uses_same_client(monkeypatch):
    from backend.providers.openai_embedding import OpenAIEmbeddingProvider
    from backend.providers.openai_llm import OpenAILLMProvider
    from backend.providers.secrets import SecretRef
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-xyz123")
    sent = []
    def transport(req, timeout):
        sent.append(json.loads(req.data))
        return io.BytesIO(json.dumps({"data": [{"index": 1, "embedding": [0.0, 1.0]},
                                               {"index": 0, "embedding": [1.0, 0.0]}]}).encode())
    p = OpenAIEmbeddingProvider(OpenAILLMProvider(SecretRef.parse("env:OPENAI_API_KEY"), enabled=True,
                                                  transport=transport))
    assert p.embed(["a", "b"], "text-embedding-3-small") == [[1.0, 0.0], [0.0, 1.0]]
    assert sent[0] == {"model": "text-embedding-3-small", "input": ["a", "b"]}
    assert F.status("embedding", "openai") == "disponible"


# --- V3-08 ------------------------------------------------------------------------------------------------------
def test_chunking_respects_size_and_overlap():
    text = "\n\n".join(f"Paragraphe {i}. " + "mot " * 60 for i in range(10))
    chunks = chunk_text(text, size=300, overlap=50)
    assert len(chunks) > 3 and all(len(c) <= 300 for c in chunks)
    assert chunk_text("") == [] and chunk_text("court") == ["court"]
    with pytest.raises(ProviderConfigError):
        chunk_text("x", size=10, overlap=10)


def test_document_service_ingest_and_search():
    st = MemoryStorage()
    st.write("/Volumes/test/kb/gares.md", "Argenteuil (ARW) est une gare de segment B.\n\nLa DRG AURA BFC compte 539 gares.".encode())
    svc = DocumentService(storage=st, embedding=HashEmbeddingProvider(), vector_store=InMemoryVectorStore())
    assert svc.ingest_file("/Volumes/test/kb/gares.md", "kb", doc_id="gares") == 1
    hits = svc.search("kb", "Argenteuil segment", k=1)
    assert hits[0]["metadata"]["doc_id"] == "gares" and hits[0]["metadata"]["source"] == "/Volumes/test/kb/gares.md"
    with pytest.raises(CapabilityNotSupported):
        DocumentService().search("kb", "x")


def test_parse_document_uses_ai_parse_document_and_validates_path():
    seen = []
    data = SimpleNamespace(query=lambda sql, row_limit=None: seen.append(sql) or {"rows": [{"parsed": json.dumps(
        {"document": {"elements": [{"content": "Titre"}, {"content": "Corps"}]}})}]})
    svc = DocumentService(data=data)
    assert svc.parse_document("/Volumes/c/s/v/doc.pdf") == "Titre\n\nCorps"
    assert "ai_parse_document" in seen[0] and "read_files('/Volumes/c/s/v/doc.pdf'" in seen[0]
    for bad in ("/Volumes/c/s/v/x'); DROP TABLE t; --.pdf", "/tmp/x.pdf", "/Volumes/c/../x.pdf"):
        with pytest.raises(ProviderConfigError):
            svc.parse_document(bad)


# --- V3-10 ------------------------------------------------------------------------------------------------------
def test_gateway_journal_metrics_and_recipients():
    rec, posted, checked = MetricsRecorder(), [], []
    gw = PowerAutomateGateway(post=lambda p: posted.append(p) or {"status": 200}, check=checked.append, recorder=rec)
    assert gw.post({"sessionId": "s1", "operation": "send_mail", "parameters": {"body": "SECRET"}},
                   kind="notification", recipients="a@sncf.fr") == {"status": 200}
    assert checked == ["a@sncf.fr"] and posted[0]["sessionId"] == "s1"
    j = gw.journal()[0]
    assert j["ok"] and j["kind"] == "notification" and "SECRET" not in json.dumps(j)
    assert rec.summary()[0]["family"] == "automation"
    with pytest.raises(ValueError):
        gw.post({}, kind="inconnu")


def test_gateway_records_failures():
    def boom(p):
        raise RuntimeError("flux KO")
    gw = PowerAutomateGateway(post=boom, check=lambda to: None, recorder=MetricsRecorder())
    with pytest.raises(RuntimeError):
        gw.post({"sessionId": "s"}, kind="flux")
    assert gw.journal()[0] == {**gw.journal()[0], "ok": False, "error": "RuntimeError"}


def test_notifier_and_office_tools_go_through_gateway(monkeypatch):
    from backend.eia.adapters import PowerAutomateNotifier
    from backend.services.power_automate_gateway import GATEWAY
    from tools import power_automate as pa
    sent = []
    monkeypatch.setattr(pa, "post_flow", lambda p: sent.append(p) or {"ok": True})
    monkeypatch.setattr(pa, "_check_recipients", lambda to: None)
    before = len(GATEWAY.journal())
    n = PowerAutomateNotifier({"status": "valide", "recipients": ["a@sncf.fr"], "technology": "outlook",
                               "operation": "send_mail"})
    n.send("Alerte", "Corps", [], "run-1")
    assert sent and GATEWAY.journal()[-1]["kind"] == "notification" and len(GATEWAY.journal()) == before + 1


# --- V3-11 ------------------------------------------------------------------------------------------------------
def test_metrics_summary_percentiles_and_bounds():
    rec = MetricsRecorder(capacity=3)
    for _ in range(5):
        with rec.track("llm", "p", "chat") as info:
            info["tokens"] = 2
    s = rec.summary()[0]
    assert s["calls"] == 3 and s["tokens"] == 6 and s["p95_ms"] >= s["p50_ms"] >= 0


# --- V3-12 ------------------------------------------------------------------------------------------------------
def test_provider_center_rows():
    from backend.services import provider_center as pc
    rows = pc.catalogue_rows()
    assert {"Famille", "Provider", "Statut", "Détail"} == set(rows[0])
    assert {r["Famille"] for r in rows} >= {"Données", "Modèles (LLM)", "Vector Store"}
    assert pc.activable("llm") == ["databricks"] and "openai" not in pc.activable("embedding")
    bundle = SimpleNamespace(data=SimpleNamespace(health=lambda: True, capabilities={"native_upsert": True}),
                             llm=None, jobs=None, data_kind="memory", llm_kind=None)
    h = pc.health_rows(bundle)
    assert h[0]["État"] == "ok" and h[0]["Capacités"] == "native_upsert"


def test_provider_page_is_registered_and_uses_state_only():
    src = (ROOT / "views/providers.py").read_text(encoding="utf-8")
    assert "views/providers.py" in (ROOT / "ui/navigation.py").read_text(encoding="utf-8")   # V1 L1 : 6 espaces
    assert "databricks" not in "".join(l for l in src.splitlines() if l.startswith(("import", "from")))
    assert "is_admin" in src and "disabled=not is_admin" in src


# --- V3-09 ------------------------------------------------------------------------------------------------------
def test_voice_key_reference(monkeypatch):
    from backend import voice
    monkeypatch.setenv("AI_STUDIO_VOICE_KEY_REF", "env:VOICE_KEY_TEST")
    monkeypatch.delenv("VOICE_KEY_TEST", raising=False)
    assert voice.settings()["has_key"] is False
    with pytest.raises(voice.VoiceError):
        voice.api_key()
    monkeypatch.setenv("VOICE_KEY_TEST", "sk-voice-123")
    assert voice.settings()["has_key"] is True and voice.api_key() == "sk-voice-123"
    monkeypatch.setenv("AI_STUDIO_VOICE_KEY_REF", "sk-pasted-value-0123456789")
    assert voice.settings()["has_key"] is False
