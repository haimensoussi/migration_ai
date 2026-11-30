"""V1 L7a (FB34, FB35) — Extraction par format, avec localisation (page, diapositive, feuille) pour les citations.

PDF, Word, PowerPoint : ai_parse_document (texte par élément, page_id dans bbox ; vérifié sur un PDF réel le
30/11/2026, version 2.0). Word et PowerPoint : supportés par la documentation, non testés sur SNCF.
Excel : non supporté par ai_parse_document -> lecture dédiée du XLSX (zip + XML, sans openpyxl) : feuille, lignes,
en-têtes. Texte, Markdown, CSV, JSON : lus directement.
"""
from __future__ import annotations

import io
import json
import re
import zipfile
import xml.etree.ElementTree as ET

FORMATS = {".pdf": "pdf", ".docx": "word", ".doc": "word", ".pptx": "powerpoint", ".ppt": "powerpoint",
           ".xlsx": "excel", ".txt": "texte", ".md": "texte", ".csv": "texte", ".json": "texte"}
PARSED = ("pdf", "word", "powerpoint")
UNIT = {"pdf": "page", "word": "page", "powerpoint": "diapositive"}
MAX_BYTES = 50 * 1024 * 1024
XLSX_ROWS_PER_BLOCK = 25
_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def file_format(name: str) -> str | None:
    m = re.search(r"(\.[A-Za-z0-9]+)$", name or "")
    return FORMATS.get(m.group(1).lower()) if m else None


def from_parsed(parsed, fmt: str = "pdf") -> list[tuple[str, str]]:
    """Sortie ai_parse_document -> [(localisation, texte)] regroupés par page / diapositive."""
    if isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except ValueError:
            return [("document", parsed)] if parsed.strip() else []
    if (parsed or {}).get("error_status"):
        raise ValueError(f"ai_parse_document : {parsed['error_status']}")
    pages: dict[int, list[str]] = {}
    for e in ((parsed or {}).get("document") or {}).get("elements") or []:
        txt = str(e.get("content") or "").strip()
        if not txt or e.get("type") in ("page_header", "page_footer"):
            continue
        bbox = e.get("bbox") or [{}]
        pid = int((bbox[0] or {}).get("page_id") or 0)
        pages.setdefault(pid, []).append(txt)
    unit = UNIT.get(fmt, "page")
    return [(f"{unit} {p + 1}", "\n\n".join(t)) for p, t in sorted(pages.items())]


def _cell_ref_col(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref or "A").group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def from_xlsx(data: bytes, rows_per_block: int = XLSX_ROWS_PER_BLOCK) -> list[tuple[str, str]]:
    """Excel -> blocs « feuille X, lignes a-b » ; chaque ligne est rendue « en-tête : valeur ; ... »."""
    z = zipfile.ZipFile(io.BytesIO(data))
    ss = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", _NS):
            ss.append("".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t")))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    out = []
    for s in wb.find("m:sheets", _NS):
        target = rels[s.get(f"{{{_NS['r']}}}id")].lstrip("/")
        path = target if target.startswith("xl/") else f"xl/{target}"
        rows = []
        for row in ET.fromstring(z.read(path)).iter(f"{{{_NS['m']}}}row"):
            vals: dict[int, str] = {}
            for c in row.findall("m:c", _NS):
                v, t = c.find("m:v", _NS), c.get("t")
                if t == "s" and v is not None:
                    val = ss[int(v.text)]
                elif t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter(f"{{{_NS['m']}}}t"))
                else:
                    val = v.text if v is not None else ""
                if str(val).strip():
                    vals[_cell_ref_col(c.get("r") or "A")] = str(val).strip()
            if vals:
                rows.append((int(row.get("r") or len(rows) + 1), vals))
        if not rows:
            continue
        header = rows[0][1]
        body = rows[1:] or rows
        name = s.get("name")
        for i in range(0, len(body), rows_per_block):
            blk = body[i:i + rows_per_block]
            lines = ["; ".join(f"{header.get(k, f'colonne {k + 1}')} : {v}" for k, v in sorted(vals.items()))
                     for _, vals in blk]
            out.append((f"feuille {name}, lignes {blk[0][0]}-{blk[-1][0]}", "\n".join(lines)))
    return out


def from_text(data: bytes) -> list[tuple[str, str]]:
    t = data.decode("utf-8", "replace")
    return [("document", t)] if t.strip() else []
