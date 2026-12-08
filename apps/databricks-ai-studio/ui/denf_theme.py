"""DENF UX01 — Design System DISCOVERY : jetons de la charte (classeur, onglet 03 Charte) et CSS centralisé.

Regles de la charte appliquees : fond blanc, texte #20251C partout (aucun texte colore dans les cartes), accents
vert #76B900 / mauve #764BA2 / orange #E9A23B uniquement, jamais de rouge, une carte = un seul lisere (haut OU gauche)
de 3 px, rayon 12, padding 16, ombre legere, pas d'aplat ni de degrade, Inter. La gravite n'est jamais portee par la
couleur seule (icone + libelle).

Additif : `apply_denf_theme()` s'appelle apres `ui.theme.apply_theme()`. Aucun module existant n'est modifie.
Selecteurs prevus pour Streamlit 1.38 (data-testid) ; a valider dans le navigateur (recette D-T09).
"""
from __future__ import annotations

GREEN, PURPLE, ORANGE = "#76B900", "#764BA2", "#E9A23B"
WHITE, INK = "#FFFFFF", "#20251C"
HAIRLINE = "#E3E5DF"          # filet neutre de 1 px (jamais un contour colore)
PALETTE = {"green": GREEN, "purple": PURPLE, "orange": ORANGE}
ALLOWED_HEX = {GREEN, PURPLE, ORANGE, WHITE, INK, HAIRLINE}

_COL = ('[data-testid="column"]', '[data-testid="stColumn"]')   # nom du conteneur de colonne selon la version


def _cols(template: str) -> str:
    """Duplique une regle pour chaque nom de conteneur de colonne ({C} = colonne)."""
    return ",\n".join(template.replace("{C}", c) for c in _COL)


def _accents() -> str:
    out = []
    for name, hexv in PALETTE.items():
        out.append(f".dn-top-{name}{{border-top:3px solid {hexv}}}")
        out.append(f".dn-left-{name}{{border-left:3px solid {hexv}}}")
        out.append(f".dn-bg-{name}{{background:{hexv}}}")
        out.append(f".dn-dot-{name}{{background:{hexv}}}")
    return "\n".join(out)


_BASE = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
:root{--dn-ink:INK;--dn-hair:HAIR;--dn-hakim-w:26%}
html,body,.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"]{font-family:Inter,sans-serif;background:#FFFFFF;color:INK}
.block-container,[data-testid="stMainBlockContainer"]{padding-top:12px !important;max-width:none !important}
.dn-mi{font-family:'Material Symbols Rounded';font-weight:400;font-style:normal;line-height:1;letter-spacing:normal;text-transform:none;
  white-space:nowrap;font-feature-settings:'liga';font-variation-settings:'FILL' 0,'wght' 400;font-size:20px;color:INK;vertical-align:middle}

/* --- Typographie : page 28, section 18, carte 14-16, KPI 28-36, corps 14 --- */
.dn-page-title{font-size:28px;font-weight:700;line-height:1.2;color:INK;margin:4px 0 2px 0}
.dn-page-sub{font-size:14px;color:INK;opacity:.78;margin:0 0 12px 0}
.dn-section{font-size:18px;font-weight:600;color:INK;margin:22px 0 10px 0}
.dn-card-title{font-size:15px;font-weight:600;color:INK}
.dn-kpi-value{font-size:32px;font-weight:700;line-height:1.1;color:INK}
.dn-label{font-size:12px;color:INK;opacity:.78}
.dn-body{font-size:14px;color:INK}

/* --- Carte : un seul lisere 3 px (haut OU gauche), rayon 12, padding 16, ombre legere --- */
.dn-card{background:#FFFFFF;border:1px solid HAIR;border-radius:12px;padding:16px;box-shadow:0 1px 3px rgba(32,37,28,.08);
  box-sizing:border-box;height:100%;color:INK}
.dn-card,.dn-card *{color:INK}
ACCENTS
.dn-grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fill,minmax(180px,1fr))}
.dn-grid-2{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(320px,1fr))}
.dn-row{display:flex;align-items:center;gap:10px}.dn-sp{flex:1}
.dn-card p{margin:6px 0 0 0;font-size:13px}
.dn-ti{display:inline-flex;align-items:center;justify-content:center;width:32px;height:32px;border:1px solid HAIR;border-radius:50%;flex:none}
.dn-ti-lg{width:48px;height:48px}.dn-ti-lg .dn-mi{font-size:28px}
.dn-badge{display:inline-flex;align-items:center;gap:6px;border:1px solid HAIR;border-radius:999px;padding:2px 10px;font-size:12px;
  background:#FFFFFF;color:INK;white-space:nowrap}
.dn-badge .dn-mi{font-size:15px}
.dn-dot{display:inline-block;width:8px;height:8px;border-radius:50%}.dn-dot-none{border:1.5px solid INK;background:transparent}
.dn-life{display:flex;margin:10px 0 4px 0}.dn-step{padding:4px 14px;font-size:12px;border:1px solid HAIR;color:INK;background:#FFFFFF}
.dn-step.cur{border-bottom:3px solid GREEN;font-weight:700}.dn-step.done{font-weight:500}
.dn-crumb{font-size:12px;color:INK;opacity:.85;margin:0 0 6px 0}.dn-crumb b{font-weight:600}
.dn-top{display:flex;align-items:center;gap:14px;padding:6px 0 10px 0;border-bottom:1px solid HAIR;margin-bottom:10px}
.dn-logo{font-weight:700;font-size:18px;color:INK;border-left:3px solid GREEN;padding-left:8px;line-height:1.1}
.dn-logo small{display:block;font-weight:400;font-size:11px}
.dn-avatar{width:32px;height:32px;border-radius:50%;border:1.5px solid INK;display:flex;align-items:center;justify-content:center;
  font-size:12px;font-weight:600;color:INK;background:#FFFFFF}
.dn-absent{font-size:12px;color:INK;font-style:italic}
.dn-act{list-style:none;margin:0;padding:0}.dn-act li{display:flex;gap:10px;padding:8px 0;border-bottom:1px solid HAIR;font-size:13px}
.dn-prog-head{display:flex;justify-content:space-between;font-size:13px;margin-bottom:4px;color:INK}
.dn-prog-track{height:10px;border-radius:5px;background:HAIR;overflow:hidden}.dn-prog-fill{height:100%;border-radius:5px}
.dn-chat{padding:8px 10px;border:1px solid HAIR;border-radius:10px;margin:6px 0;font-size:13px;color:INK;background:#FFFFFF}
.dn-chat.u{border-left:3px solid GREEN}.dn-chat.a{border-left:3px solid PURPLE}
.dn-chart text{font-family:Inter,sans-serif}

/* --- Widgets Streamlit --- */
[data-baseweb="tab-list"]{gap:2px;border-bottom:1px solid HAIR}
button[data-baseweb="tab"]{padding:8px 14px;color:INK;background:transparent}
button[data-baseweb="tab"][aria-selected="true"]{font-weight:700;color:INK}
[data-baseweb="tab-highlight"]{background-color:GREEN !important;height:3px}
[data-testid="stBaseButton-primary"],button[kind="primary"]{background:GREEN;border:1px solid GREEN;color:INK;border-radius:8px;font-weight:600}
[data-testid="stBaseButton-secondary"],button[kind="secondary"]{border:1px solid HAIR;border-radius:8px;color:INK;background:#FFFFFF}
button:focus-visible,a:focus-visible,[tabindex]:focus-visible{outline:2px solid INK;outline-offset:2px}

/* --- Alertes natives (st.success/info/warning/error) : fond blanc, filet neutre, texte #20251C (icone + libelle portent le sens) --- */
[data-testid="stAlert"],[data-testid="stNotification"]{background:#FFFFFF !important;color:INK !important;border:1px solid HAIR;border-radius:12px}
[data-testid="stAlert"] *,[data-testid="stNotification"] *{color:INK !important}
[data-testid="stVerticalBlockBorderWrapper"]{border-radius:12px;border-color:HAIR}

/* --- Rail gauche style Fabric : 184 px, icone + libelle horizontaux --- */
[data-testid="stSidebarNav"]{display:none}
[data-testid="stSidebar"]{width:224px !important;min-width:224px !important;background:#FFFFFF;border-right:1px solid HAIR}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding:8px 0}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"],[data-testid="stSidebar"] [data-testid="stPageLink"] a{display:flex;
  flex-direction:row;align-items:center;gap:8px;padding:8px 12px;border-radius:0;font-size:13px;text-align:left;
  color:INK;border-left:3px solid transparent;text-decoration:none;font-weight:500}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p{font-size:13px;margin:0;color:INK;font-weight:inherit}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="page"]{border-left:3px solid GREEN;font-weight:700}
[data-testid="stSidebar"] [data-testid="stExpander"] details{border:none;background:#FFFFFF}
[data-testid="stSidebar"] [data-testid="stExpander"] summary p{font-size:13px;font-weight:500;color:INK}
[data-testid="stSidebar"] .stButton button{justify-content:flex-start;border:none;padding:4px 12px;font-size:13px;background:#FFFFFF;color:INK}
/* Champs et listes : fond blanc (le theme existant definit un fond secondaire teinte) */
[data-baseweb="input"],[data-baseweb="input"] input,[data-baseweb="select"]>div,[data-baseweb="textarea"],[data-baseweb="popover"] ul,
[data-testid="stExpander"] details,[data-testid="stExpander"] summary{background:#FFFFFF !important;color:INK}
[data-baseweb="input"],[data-baseweb="select"]>div{border:1px solid HAIR !important;border-radius:8px}
.dn-crumb{font-size:12px;color:INK;padding-top:9px}.dn-crumb.cur{font-weight:700}
.dn-nav-sec{font-size:10px;font-weight:700;color:INK;opacity:.5;padding:16px 12px 4px 12px;letter-spacing:.5px;text-transform:uppercase}

/* --- Tendances KPI --- */
/* Arbitrage 9 : chiffres et textes en noir, seule la fleche est verte ou orange */
.dn-trend{color:INK;font-size:12px;font-weight:600;margin-top:4px}
.dn-arr-up{color:#76B900;font-weight:700}.dn-arr-dn{color:#E9A23B;font-weight:700}
/* --- Lignes de ressources (Ressources Finance) --- */
.dn-res-row{display:flex;align-items:center;gap:10px;padding:9px 0;border-bottom:1px solid HAIR}
.dn-res-row:last-child{border-bottom:none}
.dn-res-ct{font-size:16px;font-weight:700;color:INK;margin-left:auto;padding-right:4px}
.dn-res-arr{font-size:14px;color:INK;opacity:.5}
/* --- Topbar workspace pill --- */
.dn-ws-pill-wrap{display:inline-flex;align-items:center;gap:5px;border:1.5px solid HAIR;border-radius:20px;padding:4px 12px;font-size:13px;font-weight:600;color:INK;background:#FFFFFF;white-space:nowrap}
/* --- HAKIM header ameliore --- */
.dn-hk-head{display:flex;align-items:center;gap:6px;padding-bottom:8px;margin-bottom:8px;border-bottom:1px solid HAIR}
.dn-hk-title{font-size:14px;font-weight:700;color:INK}.dn-hk-sub{font-size:11px;color:INK;opacity:.7;margin:0 0 8px}
.dn-hk-sug{display:flex;align-items:center;gap:8px;padding:7px 10px;border:1px solid HAIR;border-radius:8px;cursor:pointer;margin-bottom:5px;font-size:12px;color:INK;background:#FFFFFF}
.dn-hk-sug .dn-mi{font-size:16px}.dn-hk-sug-arr{margin-left:auto;opacity:.5}
/* --- Recette D-T09 du 08/12 : le theme existant (ui/theme.py) presente les liens de page en cartes centrees ;
   le shell DENF les remet en liste (menu), en texte (fil d'Ariane, HAKIM) ou en boutons a liseré (actions). --- */
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:2px}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]{border:none !important;border-left:3px solid transparent !important;
  border-radius:0 !important;box-shadow:none !important;background:#FFFFFF !important;justify-content:flex-start !important;
  padding:7px 12px !important;margin:0 !important}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="page"]{border-left:3px solid GREEN !important}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p{font-weight:500 !important}
[data-testid="stSidebar"] [data-testid="stExpander"] summary{padding:7px 12px}
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stExpanderDetails"]{padding:0 0 4px 12px}
[data-testid="stSidebar"] .stButton>button{min-height:30px !important;border:none !important;box-shadow:none !important;
  border-radius:0 !important;padding:4px 12px !important;justify-content:flex-start !important;text-align:left}
[data-testid="stSidebar"] .stButton>button>div{justify-content:flex-start}
[data-testid="stSidebar"] .stButton>button p{font-weight:500;text-align:left;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
[data-testid="stHorizontalBlock"]:has(.dn-crumb) [data-testid="stPageLink-NavLink"]{border:none !important;box-shadow:none !important;
  background:none !important;padding:9px 0 0 0 !important;min-height:0;justify-content:flex-start !important}
[data-testid="stHorizontalBlock"]:has(.dn-crumb) [data-testid="stPageLink-NavLink"] p{font-size:12px;font-weight:400 !important}
[data-testid="stHorizontalBlock"]:has(.dn-actions-anchor) [data-testid="stPageLink-NavLink"]{padding:4px 14px !important;
  border:1.5px solid GREEN !important;border-radius:8px !important;box-shadow:none !important;justify-content:flex-start !important}
[data-testid="stHorizontalBlock"]:has(.dn-actions-anchor)>div:nth-child(2) [data-testid="stPageLink-NavLink"]{border-color:PURPLE !important}
[data-testid="stHorizontalBlock"]:has(.dn-actions-anchor) [data-testid="stPageLink-NavLink"] p{font-size:13px}
[data-testid="column"]:has(.dn-hakim-anchor) [data-testid="stPageLink-NavLink"],
[data-testid="stColumn"]:has(.dn-hakim-anchor) [data-testid="stPageLink-NavLink"]{border:none !important;box-shadow:none !important;
  padding:4px 0 !important;justify-content:flex-start !important}
[data-testid="column"]:has(.dn-hakim-anchor) .stButton>button,[data-testid="stColumn"]:has(.dn-hakim-anchor) .stButton>button{
  min-height:34px;font-weight:500;justify-content:flex-start;text-align:left}
.dn-avatar{flex:0 0 32px;width:32px;height:32px;border-radius:50%;border:1.5px solid INK;display:inline-flex;align-items:center;
  justify-content:center;font-size:12px;font-weight:700;color:INK;background:#FFFFFF}
/* --- Boutons action (Maker Studio / Business Portal) --- */
.dn-action-row{display:flex;gap:8px;margin:10px 0 16px}
.dn-action-btn{display:inline-flex;align-items:center;gap:6px;padding:6px 14px;border:1.5px solid HAIR;border-radius:8px;font-size:13px;font-weight:600;color:INK;background:#FFFFFF}
.dn-action-btn.primary{border-color:GREEN}
.dn-action-btn.purple{border-color:#764BA2}
/* --- HAKIM permanent a droite : colonne ancree par .dn-hakim-anchor, largeur variable (--dn-hakim-w) --- */
HAKIMRULES
.dn-resizer{position:absolute;left:0;top:0;bottom:0;width:10px;cursor:col-resize;z-index:5}
.dn-resizer:hover,.dn-resizer.on{border-left:3px solid GREEN}
@media (max-width:900px){HAKIMNARROW}
"""


def _hakim_rules() -> tuple[str, str]:
    block = '[data-testid="stHorizontalBlock"]:has(> {C} .dn-hakim-anchor)'
    rules = []
    for c in _COL:
        rules.append(f'{c}:has(.dn-hakim-anchor){{position:sticky;top:0;align-self:flex-start;max-height:100vh;overflow:auto;'
                     f'flex:0 0 var(--dn-hakim-w) !important;width:var(--dn-hakim-w) !important;min-width:260px;'
                     f'border-left:1px solid {HAIRLINE};padding-left:14px}}')
        rules.append(f'[data-testid="stHorizontalBlock"]:has(> {c} .dn-hakim-anchor) > {c}:not(:has(.dn-hakim-anchor)){{'
                     f'flex:1 1 0 !important;width:auto !important;min-width:0}}')
    del block
    narrow = "".join(f'{c}:has(.dn-hakim-anchor){{position:static;flex:1 1 100% !important;width:100% !important;max-height:none}}'
                     for c in _COL)
    return "\n".join(rules), narrow


def css() -> str:
    hk, narrow = _hakim_rules()
    body = (_BASE.replace("ACCENTS", _accents()).replace("HAKIMRULES", hk).replace("HAKIMNARROW", narrow)
            .replace("INK", INK).replace("HAIR", HAIRLINE).replace("GREEN", GREEN).replace("PURPLE", PURPLE))
    return f"<style>{body}</style>"


def apply_denf_theme() -> None:
    import streamlit as st   # import tardif : le module reste testable sans Streamlit

    st.markdown(css(), unsafe_allow_html=True)
