"""V1 L1 — Jetons de design DISCOVERY (blanc et vert). Constantes pures : utilisables par le Core, les outils et l'UI.

Contrastes WCAG calculés : #4D7A00 sur blanc 5.12 (texte, liens, boutons à texte blanc) ; #1F2A10 sur #76B900
6.24 (texte sur vert vif) ; #1F2A10 sur #F3F8EB 13.91. Ne jamais écrire en blanc sur #76B900 (2.41).
"""
WHITE = "#FFFFFF"
GREEN = "#76B900"        # vert DISCOVERY : accents, indicateurs, graphiques, fonds de boutons à texte foncé
GREEN_TEXT = "#4D7A00"   # vert lisible : texte, liens, bouton principal (texte blanc)
GREEN_DEEP = "#2F4A00"   # titres, bandeaux
GREEN_SOFT = "#F3F8EB"   # fond secondaire, survol
INK = "#1F2A10"          # texte principal
MUTED = "#5F6B52"        # texte secondaire
BORDER = "#E3EBD6"       # bordures

# Ancienne palette (framboise / prune / violet) -> jeton (L1 T1.4). Sert au remplacement et au garde-fou.
LEGACY = {
    "#B0124F": GREEN_TEXT, "#A00062": GREEN, "#E0177A": GREEN, "#D9537F": GREEN,
    "#4A1942": GREEN_DEEP, "#3D1559": GREEN_DEEP, "#6E3A64": GREEN_DEEP, "#6B2366": GREEN_DEEP,
    "#7A3E9D": GREEN, "#5A1F78": GREEN, "#6E2A8C": GREEN, "#9C6BB8": GREEN,
    "#2B1B33": INK, "#4B4453": INK, "#172342": INK, "#6B6475": MUTED,
    "#E6E3EA": BORDER, "#CFC9D6": BORDER, "#D9D4DE": BORDER, "#ECEAF0": BORDER,
    "#F6F6F8": WHITE, "#F3F4F8": WHITE,
    "#F1EEF3": GREEN_SOFT, "#F4E7EE": GREEN_SOFT, "#FBF2F7": GREEN_SOFT, "#EFE7F2": GREEN_SOFT,
    "#F3E9F7": GREEN_SOFT, "#ECE3F5": GREEN_SOFT, "#F1DDEB": GREEN_SOFT, "#EAD3E0": GREEN_SOFT, "#E3D3EC": GREEN_SOFT,
}
