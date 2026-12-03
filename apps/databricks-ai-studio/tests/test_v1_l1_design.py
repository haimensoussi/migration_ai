"""V1 L1 : Design System blanc et vert, navigation en 6 espaces (sans changement fonctionnel)."""
import ast
import re
from pathlib import Path

from backend import design_tokens as DT
from ui.navigation import DEFAULT_PAGE, SPACES, build_pages, nav_position

ROOT = Path(__file__).resolve().parents[1]
SCAN = (".py", ".toml", ".css", ".html", ".js", ".svg")


def _files():
    for p in ROOT.rglob("*"):
        rel = p.relative_to(ROOT).as_posix()
        if p.is_file() and p.suffix in SCAN and not rel.startswith(("tests/", ".venv/", "docs/")) \
                and rel != "backend/design_tokens.py":
            yield rel, p.read_text(encoding="utf-8", errors="ignore")


def test_no_legacy_palette_left():
    pat = re.compile("|".join(re.escape(k) for k in DT.LEGACY), re.I)
    hits = {rel: pat.findall(t) for rel, t in _files() if pat.search(t)}
    assert hits == {}


def test_streamlit_theme_is_white_and_green():
    cfg = (ROOT / ".streamlit/config.toml").read_text(encoding="utf-8")
    assert f'primaryColor = "{DT.GREEN_TEXT}"' in cfg and f'backgroundColor = "{DT.WHITE}"' in cfg


def _lum(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _ratio(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_token_contrasts_meet_wcag_aa():
    assert _ratio(DT.GREEN_TEXT, DT.WHITE) >= 4.5         # texte vert et bouton principal
    assert _ratio(DT.INK, DT.GREEN) >= 4.5                # texte foncé sur vert vif
    assert _ratio(DT.INK, DT.GREEN_SOFT) >= 4.5
    assert _ratio(DT.MUTED, DT.WHITE) >= 4.5
    assert _ratio(DT.WHITE, DT.GREEN) < 3                 # interdit : blanc sur vert vif (documenté)


def test_six_spaces_each_page_once_and_files_exist():
    # V1.1 I5a (décision utilisateur) : + espace « Factory » (Accueil Factory, Accueil Workspace) ; 6 espaces V1 inchangés
    assert [s for s, _ in SPACES] == ["Accueil", "Factory", "Transformer", "Construire", "Piloter", "Jumeaux",
                                      "Gouverner"]
    files = [f for _, items in SPACES for f, _, _ in items]
    assert len(files) == len(set(files)) == 32  # V1 L4 : + Centre de décisions ; V1 L9 : + Cockpit, Action Center ; V1 L10 : + Apprentissage ; V1.1 I5a : + 2 ; I5b : + 2 ; I5c : + 1
    assert all((ROOT / f).exists() for f in files)
    views = {p.relative_to(ROOT).as_posix() for p in (ROOT / "views").glob("*.py") if p.name != "__init__.py"}
    assert set(files) <= views


def test_app_uses_navigation_module_and_same_pages_as_before():
    src = (ROOT / "app.py").read_text(encoding="utf-8")
    ast.parse(src)
    assert "build_pages" in src and "st.Page(" in src and "views/" not in src
    made = build_pages(lambda f, t, i, d: (f, d))
    assert sum(d for items in made.values() for _, d in items) == 1
    assert ("views/accueil.py", True) in made["Accueil"] and DEFAULT_PAGE == "views/accueil.py"


def test_nav_position():
    assert nav_position("1.38.0") == "sidebar" and nav_position("1.46.1") == "top"
    assert nav_position("2.0") == "top" and nav_position("dev") == "sidebar"


def test_core_does_not_import_ui_for_tokens():
    for rel in ("backend/mesh_org.py", "backend/transformation.py", "backend/eia/mesh_architect.py"):
        assert "from ui" not in (ROOT / rel).read_text(encoding="utf-8")
