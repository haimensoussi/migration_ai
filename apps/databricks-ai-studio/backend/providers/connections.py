"""Référentiel des connexions (V0.3) : Configurer -> Tester -> Valider -> Activer -> Superviser.

Chaque connexion décrit, pour une technologie, ses paramètres (endpoint, port, protocole, version d'API,
authentification, référence de secret, tenant / client, identifiants de modèles ou de ressources, paramètres,
Workspace, timeout et reprises). Aucune valeur secrète n'est stockée : uniquement des références env:/secret:.

Cycle : configuree -> (test) testee | en_echec -> (admin) validee -> (admin) activee <-> desactivee.
Toute modification d'un paramètre technique ramène la connexion à « configuree » (test et validation à refaire).
Une connexion activée rend son Provider activable sans modifier le code (validation d'exploitation), à condition
que le Provider soit développé (statut disponible) ; un Provider prévu ne l'est jamais.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from backend.providers.errors import DataNotFound, DataPermissionError, ProviderConfigError
from backend.providers.secrets import SecretRef, redact

TABLE = "provider_connections"
STATUSES = ("configuree", "testee", "en_echec", "validee", "activee", "desactivee")
TECH_FIELDS = ("technology", "endpoint", "port", "protocol", "api_version", "auth_method", "secret_ref", "tenant_id",
               "client_id", "resources", "params")
_SECRETISH = re.compile(r"(key|secret|password|passwd|token|pwd|sas|signature)", re.I)


@dataclass(frozen=True)
class Technology:
    key: str
    label: str
    providers: tuple[tuple[str, str], ...]          # (famille, provider) servis par cette connexion
    endpoint: str                                    # endpoint par défaut ou gabarit
    port: int = 443
    protocol: str = "https"
    api_version: str = ""
    auth: tuple[str, ...] = ("bearer",)
    required: tuple[str, ...] = ("endpoint",)
    resources: tuple[str, ...] = ()                  # identifiants attendus (modèles, déploiements, index...)
    probe: str = ""                                  # chemin GET de découverte des capacités ("" = DNS/TCP seulement)
    doc: str = ""
    flow: str = "App -> service (sortant)"
    probe_auth: bool = True                          # False : point de découverte public (aucun secret envoyé)


TECHNOLOGIES: dict[str, Technology] = {t.key: t for t in (
    Technology("databricks", "Databricks (SQL, Serving, Vector Search, Volumes)",
               (("data", "databricks"), ("llm", "databricks"), ("catalog", "databricks"), ("identity", "databricks"),
                ("storage", "databricks"), ("embedding", "databricks"), ("vector_store", "databricks"),
                ("jobs", "databricks")),
               "https://<workspace>.azuredatabricks.net", auth=("oauth_user", "oauth_service_principal"),
               required=(), resources=("warehouse_id", "default_model", "embedding_model", "vector_index",
                                       "storage_root"), probe="", doc="https://learn.microsoft.com/azure/databricks/",
               flow="App -> Workspace (interne)"),
    Technology("openai", "OpenAI (LLM, embeddings, Realtime)", (("llm", "openai"), ("embedding", "openai")),
               "https://api.openai.com/v1", required=("endpoint", "secret_ref"),
               resources=("models", "embedding_model", "realtime_model"), probe="/models",
               doc="https://platform.openai.com/docs/api-reference"),
    Technology("azure_openai", "Azure OpenAI", (("llm", "azure_openai"), ("embedding", "azure_openai")),
               "https://<ressource>.openai.azure.com", api_version="2024-10-21", auth=("api_key", "entra_id"),
               required=("endpoint", "api_version"), resources=("deployments", "embedding_deployment"),
               probe="/openai/models", doc="https://learn.microsoft.com/azure/ai-services/openai/reference"),
    Technology("nvidia_nim", "NVIDIA NIM", (("llm", "nvidia_nim"), ("embedding", "nvidia_nim")),
               "https://integrate.api.nvidia.com/v1", required=("endpoint", "secret_ref"),
               resources=("models", "embedding_model"), probe="/models", doc="https://docs.api.nvidia.com/nim/"),
    Technology("power_automate", "Power Automate (flux HTTP)", (),
               "https://<region>.logic.azure.com", auth=("sas_url",), required=("secret_ref",),
               resources=("flows",), probe="", doc="https://learn.microsoft.com/power-automate/"),
    Technology("entra_id", "Microsoft Entra ID", (("identity", "entra_id"),), "https://login.microsoftonline.com",
               auth=("client_credentials",), required=("tenant_id", "client_id", "secret_ref"),
               probe="/{tenant_id}/v2.0/.well-known/openid-configuration", probe_auth=False,
               doc="https://learn.microsoft.com/entra/identity-platform/"),
    Technology("azure_blob", "Azure Blob / ADLS Gen2", (("storage", "azure_blob"),),
               "https://<compte>.blob.core.windows.net", api_version="2023-11-03", auth=("entra_id", "sas_url"),
               required=("endpoint",), resources=("containers",), doc="https://learn.microsoft.com/rest/api/storageservices/"),
    Technology("azure_ai_search", "Azure AI Search", (("vector_store", "azure_ai_search"),),
               "https://<service>.search.windows.net", api_version="2024-07-01", auth=("api_key", "entra_id"),
               required=("endpoint", "api_version"), resources=("indexes",), probe="/indexes",
               doc="https://learn.microsoft.com/rest/api/searchservice/"),
    Technology("purview", "Microsoft Purview", (("catalog", "purview"),), "https://<compte>.purview.azure.com",
               auth=("entra_id",), required=("endpoint", "tenant_id", "client_id"),
               doc="https://learn.microsoft.com/purview/"),
    Technology("azure_sql", "Azure SQL", (("data", "azure_sql"),), "<serveur>.database.windows.net", port=1433,
               protocol="tds", auth=("entra_id", "sql_login"), required=("endpoint", "secret_ref"),
               resources=("database",), doc="https://learn.microsoft.com/azure/azure-sql/"),
    Technology("postgresql", "PostgreSQL", (("data", "postgresql"),), "<hôte>", port=5432, protocol="postgresql",
               auth=("password", "entra_id"), required=("endpoint", "secret_ref"), resources=("database",),
               doc="https://www.postgresql.org/docs/"),
)}


@dataclass(frozen=True)
class Connection:
    connection_id: str
    name: str
    technology: str
    workspace_id: str = "default"
    endpoint: str = ""
    port: int = 443
    protocol: str = "https"
    api_version: str = ""
    auth_method: str = ""
    secret_ref: str = ""
    tenant_id: str = ""
    client_id: str = ""
    resources: Mapping[str, Any] = field(default_factory=dict)
    params: Mapping[str, Any] = field(default_factory=dict)
    timeout_s: float = 30.0
    retries: int = 3
    status: str = "configuree"
    enabled: bool = False
    last_test: Mapping[str, Any] = field(default_factory=dict)
    capabilities: Mapping[str, Any] = field(default_factory=dict)
    updated_by: str = ""
    updated_at: str = ""
    validated_by: str = ""
    validated_at: str = ""

    @property
    def tech(self) -> Technology:
        t = TECHNOLOGIES.get(self.technology)
        if t is None:
            raise ProviderConfigError(f"Technologie de connexion inconnue : {self.technology!r}")
        return t

    def check(self) -> "Connection":
        """Contrôles de configuration (sans réseau) : champs requis, HTTPS, port, secrets par référence uniquement."""
        t = self.tech
        errs = []
        if not (self.name or "").strip():
            errs.append("nom manquant")
        for f in t.required:
            if not str(getattr(self, f) or "").strip():
                errs.append(f"{f} requis")
        if self.endpoint and "<" in self.endpoint:
            errs.append("endpoint à compléter (gabarit)")
        if t.protocol == "https" and self.endpoint and not self.endpoint.lower().startswith("https://"):
            errs.append("endpoint HTTPS obligatoire")
        if not (0 < int(self.port) < 65536):
            errs.append("port invalide")
        if self.auth_method and self.auth_method not in t.auth:
            errs.append(f"authentification {self.auth_method!r} non prise en charge ({', '.join(t.auth)})")
        if self.secret_ref:
            try:
                SecretRef.parse(self.secret_ref)
            except ProviderConfigError:
                errs.append("secret_ref : référence env:NOM ou secret:scope/clé attendue")
        for k, v in {**dict(self.params), **dict(self.resources)}.items():
            if _SECRETISH.search(str(k)) and isinstance(v, str) and v and not re.match(r"^(env|secret):", v):
                errs.append(f"paramètre {k!r} : valeur secrète en clair interdite (référence attendue)")
        if not (0 < float(self.timeout_s) <= 600) or not (0 <= int(self.retries) <= 10):
            errs.append("timeout (0-600 s) ou reprises (0-10) invalides")
        if self.status not in STATUSES:
            errs.append(f"statut inconnu {self.status!r}")
        if errs:
            raise ProviderConfigError("Connexion invalide : " + " ; ".join(errs) + ".")
        return self

    def to_row(self) -> dict[str, Any]:
        body = {k: v for k, v in dataclasses.asdict(self).items()
                if k not in ("connection_id", "status", "enabled", "updated_by", "updated_at")}
        return {"connection_id": self.connection_id, "workspace_id": self.workspace_id, "technology": self.technology,
                "config_json": json.dumps(body, sort_keys=True, default=str), "status": self.status,
                "enabled": bool(self.enabled), "updated_by": self.updated_by, "updated_at": self.updated_at}

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "Connection":
        try:
            body = json.loads(row.get("config_json") or "{}")
        except (TypeError, ValueError):
            body = {}
        known = {f.name for f in dataclasses.fields(cls)}
        body = {k: v for k, v in body.items() if k in known}
        enabled = row.get("enabled")
        return cls(**{**body, "connection_id": str(row.get("connection_id")), "status": str(row.get("status") or
                   "configuree"), "enabled": enabled in (True, 1, "1", "true", "True"),
                   "updated_by": str(row.get("updated_by") or ""), "updated_at": str(row.get("updated_at") or "")})


def new_connection(technology: str, name: str, **kw: Any) -> Connection:
    t = TECHNOLOGIES.get(technology)
    if t is None:
        raise ProviderConfigError(f"Technologie de connexion inconnue : {technology!r}")
    defaults = {"endpoint": t.endpoint, "port": t.port, "protocol": t.protocol, "api_version": t.api_version,
                "auth_method": t.auth[0] if t.auth else ""}
    return Connection(connection_id=kw.pop("connection_id", f"cx_{uuid.uuid4().hex[:12]}"), name=name,
                      technology=technology, **{**defaults, **kw})


# --- Test de connexion -------------------------------------------------------------------------------------------
Resolver = Callable[[str, int], Any]
Opener = Callable[[urllib.request.Request, float], Any]


def _host(c: Connection) -> str:
    e = c.endpoint if "://" in c.endpoint else f"//{c.endpoint}"
    return urllib.parse.urlparse(e).hostname or ""


def _classify(e: BaseException) -> str:
    if isinstance(e, socket.gaierror):
        return "dns"
    if isinstance(e, (socket.timeout, TimeoutError)):
        return "delai"
    if isinstance(e, urllib.error.HTTPError):
        return "authentification" if e.code in (401, 403) else f"http_{e.code}"
    if isinstance(e, (ConnectionRefusedError, OSError, urllib.error.URLError)):
        return "reseau"
    return type(e).__name__


ADVICE = {"dns": "Nom non résolu : ouverture DNS/réseau sortant à demander.",
          "reseau": "Connexion refusée ou filtrée : ouverture du flux (pare-feu / proxy) à demander.",
          "delai": "Délai dépassé : flux filtré ou service lent.",
          "authentification": "Accès refusé : vérifier la référence de secret, le tenant et le client."}


def test_connection(c: Connection, *, resolver: Resolver = socket.getaddrinfo,
                    connect: Callable[[tuple[str, int], float], Any] = socket.create_connection,
                    opener: Opener | None = None, secret_reader: Any = None,
                    clock: Callable[[], float] = time.perf_counter) -> dict[str, Any]:
    """Test réel et sans données métier : configuration, DNS, TCP, puis GET de découverte si la technologie en a un.
    Le résultat ne contient jamais la valeur du secret."""
    steps: list[dict[str, Any]] = []
    t0 = clock()

    def done(ok: bool, cause: str = "", caps: Mapping[str, Any] | None = None) -> dict[str, Any]:
        return {"ok": ok, "cause": cause, "conseil": ADVICE.get(cause, ""), "etapes": steps,
                "duree_ms": round((clock() - t0) * 1000, 1), "capacites": dict(caps or {}),
                "teste_le": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()}
    try:
        c.check()
        steps.append({"etape": "configuration", "ok": True})
    except ProviderConfigError as e:
        steps.append({"etape": "configuration", "ok": False, "detail": str(e)})
        return done(False, "configuration")
    if c.technology == "databricks":
        steps.append({"etape": "supervision", "ok": True, "detail": "contrôlée par l'onglet Santé (identité de session)"})
        return done(True)
    host = _host(c)
    for name, fn in (("dns", lambda: resolver(host, int(c.port))),
                     ("tcp", lambda: _close(connect((host, int(c.port)), min(c.timeout_s, 10.0))))):
        try:
            fn()
            steps.append({"etape": name, "ok": True})
        except Exception as e:  # noqa: BLE001
            cause = _classify(e)
            steps.append({"etape": name, "ok": False, "detail": f"{type(e).__name__}"})
            return done(False, cause)
    probe = c.tech.probe
    if not probe or c.protocol != "https":
        return done(True, caps={"decouverte": "non applicable (DNS/TCP vérifiés)"})
    key = ""
    headers = {"Accept": "application/json"}
    if c.secret_ref and c.tech.probe_auth:
        try:
            key = SecretRef.parse(c.secret_ref).resolve(secret_reader)
        except ProviderConfigError as e:
            steps.append({"etape": "secret", "ok": False, "detail": str(e)[:160]})
            return done(False, "secret")
        steps.append({"etape": "secret", "ok": True})
        headers["api-key" if c.auth_method == "api_key" else "Authorization"] = \
            key if c.auth_method == "api_key" else f"Bearer {key}"
    path = probe.format(tenant_id=c.tenant_id)
    url = c.endpoint.rstrip("/") + path
    if c.api_version:
        url += ("&" if "?" in url else "?") + "api-version=" + urllib.parse.quote(c.api_version)
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        resp = (opener or (lambda r, t: urllib.request.urlopen(r, timeout=t)))(req, c.timeout_s)  # noqa: S310
        try:
            data = json.loads(resp.read() or b"{}")
        finally:
            getattr(resp, "close", lambda: None)()
        ids = [str(m.get("id") or m.get("name")) for m in (data.get("data") or data.get("value") or [])
               if isinstance(m, dict)][:50] if isinstance(data, dict) else []
        steps.append({"etape": "decouverte", "ok": True, "detail": f"{len(ids)} élément(s)"})
        return done(True, caps={"elements": ids, **({k: data[k] for k in ("issuer",) if isinstance(data, dict) and k in data})})
    except Exception as e:  # noqa: BLE001
        cause = _classify(e)
        steps.append({"etape": "decouverte", "ok": False, "detail": redact(f"{type(e).__name__}: {e}", key)[:200]})
        return done(False, cause)


def _close(sock: Any) -> None:
    close = getattr(sock, "close", None)
    if callable(close):
        close()


# --- Cycle de vie et stockage ------------------------------------------------------------------------------------
def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


class ConnectionStore:
    """Persistance via DataProvider (identité de l'App). Écritures réservées aux administrateurs."""

    def __init__(self, data: Any, full_name: str):
        self.data, self.table = data, full_name

    def list(self, workspace_id: str | None = None) -> list[Connection]:
        try:
            sql = f"SELECT * FROM {self.table}" + (" WHERE workspace_id = :w" if workspace_id else "")
            rows = self.data.query(sql, {"w": workspace_id} if workspace_id else None).get("rows") or []
        except DataNotFound:
            return []
        return sorted((Connection.from_row(r) for r in rows), key=lambda c: (c.workspace_id, c.name))

    def get(self, connection_id: str) -> Connection | None:
        return next((c for c in self.list() if c.connection_id == connection_id), None)

    def _write(self, c: Connection, actor: str, is_admin: bool) -> Connection:
        if not is_admin:
            raise DataPermissionError("Seul un administrateur peut modifier une connexion.")
        c = dataclasses.replace(c, updated_by=actor, updated_at=_now())
        row = {**c.to_row(), "updated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None)}
        self.data.upsert(self.table, [row], keys=["connection_id"])
        return c

    def configure(self, c: Connection, *, actor: str, is_admin: bool) -> Connection:
        """Création ou modification. Un changement technique remet la connexion à « configuree »."""
        c.check()
        old = self.get(c.connection_id)
        if old is None or any(getattr(old, f) != getattr(c, f) for f in TECH_FIELDS):
            c = dataclasses.replace(c, status="configuree", enabled=False, last_test={}, capabilities={},
                                    validated_by="", validated_at="")
        return self._write(c, actor, is_admin)

    def record_test(self, c: Connection, result: Mapping[str, Any], *, actor: str, is_admin: bool) -> Connection:
        if c.status == "activee" and not result.get("ok"):
            status, enabled = "en_echec", False          # supervision : une connexion active en échec est suspendue
        else:
            status = ("testee" if c.status in ("configuree", "en_echec", "testee") else c.status) if result.get("ok") \
                else "en_echec"
            enabled = c.enabled and bool(result.get("ok"))
        return self._write(dataclasses.replace(c, status=status, enabled=enabled, last_test=dict(result),
                                               capabilities=dict(result.get("capacites") or {})), actor, is_admin)

    def validate(self, c: Connection, *, actor: str, is_admin: bool) -> Connection:
        if c.status != "testee" or not (c.last_test or {}).get("ok"):
            raise ProviderConfigError("Validation refusée : un test de connexion réussi est requis.")
        return self._write(dataclasses.replace(c, status="validee", validated_by=actor, validated_at=_now()),
                           actor, is_admin)

    def activate(self, c: Connection, *, actor: str, is_admin: bool) -> Connection:
        from backend.providers import factory as F
        if c.status not in ("validee", "desactivee") or not c.validated_by:
            raise ProviderConfigError("Activation refusée : la connexion doit être validée.")
        planned = [f"{k}/{n}" for k, n in c.tech.providers if F.status(k, n) in ("prévu", "inconnu")]
        if planned and len(planned) == len(c.tech.providers):
            raise ProviderConfigError("Activation refusée : Provider non développé (" + ", ".join(planned) + ").")
        return self._write(dataclasses.replace(c, status="activee", enabled=True), actor, is_admin)

    def deactivate(self, c: Connection, *, actor: str, is_admin: bool) -> Connection:
        return self._write(dataclasses.replace(c, status="desactivee", enabled=False), actor, is_admin)


def active_providers(connections: list[Connection]) -> set[tuple[str, str]]:
    """(famille, provider) servis par au moins une connexion activée."""
    return {p for c in connections if c.enabled and c.status == "activee" for p in c.tech.providers}


def settings_overlay(connections: list[Connection]) -> dict[str, Any]:
    """Paramètres de Provider issus des connexions actives (lus par les build_* via getattr(settings, ...))."""
    out: dict[str, Any] = {}
    for c in connections:
        if not (c.enabled and c.status == "activee"):
            continue
        if c.technology == "openai":
            models = c.resources.get("models") or ""
            out.update({"openai_enabled": "true", "openai_base_url": c.endpoint, "openai_api_key_ref": c.secret_ref,
                        "openai_models": ",".join(models) if isinstance(models, (list, tuple)) else str(models),
                        "openai_timeout_s": str(c.timeout_s), "openai_retries": int(c.retries)})
        if c.technology == "databricks":
            for k in ("embedding_model", "vector_index", "vector_columns", "storage_root"):
                if c.resources.get(k):
                    out[{"embedding_model": "default_embedding_model", "storage_root": "storage_roots"}.get(k, k)] = \
                        c.resources[k]
    return out


class SettingsOverlay:
    """Vue des Settings complétée par les connexions actives (aucune modification des Settings d'origine)."""

    def __init__(self, base: Any, extra: Mapping[str, Any]):
        self._base, self._extra = base, dict(extra)

    def __getattr__(self, name: str) -> Any:
        if name in self._extra:
            return self._extra[name]
        return getattr(self._base, name)
