"""R10 — Garde-fous : SQLite et les fournisseurs de test ne sont jamais importés par le Core."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
CORE = [p for d in ("backend", "tools", "react_poc") for p in (ROOT / d).rglob("*.py")]   # Streamlit retire le 10/12/2026


def test_sqlite_only_in_memory_provider():
    users = sorted(str(p.relative_to(ROOT)) for p in CORE
                   if re.search(r"^\s*(import|from)\s+sqlite3", p.read_text(encoding="utf-8"), re.M))
    assert users == ["backend/providers/memory_data.py"]


def test_core_never_imports_test_providers():
    bad = [str(p.relative_to(ROOT)) for p in CORE
           if "/providers/" not in str(p) and re.search(r"memory_data|memory_llm", p.read_text(encoding="utf-8"))]
    assert bad == []
