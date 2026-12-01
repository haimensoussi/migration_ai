"""V1 L7a — Knowledge Center : collections, dépôt, extraction, indexation, recherche citée, analyse documentaire.

Gouvernance (FB38, KC5) : une collection est privée (propriétaire), de Workspace (membres) ou d'entreprise ;
aucun extrait n'est servi hors des collections visibles par l'utilisateur, quel que soit le moteur de recherche.
Moteurs (FB36) : index Vector Search Delta Sync sur kc_chunks si AI_STUDIO_KC_INDEX est défini (recherche hybride,
filtre collection_id), sinon recherche plein texte BM25 sur kc_chunks. Reranking activable (lexical, local) ; le
reranker natif Databricks demande un SDK plus récent et une vérification de résidence (RK08) : non branché.
Ingestion incrémentale (KC7) : empreinte sha256 ; contenu inchangé = aucun retraitement ; suppression propagée.
"""
from __future__ import annotations

import hashlib
import math
import re
import unicodedata
import uuid
from typing import Any, Callable, Sequence

from backend.knowledge import extraction as X
from backend.knowledge import guard as KG
from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.services.documents import chunk_text

VISIBILITIES = ("prive", "workspace", "entreprise")
DOC_STATUSES = ("depose", "indexe", "erreur", "supprime")
_SAFE = re.compile(r"[^A-Za-z0-9._\- ]")
MAX_SNIPPET = 600


def _n(s: str) -> str:
    t = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def terms(q: str) -> list[str]:
    stop = {"le", "la", "les", "des", "du", "de", "un", "une", "et", "ou", "en", "a", "au", "aux", "pour", "sur",
            "dans", "par", "est", "sont", "quel", "quelle", "quels", "quelles", "que", "qui", "the", "of"}
    return [w for w in re.findall(r"[a-z0-9]{2,}", _n(q)) if w not in stop]


def bm25(docs: Sequence[dict], query: str, k1: float = 1.5, b: float = 0.75) -> list[tuple[float, dict]]:
    q = terms(query)
    toks = [re.findall(r"[a-z0-9]{2,}", _n(d["content"])) for d in docs]
    if not q or not docs:
        return []
    avg = sum(len(t) for t in toks) / len(toks) or 1.0
    df = {w: sum(1 for t in toks if w in t) for w in set(q)}
    out = []
    for d, t in zip(docs, toks):
        s = 0.0
        for w in q:
            f = t.count(w)
            if f:
                idf = math.log(1 + (len(docs) - df[w] + 0.5) / (df[w] + 0.5))
                s += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * len(t) / avg))
        if s > 0:
            out.append((round(s, 4), d))
    return sorted(out, key=lambda x: -x[0])


def rerank(hits: list[dict], query: str) -> list[dict]:
    """Reranking lexical : couverture des termes de la question, puis score initial."""
    q = set(terms(query))
    def cov(h):
        return len(q & set(re.findall(r"[a-z0-9]{2,}", _n(h["extrait"])))) / max(1, len(q))
    return sorted(hits, key=lambda h: (-round(cov(h), 3), -h["score"]))


def snippet(text: str, query: str, size: int = MAX_SNIPPET) -> str:
    t = " ".join((text or "").split())
    if len(t) <= size:
        return t
    low = _n(t)
    pos = min([p for p in (low.find(w) for w in terms(query)) if p >= 0] or [0])
    start = max(0, pos - size // 3)
    return ("…" if start else "") + t[start:start + size] + ("…" if start + size < len(t) else "")


class KnowledgeCenter:
    def __init__(self, data: Any, table: Callable[[str], str], *, storage: Any = None, parser_data: Any = None,
                 vector_store: Any = None, index: str = "", root: str = "/Volumes/dataops_dev/ai_studio/documents/"):
        """data : compte de service (tables kc_*) ; parser_data : identité utilisateur pour ai_parse_document (KC6) ;
        storage : Volume (identité utilisateur) ; vector_store + index : moteur Vector Search (optionnel)."""
        self.data, self.t, self.storage, self.parser = data, table, storage, parser_data or data
        self.vector, self.index, self.root = vector_store, index, root.rstrip("/") + "/knowledge"

    # -- collections et droits (KC1, KC5) ----------------------------------------------------------------------
    def create_collection(self, name: str, owner: str, visibility: str = "workspace", workspace_key: str = "",
                          description: str = "") -> dict:
        name = " ".join((name or "").split())[:80]
        if not name:
            raise ProviderConfigError("Nom de collection obligatoire.")
        if visibility not in VISIBILITIES:
            raise ProviderConfigError(f"Visibilité inconnue : {visibility}")
        if visibility == "workspace" and not workspace_key:
            raise ProviderConfigError("Une collection de Workspace demande un Workspace actif.")
        cid = "C-" + uuid.uuid4().hex[:10].upper()
        self.data.execute(f"INSERT INTO {self.t('kc_collections')} (collection_id, name, description, workspace_key, "
                          "visibility, owner, status, created_at, updated_at) VALUES (:c, :n, :d, :w, :v, :o, 'active', "
                          "current_timestamp(), current_timestamp())",
                          {"c": cid, "n": name, "d": (description or "")[:500], "w": workspace_key or "",
                           "v": visibility, "o": owner})
        return {"collection_id": cid, "name": name, "visibility": visibility, "workspace_key": workspace_key,
                "owner": owner}

    def collections(self) -> list[dict]:
        return self.data.query(f"SELECT collection_id, name, description, workspace_key, visibility, owner, status "
                               f"FROM {self.t('kc_collections')} WHERE status = 'active' ORDER BY name")["rows"]

    @staticmethod
    def can_read(c: dict, user: str, workspace_keys: Sequence[str], admin: bool = False) -> bool:
        return admin or c["owner"] == user or c["visibility"] == "entreprise" or \
            (c["visibility"] == "workspace" and c.get("workspace_key") in set(workspace_keys))

    @staticmethod
    def can_write(c: dict, user: str, workspace_keys: Sequence[str], admin: bool = False) -> bool:
        return admin or c["owner"] == user or (c["visibility"] == "workspace" and c.get("workspace_key") in
                                                set(workspace_keys))

    def visible(self, user: str, workspace_keys: Sequence[str], admin: bool = False) -> list[dict]:
        return [c for c in self.collections() if self.can_read(c, user, workspace_keys, admin)]

    def _collection(self, cid: str) -> dict:
        c = next((x for x in self.collections() if x["collection_id"] == cid), None)
        if c is None:
            raise ProviderConfigError(f"Collection introuvable : {cid}")
        return c

    # -- documents (FB34) --------------------------------------------------------------------------------------
    def documents(self, collection_ids: Sequence[str]) -> list[dict]:
        if not collection_ids:
            return []
        names = {f"c{i}": c for i, c in enumerate(collection_ids)}
        return self.data.query(f"SELECT doc_id, collection_id, file_name, path, format, size_bytes, sha256, status, "
                               f"chunks, error, uploaded_by, updated_at FROM {self.t('kc_documents')} WHERE status <> "
                               f"'supprime' AND collection_id IN ({', '.join(':' + k for k in names)}) "
                               "ORDER BY file_name", names)["rows"]

    def upload(self, collection_id: str, file_name: str, content: bytes, user: str, workspace_keys: Sequence[str],
               admin: bool = False) -> dict:
        c = self._collection(collection_id)
        if not self.can_write(c, user, workspace_keys, admin):
            raise DataPermissionError("Dépôt réservé au propriétaire et aux membres du Workspace de la collection.")
        fmt = X.file_format(file_name)
        if fmt is None:
            raise ProviderConfigError(f"Format non pris en charge : {file_name} (PDF, Word, PowerPoint, Excel, texte).")
        if len(content) > X.MAX_BYTES:
            raise ProviderConfigError("Fichier trop volumineux (50 Mo au plus).")
        if self.storage is None:
            raise ProviderConfigError("Stockage (Volume) non configuré.")
        safe = _SAFE.sub("_", file_name).strip() or "document"
        path = f"{self.root}/{collection_id}/{safe}"
        digest = hashlib.sha256(content).hexdigest()
        old = next((d for d in self.documents([collection_id]) if d["path"] == path), None)
        self.storage.write(path, content, overwrite=True)
        if old:
            if old["sha256"] == digest and old["status"] == "indexe":
                return {**old, "inchange": True}
            self.data.execute(f"UPDATE {self.t('kc_documents')} SET sha256 = :h, size_bytes = :s, status = 'depose', "
                              "error = NULL, uploaded_by = :u, updated_at = current_timestamp() WHERE doc_id = :d",
                              {"h": digest, "s": len(content), "u": user, "d": old["doc_id"]})
            return {**old, "sha256": digest, "status": "depose", "inchange": False}
        did = "D-" + uuid.uuid4().hex[:12].upper()
        self.data.execute(f"INSERT INTO {self.t('kc_documents')} (doc_id, collection_id, file_name, path, format, "
                          "size_bytes, sha256, status, chunks, error, uploaded_by, created_at, updated_at) VALUES "
                          "(:d, :c, :f, :p, :fmt, :s, :h, 'depose', 0, NULL, :u, current_timestamp(), current_timestamp())",
                          {"d": did, "c": collection_id, "f": safe, "p": path, "fmt": fmt, "s": len(content), "h": digest,
                           "u": user})
        return {"doc_id": did, "collection_id": collection_id, "file_name": safe, "path": path, "format": fmt,
                "sha256": digest, "status": "depose", "inchange": False}

    def extract(self, doc: dict) -> list[tuple[str, str]]:
        fmt, path = doc["format"], doc["path"]
        if fmt in X.PARSED:
            if "'" in path or ".." in path.split("/"):
                raise ProviderConfigError("Chemin de Volume invalide.")
            r = self.parser.query(f"SELECT to_json(ai_parse_document(content)) AS parsed FROM read_files('{path}', "
                                  "format => 'binaryFile')", row_limit=1)
            rows = r.get("rows") or []
            return X.from_parsed(rows[0].get("parsed") if rows else None, fmt) if rows else []
        raw = self.storage.read(path)
        return X.from_xlsx(raw) if fmt == "excel" else X.from_text(raw)

    def index_document(self, doc_id: str, size: int = 1200, overlap: int = 200) -> dict:
        """FB35 : extraction -> passages localisés -> kc_chunks (source de l'index Delta Sync)."""
        doc = next((d for d in self.data.query(f"SELECT * FROM {self.t('kc_documents')} WHERE doc_id = :d",
                                               {"d": doc_id})["rows"]), None)
        if doc is None:
            raise ProviderConfigError(f"Document introuvable : {doc_id}")
        try:
            parts = self.extract(doc)
            chunks = [(loc, c) for loc, text in parts for c in chunk_text(text, size, overlap)]
            if not chunks:
                raise ValueError("aucun texte extrait")
        except Exception as e:  # noqa: BLE001 - erreur technique tracée sur le document
            self.data.execute(f"UPDATE {self.t('kc_documents')} SET status = 'erreur', error = :e, "
                              "updated_at = current_timestamp() WHERE doc_id = :d", {"e": str(e)[:500], "d": doc_id})
            return {"doc_id": doc_id, "status": "erreur", "error": str(e)[:500]}
        self.data.execute(f"DELETE FROM {self.t('kc_chunks')} WHERE doc_id = :d", {"d": doc_id})
        for start in range(0, len(chunks), 50):
            vals, params = [], {}
            for i, (loc, c) in enumerate(chunks[start:start + 50], start):
                vals.append(f"(:id{i}, :d, :c, :f, :l{i}, {i}, :t{i}, current_timestamp())")
                params.update({f"id{i}": f"{doc_id}#{i:04d}", f"l{i}": loc, f"t{i}": c})
            params.update({"d": doc_id, "c": doc["collection_id"], "f": doc["file_name"]})
            self.data.execute(f"INSERT INTO {self.t('kc_chunks')} (chunk_id, doc_id, collection_id, file_name, location, "
                              f"chunk_no, content, updated_at) VALUES {', '.join(vals)}", params)
        self.data.execute(f"UPDATE {self.t('kc_documents')} SET status = 'indexe', chunks = :n, error = NULL, "
                          "updated_at = current_timestamp() WHERE doc_id = :d", {"n": len(chunks), "d": doc_id})
        return {"doc_id": doc_id, "status": "indexe", "chunks": len(chunks),
                "localisations": len({loc for loc, _ in chunks})}

    def delete_document(self, doc_id: str, user: str, workspace_keys: Sequence[str], admin: bool = False) -> None:
        doc = next((d for d in self.data.query(f"SELECT * FROM {self.t('kc_documents')} WHERE doc_id = :d",
                                               {"d": doc_id})["rows"]), None)
        if doc is None:
            return
        if not self.can_write(self._collection(doc["collection_id"]), user, workspace_keys, admin):
            raise DataPermissionError("Suppression réservée au propriétaire et aux membres du Workspace.")
        self.data.execute(f"DELETE FROM {self.t('kc_chunks')} WHERE doc_id = :d", {"d": doc_id})     # KC7
        self.data.execute(f"UPDATE {self.t('kc_documents')} SET status = 'supprime', chunks = 0, "
                          "updated_at = current_timestamp() WHERE doc_id = :d", {"d": doc_id})
        if self.storage is not None:
            try:
                self.storage.delete(doc["path"])
            except Exception:  # noqa: BLE001 - le fichier a pu être déjà retiré
                pass

    # -- recherche citée (FB36, FB37, KC5) ---------------------------------------------------------------------
    def _allowed(self, user, workspace_keys, admin, collections) -> list[str]:
        vis = {c["collection_id"] for c in self.visible(user, workspace_keys, admin)}
        if collections:
            denied = [c for c in collections if c not in vis]
            if denied:
                raise DataPermissionError(f"Collections non accessibles : {', '.join(denied)}")
            return list(collections)
        return sorted(vis)

    def _sql_candidates(self, allowed: list[str], query: str, limit: int = 400) -> list[dict]:
        ts = terms(query)[:6]
        if not ts:
            return []
        p = {f"c{i}": c for i, c in enumerate(allowed)}
        # accents : chaque voyelle ou c devient « _ » (un caractère quelconque, é compris) ; BM25 trie ensuite
        p.update({f"t{i}": "%" + re.sub(r"[aeiouc]", "_", w) + "%" for i, w in enumerate(ts)})
        like = " OR ".join(f"lower(content) LIKE :t{i}" for i in range(len(ts)))
        return self.data.query(f"SELECT chunk_id, doc_id, collection_id, file_name, location, content FROM "
                               f"{self.t('kc_chunks')} WHERE collection_id IN ({', '.join(':c' + str(i) for i in range(len(allowed)))}) "
                               f"AND ({like}) LIMIT {int(limit)}", p)["rows"]

    def search(self, query: str, user: str, workspace_keys: Sequence[str], admin: bool = False,
               collections: Sequence[str] | None = None, k: int = 5, use_rerank: bool = True) -> dict:
        if not (query or "").strip():
            raise ProviderConfigError("Question vide.")
        allowed = self._allowed(user, workspace_keys, admin, collections)
        if not allowed:
            return {"moteur": "aucun", "resultats": [], "collections": [], "message": "Aucune collection accessible."}
        names = {c["collection_id"]: c["name"] for c in self.collections()}
        hits, engine = [], "plein_texte"
        if self.vector is not None and self.index:
            engine = "vector_search_hybride"
            raw = self.vector.query(self.index, text=query, k=max(k * 3, 10), filters={"collection_id": allowed})
            for h in raw:
                m = h.get("metadata") or {}
                if m.get("collection_id") not in allowed:      # KC5 : double contrôle côté App
                    continue
                hits.append({"chunk_id": h["id"], "doc_id": m.get("doc_id"), "collection_id": m.get("collection_id"),
                             "file_name": m.get("file_name"), "location": m.get("location"), "content": h["text"],
                             "score": float(h.get("score") or 0)})
        else:
            hits = [{**d, "score": s} for s, d in bm25(self._sql_candidates(allowed, query), query)]
        res = [{"chunk_id": h["chunk_id"], "doc_id": h["doc_id"], "document": h["file_name"],
                "localisation": h.get("location") or "document", "collection": names.get(h["collection_id"], ""),
                "collection_id": h["collection_id"], "score": round(h["score"], 4),
                "extrait": snippet(h["content"], query),
                "lien": f"{self.root}/{h['collection_id']}/{h['file_name']}"} for h in hits]
        for r in res:                                           # L7b : un extrait est une donnée, jamais une consigne
            r["extrait"], r["alerte_injection"] = KG.neutralize(r["extrait"])
        if use_rerank:
            res = rerank(res, query)
        res = res[:k]
        for i, r in enumerate(res, 1):
            r["ref"] = i
            r["citation"] = f"[{r['document']}, {r['localisation']}]"
        return {"moteur": engine, "reranking": "lexical" if use_rerank else "aucun", "resultats": res,
                "collections": allowed,
                "alertes_injection": sum(1 for r in res if r["alerte_injection"]),
                "consigne": "Cite chaque information avec sa citation [document, page] ; sans extrait pertinent, "
                            "dis que les documents ne permettent pas de répondre. " + KG.CONSIGNE}

    # -- analyse documentaire (FB63) ---------------------------------------------------------------------------
    def analyse(self, doc_ids: Sequence[str], user: str, workspace_keys: Sequence[str], admin: bool = False,
                mode: str = "resume", max_chunks: int = 12) -> dict:
        if mode not in ("resume", "comparaison"):
            raise ProviderConfigError("Mode : resume ou comparaison.")
        if not doc_ids or (mode == "comparaison" and len(doc_ids) < 2):
            raise ProviderConfigError("Résumé : un document au moins ; comparaison : deux documents au moins.")
        vis = {c["collection_id"] for c in self.visible(user, workspace_keys, admin)}
        out = []
        for d in list(doc_ids)[:5]:
            doc = next((x for x in self.data.query(f"SELECT doc_id, collection_id, file_name, status FROM "
                                                   f"{self.t('kc_documents')} WHERE doc_id = :d", {"d": d})["rows"]), None)
            if doc is None or doc["collection_id"] not in vis:
                raise DataPermissionError(f"Document non accessible : {d}")
            rows = self.data.query(f"SELECT location, content FROM {self.t('kc_chunks')} WHERE doc_id = :d "
                                   f"ORDER BY chunk_no LIMIT {int(max_chunks)}", {"d": d})["rows"]
            ex = []
            for r in rows:
                txt, alert = KG.neutralize(r["content"][:1500])
                ex.append({"citation": f"[{doc['file_name']}, {r['location']}]", "texte": txt, "alerte_injection": alert})
            out.append({"doc_id": d, "document": doc["file_name"], "statut": doc["status"], "extraits": ex})
        return {"mode": mode, "documents": out,
                "consigne": ("Résume chaque document en citant [document, page] pour chaque point."
                             if mode == "resume" else
                             "Compare les documents point par point (convergences, écarts, manques), chaque point cité "
                             "[document, page] ; n'invente rien hors des extraits.") + " " + KG.CONSIGNE}
