"""V1 L8 (FB61) — Marketplace d'entreprise : Business Skills, Team Blueprints, agents, outils, Sector Packs.

Catalogue unique en lecture ; chaque réutilisation est tracée (marketplace_reuse) pour mesurer la capitalisation
(valeur métier L8 : « Réutilisations »). Toute contribution non validée reste marquée « à valider ».
"""
from __future__ import annotations

import json
import uuid
from typing import Any, Callable, Sequence

from backend import business_skills as BS
from backend import sector_packs as SP
from backend import team_design as TD

KINDS = {"skill": "Business Skill", "blueprint": "Team Blueprint", "agent": "Agent", "outil": "Outil",
         "pack": "Sector Pack"}


def catalog(agents: Sequence[dict], tools: Sequence[Any], saved_blueprints: Sequence[dict] = (),
            available_tools: set | None = None) -> list[dict]:
    avail = available_tools if available_tools is not None else {getattr(t, "tool_id", "") for t in tools}
    items = []
    for s in BS.SKILLS:
        items.append({"kind": "skill", "id": s.skill_id, "nom": s.name,
                      "description": f"{s.kind} · {s.domain} · entrées : {s.inputs} · sorties : {s.outputs}",
                      "origine": s.origin or "Catalogue EIA", "statut": BS.status(s, avail), "validation": "à valider"})
    for b in TD.blueprints():
        items.append({"kind": "blueprint", "id": f"tpl:{b['id']}", "nom": b["nom"], "description": b["description"],
                      "origine": "Catalogue EIA", "statut": "disponible", "validation": "à valider",
                      "roles": [r["role"] for r in b["roles"]]})
    for a in saved_blueprints:
        p = a.get("payload") or {}
        items.append({"kind": "blueprint", "id": a["ref"], "nom": a.get("title") or p.get("nom"),
                      "description": p.get("mission") or "", "origine": f"Équipe de {a.get('owner', '?')}",
                      "statut": "partagé", "validation": p.get("statut", "à valider"),
                      "roles": [r.get("role") for r in p.get("roles", [])]})
    for a in agents:
        if a.get("status") == "publie":
            items.append({"kind": "agent", "id": a["agent_id"], "nom": a["name"], "description": a.get("description")
                          or a.get("tagline") or "", "origine": a.get("owner", ""), "statut": "publié",
                          "validation": "validé"})
    for t in tools:
        if getattr(t, "status", "") == "publie":
            items.append({"kind": "outil", "id": t.tool_id, "nom": t.name, "description": t.description,
                          "origine": t.category, "statut": "publié", "validation": "validé"})
    for p in SP.packs():
        m = p.manifest
        items.append({"kind": "pack", "id": m.pack_id, "nom": m.name, "description": m.description,
                      "origine": f"Secteur {m.sector} · v{m.version}", "statut": m.status, "validation": "à valider",
                      "contenus": {k: len(getattr(p, k)()) for k in SP.KINDS}})
    for b in SP.contributions("blueprints"):
        items.append({"kind": "blueprint", "id": f"pack:{b['pack_id']}:{b['id']}", "nom": b["nom"],
                      "description": b.get("description", ""), "origine": f"Sector Pack {b['pack']}",
                      "statut": "proposé", "validation": "à valider", "roles": [r["role"] for r in b.get("roles", [])]})
    for s in SP.contributions("skills"):
        items.append({"kind": "skill", "id": f"pack:{s['pack_id']}:{s['id']}", "nom": s["nom"],
                      "description": s.get("objectif", ""), "origine": f"Sector Pack {s['pack']}",
                      "statut": "proposé", "validation": "à valider"})
    return items


def search(items: Sequence[dict], query: str = "", kind: str = "") -> list[dict]:
    from backend.business_skills import _tok
    q = _tok(query)
    out = []
    for i in items:
        if kind and i["kind"] != kind:
            continue
        s = (2 * len(q & _tok(i["nom"])) + len(q & _tok(f"{i.get('description', '')} {' '.join(i.get('roles') or [])}"))
             if q else 1)                       # le nom pèse double
        if s:
            out.append((s, i))
    return [i for _, i in sorted(out, key=lambda x: (-x[0], x[1]["nom"]))]


def blueprint_draft(item_id: str, agents: Sequence[dict], saved: Sequence[dict] = (), filiere: str = "Transverse",
                    owner: str = "") -> TD.TeamDraft:
    """Réutiliser un modèle : catalogue (tpl:), Sector Pack (pack:) ou équipe partagée (art://)."""
    if item_id.startswith("tpl:"):
        return TD.from_blueprint(item_id[4:], list(agents), filiere=filiere, owner=owner)
    if item_id.startswith("pack:"):
        _, pid, bid = item_id.split(":", 2)
        b = next((x for x in SP.contributions("blueprints") if x["pack_id"] == pid and x["id"] == bid), None)
        if b is None:
            raise KeyError(item_id)
        roles = [{"code": "", "role": r["role"], "fonctions": r.get("fonctions", "")} for r in b["roles"]]
        return TD.from_roles(b["nom"], b.get("description", ""), roles, list(agents), filiere, owner,
                             source=f"Sector Pack {b['pack']}")
    a = next((x for x in saved if x["ref"] == item_id), None)
    if a is None:
        raise KeyError(item_id)
    p = a.get("payload") or {}
    roles = [{"code": "", "role": r.get("role", ""), "fonctions": " ".join(r.get("outils") or [])}
             for r in p.get("roles", [])]
    return TD.from_roles(p.get("nom") or a.get("title"), p.get("mission", ""), roles, list(agents), filiere, owner,
                         source=f"modèle partagé {item_id}")


class ReuseLog:
    def __init__(self, data: Any, table: Callable[[str], str]):
        self.data, self.t = data, table

    def record(self, kind: str, item_id: str, user: str, workspace_key: str = "", target_id: str = "") -> str:
        if kind not in KINDS:
            raise ValueError(kind)
        rid = uuid.uuid4().hex[:12]
        self.data.execute(f"INSERT INTO {self.t('marketplace_reuse')} (reuse_id, item_kind, item_id, used_by, "
                          "workspace_key, target_id, used_at) VALUES (:r, :k, :i, :u, :w, :t, current_timestamp())",
                          {"r": rid, "k": kind, "i": item_id, "u": user, "w": workspace_key, "t": target_id})
        return rid

    def counts(self) -> dict:
        rows = self.data.query(f"SELECT item_kind, item_id, count(*) AS n FROM {self.t('marketplace_reuse')} "
                               "GROUP BY item_kind, item_id")["rows"]
        return {(r["item_kind"], r["item_id"]): int(r["n"]) for r in rows}


def as_json(items: Sequence[dict]) -> str:
    return json.dumps(list(items), ensure_ascii=False, default=str)
