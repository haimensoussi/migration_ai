"""Compatibilité Python de l'App : le runtime Databricks Apps peut être antérieur à Python 3.12.

Depuis Python 3.12 (PEP 701), une expression d'f-string peut contenir un antislash ou réutiliser le guillemet
de l'f-string ; en 3.11 c'est une SyntaxError qui empêche l'import du module (ex. génération Word/PowerPoint
bloquée par tools/document_formats.py). Ce test refuse ces constructions dans tout le code Python de l'App.
"""
import io
import sys
import tokenize
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKIP = ("node_modules", ".venv", "dist", "__pycache__")


def _sources():
    return [p for p in ROOT.rglob("*.py") if not any(s in p.parts for s in SKIP)]


def _py312_only_fstrings(src: str) -> list[tuple[int, str]]:
    """Expressions d'f-string avec antislash ou guillemet de l'f-string (tokens FSTRING_* de Python >= 3.12)."""
    hits, stack = [], []          # stack : [guillemet, profondeur d'accolades]
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        name = tokenize.tok_name[t.type]
        if name == "FSTRING_START":
            if stack and stack[-1][1] > 0 and t.string.lstrip("fFrRbB").startswith(stack[-1][0]):
                hits.append((t.start[0], t.string))
            stack.append([t.string.lstrip("fFrRbB"), 0])
        elif name == "FSTRING_END":
            stack.pop()
        elif stack:
            cur = stack[-1]
            if name == "OP" and t.string == "{":
                cur[1] += 1
            elif name == "OP" and t.string == "}":
                cur[1] -= 1
            elif cur[1] > 0 and name != "FSTRING_MIDDLE":
                same_quote = name == "STRING" and t.string.lstrip("rRbBuU").startswith(cur[0])
                if "\\" in t.string or same_quote:
                    hits.append((t.start[0], t.string[:60]))
    return hits


def test_tous_les_modules_compilent():
    errors = []
    for p in _sources():
        try:
            compile(p.read_text(encoding="utf-8"), str(p), "exec")
        except SyntaxError as e:
            errors.append(f"{p.relative_to(ROOT)}:{e.lineno} {e.msg}")
    assert not errors, errors


@pytest.mark.skipif(sys.version_info < (3, 12), reason="tokens FSTRING_* disponibles à partir de Python 3.12")
def test_aucune_fstring_reservee_a_python_312():
    found = [f"{p.relative_to(ROOT)}:{line} {txt}" for p in _sources()
             for line, txt in _py312_only_fstrings(p.read_text(encoding="utf-8"))]
    assert not found, "f-strings incompatibles Python < 3.12 : " + "; ".join(found)


@pytest.mark.skipif(sys.version_info < (3, 12), reason="tokens FSTRING_* disponibles à partir de Python 3.12")
def test_le_detecteur_repere_un_antislash():
    assert _py312_only_fstrings('x = f"a{\' b=\\"1\\"\' if c else \'\'}"\n')
    assert not _py312_only_fstrings('b = \' b="1"\'\nx = f"a{b}"\n')


def test_documents_word_et_powerpoint_generes():
    import zipfile
    from tools import document_formats as DF
    doc = {"titre": "Test", "sous_titre": "", "modele": "rapport_analytique", "modele_libelle": "Rapport",
           "producteur": "DISCOVERY", "utilisateur": "u", "workspace": "", "date": "01/01/2026",
           "introduction": "Intro", "conclusion": "Fin", "sources": [],
           "sections": [{"titre": "S1", "texte": "T", "tableau": {"colonnes": ["a", "b"], "lignes": [{"a": "x", "b": 1}]},
                         "graphique": None, "smartart": None, "kpis": []}]}
    for fn in (DF.to_docx, DF.to_pptx):
        z = zipfile.ZipFile(io.BytesIO(fn(doc)))
        assert z.testzip() is None
