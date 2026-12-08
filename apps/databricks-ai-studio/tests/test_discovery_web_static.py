"""Controles statiques du frontend React DISCOVERY (le build Vite n'est pas executable sur le calcul de test).

- chaque route declaree par la navigation de l'API existe dans App.tsx ;
- charte : aucun rouge, aucun degrade ;
- aucune sequence \\uXXXX dans les .tsx (non interpretee dans le texte JSX : elle s'afficherait telle quelle) ;
- chaque import '@/...' pointe vers un fichier existant.
"""
import pathlib
import re

from react_poc.api import navigation as NAV

WEB = pathlib.Path(__file__).resolve().parents[1] / "react_poc" / "web" / "src"
TSX = sorted(WEB.rglob("*.tsx")) + sorted(WEB.rglob("*.ts"))


def _app_routes() -> set[str]:
    return set(re.findall(r'<Route path="([^"]+)"', (WEB / "App.tsx").read_text(encoding="utf-8")))


def _match(route: str, patterns: set[str]) -> bool:
    for p in patterns:
        if p == "*":
            continue                                   # page introuvable : ne compte pas comme une route couverte
        rx = "^" + re.sub(r":[a-zA-Z]+", "[^/]+", p) + "$"
        if re.match(rx, route):
            return True
    return False


def test_every_navigation_route_has_a_react_page():
    routes = _app_routes()
    declared = [e.route for g in NAV.MENU for e in g.entries if e.route] + ["/", "/hakim", "/workspaces/w1", "/etat/x"]
    missing = [r for r in declared if not _match(r.split("?")[0], routes)]
    assert missing == []


def test_charter_no_red_no_gradient():
    bad = re.compile(r"(#ff0000|#f00\b|#dc2626|#ef4444|\bred-\d{3}\b|text-red|bg-red|border-red|gradient)", re.I)
    hits = [f"{p.name}: {m.group(0)}" for p in TSX + [WEB / "index.css"] for m in bad.finditer(p.read_text(encoding="utf-8"))]
    assert hits == []


def test_no_unicode_escapes_in_tsx():
    hits = [p.name for p in WEB.rglob("*.tsx") if re.search(r"\\u[0-9a-fA-F]{4}", p.read_text(encoding="utf-8"))]
    assert hits == []


def test_local_imports_resolve():
    missing = []
    for p in TSX:
        for mod in re.findall(r'from "@/([^"]+)"', p.read_text(encoding="utf-8")):
            base = WEB / mod
            if not any((base.with_suffix(s)).is_file() for s in (".ts", ".tsx")) and not (base / "index.ts").is_file():
                missing.append(f"{p.name} -> @/{mod}")
    assert missing == []


def test_named_imports_are_exported():
    """Chaque nom importe depuis un module local est exporte par ce module (garde-fou en l'absence de tsc)."""
    errors = []
    for p in TSX:
        text = p.read_text(encoding="utf-8")
        for names, mod in re.findall(r'import\s*\{([^}]*)\}\s*from "@/([^"]+)"', text):
            target = next((WEB / mod).with_suffix(s) for s in (".ts", ".tsx") if (WEB / mod).with_suffix(s).is_file())
            src = target.read_text(encoding="utf-8")
            for n in [x.strip().replace("type ", "") for x in names.split(",") if x.strip()]:
                n = n.split(" as ")[0].strip()
                if not re.search(rf"export\s+(const|function|type|class|interface|async function)\s+{n}\b", src):
                    errors.append(f"{p.name}: {n} <- @/{mod}")
    assert errors == []
