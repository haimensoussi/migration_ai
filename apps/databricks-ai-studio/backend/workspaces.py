"""V1 L2 — Workspaces Enterprise / Domain / Project (FB25, FB26, FB27, FB22) et héritage des droits.

Sources : organizations (Enterprise), domains (Domain), project_workspaces (Project, nouvelle table),
role_assignments (principal_type, principal, role, scope_type platform | domain | project, scope_id).
Héritage : une affectation sur un Workspace vaut pour ses descendants (platform -> domaines -> projets).
Un Domain est visible comme parent d'un Project accessible (lecture du contexte seulement).
Aucun droit n'est créé ici : le créateur d'un Project en devient propriétaire (colonne owner) ; les
habilitations (role_assignments) restent administrées par la gouvernance.
"""
from __future__ import annotations

import datetime as dt
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping

from backend.providers.errors import DataNotFound, DataPermissionError, ProviderConfigError

ENTERPRISE, DOMAIN, PROJECT = "ENTERPRISE", "DOMAIN", "PROJECT"
TECH_ROLES = {"platform_admin", "domain_admin", "agent_developer"}
CREATE_PROJECT_ROLES = {"platform_admin", "domain_admin", "agent_developer"}
# FB22 : outils et flux (et écrans d'exploitation) masqués au profil métier (fichiers de views/)
TECHNICAL_PAGES = {"views/tool_catalog.py", "views/flux.py", "views/monitoring.py", "views/providers.py"}
_NAME = re.compile(r"^[\w À-ÿ'’&().,:/-]{3,80}$")


@dataclass(frozen=True)
class Workspace:
    workspace_id: str
    type: str
    name: str
    parent_id: str | None = None
    owner: str = ""
    status: str = "actif"
    description: str = ""

    @property
    def key(self) -> str:
        return f"{self.type.lower()}:{self.workspace_id}"


@dataclass(frozen=True)
class Access:
    workspace: Workspace
    roles: tuple[str, ...]            # rôles effectifs (hérités compris)
    via: str                          # direct | hérité | parent | propriétaire
    read_only: bool = False           # parent visible pour le contexte uniquement


@dataclass
class WorkspaceTree:
    enterprise: Workspace
    domains: list[Workspace] = field(default_factory=list)
    projects: list[Workspace] = field(default_factory=list)

    def get(self, key: str) -> Workspace | None:
        return next((w for w in self.all() if w.key == key), None)

    def all(self) -> list[Workspace]:
        return [self.enterprise, *self.domains, *self.projects]

    def chain(self, w: Workspace) -> list[Workspace]:
        """Workspace et ses ancêtres (lui-même d'abord)."""
        out, cur = [w], w
        while cur.parent_id:
            parent = next((x for x in self.all() if x.workspace_id == cur.parent_id and x.type != cur.type), None)
            if parent is None:
                break
            out.append(parent)
            cur = parent
        return out


def _now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None)


ROWS_TTL_S = 30.0
_ROWS_CACHE: dict = {}


def invalidate_cache() -> None:
    """À appeler après toute écriture sur organizations, domains, project_workspaces ou role_assignments."""
    _ROWS_CACHE.clear()


class WorkspaceService:
    """Lecture du modèle et contrôle d'accès ; écritures par l'identité de l'App (tables de configuration)."""

    def __init__(self, data: Any, table: Callable[[str], str]):
        self.data, self.t = data, table

    # -- lecture ----------------------------------------------------------------------------------------------
    def _rows(self, sql: str, params: Mapping | None = None) -> list[dict]:
        """Temps de réponse : les tables de configuration (organisation, domaines, projets, rôles) sont lues à
        chaque message d'agent. Cache court partagé (même requête = même résultat pour tous : ce sont des
        tables de configuration, l'accès est calculé ensuite par utilisateur), vidé à chaque écriture."""
        import copy
        import time
        key = (id(self.data), sql, tuple(sorted((params or {}).items())))   # par source de données
        now = time.monotonic()
        hit = _ROWS_CACHE.get(key)
        if hit is not None and now - hit[0] < ROWS_TTL_S:
            return copy.deepcopy(hit[1])
        try:
            rows = self.data.query(sql, params).get("rows") or []
        except DataNotFound:
            rows = []
        _ROWS_CACHE[key] = (now, rows)
        return copy.deepcopy(rows)

    def tree(self) -> WorkspaceTree:
        org = self._rows(f"SELECT org_id, name, status FROM {self.t('organizations')} ORDER BY created_at")
        o = org[0] if org else {"org_id": "enterprise", "name": "Enterprise", "status": "actif"}
        ent = Workspace(str(o["org_id"]), ENTERPRISE, str(o["name"] or "Enterprise"), None, "", str(o.get("status") or "actif"))
        doms = [Workspace(str(r["domain_id"]), DOMAIN, str(r["name"]), str(r.get("org_id") or ent.workspace_id), "",
                          str(r.get("status") or "actif"), str(r.get("description") or ""))
                for r in self._rows(f"SELECT domain_id, org_id, name, description, status FROM {self.t('domains')}")
                if str(r.get("status") or "actif") != "archive"]
        prj = [Workspace(str(r["project_id"]), PROJECT, str(r["name"]), str(r["domain_id"]), str(r.get("owner") or ""),
                         str(r.get("status") or "actif"), str(r.get("description") or ""))
               for r in self._rows(f"SELECT project_id, domain_id, name, description, owner, status FROM "
                                   f"{self.t('project_workspaces')}") if str(r.get("status") or "actif") != "archive"]
        return WorkspaceTree(ent, sorted(doms, key=lambda w: w.name), sorted(prj, key=lambda w: w.name))

    def assignments(self) -> list[dict]:
        return self._rows(f"SELECT principal_type, principal, role, scope_type, scope_id FROM "
                          f"{self.t('role_assignments')} WHERE status = 'actif'")

    # -- droits -----------------------------------------------------------------------------------------------
    @staticmethod
    def _mine(asg: Iterable[Mapping], email: str, groups: Iterable[str] = ()) -> list[Mapping]:
        email, groups = (email or "").lower(), {g.lower() for g in groups}
        return [a for a in asg if a.get("principal_type") == "all"
                or (a.get("principal_type") == "user" and str(a.get("principal") or "").lower() == email)
                or (a.get("principal_type") == "group" and str(a.get("principal") or "").lower() in groups)]

    def accesses(self, email: str, groups: Iterable[str] = (), tree: WorkspaceTree | None = None,
                 asg: list[Mapping] | None = None) -> list[Access]:
        """Workspaces accessibles à l'utilisateur, avec rôles effectifs (héritage descendant)."""
        tree = tree or self.tree()
        mine = self._mine(asg if asg is not None else self.assignments(), email, groups)

        def roles_on(w: Workspace) -> tuple[set, str]:
            direct, inherited = set(), set()
            for a in mine:
                st, sid = a.get("scope_type"), a.get("scope_id")
                for i, anc in enumerate(tree.chain(w)):
                    hit = (st == "platform" and anc.type == ENTERPRISE) or \
                          (st == "domain" and anc.type == DOMAIN and sid == anc.workspace_id) or \
                          (st == "project" and anc.type == PROJECT and sid == anc.workspace_id)
                    if hit:
                        (direct if i == 0 else inherited).add(a["role"])
            return direct | inherited, ("direct" if direct else "hérité" if inherited else "")

        out: dict[str, Access] = {}
        for w in tree.all():
            roles, via = roles_on(w)
            if w.type == PROJECT and w.owner and w.owner.lower() == (email or "").lower():
                roles, via = roles | {"project_owner"}, via or "propriétaire"
            if roles:
                out[w.key] = Access(w, tuple(sorted(roles)), via)
        for acc in list(out.values()):                     # parents visibles pour le contexte
            for anc in tree.chain(acc.workspace)[1:]:
                out.setdefault(anc.key, Access(anc, (), "parent", read_only=True))
        order = {w.key: i for i, w in enumerate(tree.all())}
        return sorted(out.values(), key=lambda a: order[a.workspace.key])

    def access(self, email: str, key: str, groups: Iterable[str] = ()) -> Access | None:
        return next((a for a in self.accesses(email, groups) if a.workspace.key == key), None)

    def require(self, email: str, key: str, groups: Iterable[str] = ()) -> Access:
        a = self.access(email, key, groups)
        if a is None:
            raise DataPermissionError("Workspace inaccessible : aucun droit pour cet utilisateur.")
        return a

    @staticmethod
    def profile(accesses: Iterable[Access], default: str = "technique") -> str:
        """FB22 : « technique » si un rôle technique est détenu quelque part ; sinon le profil par défaut
        (AI_STUDIO_DEFAULT_PROFILE, « technique » tant que les rôles ne sont pas renseignés pour tous)."""
        if any(set(a.roles) & TECH_ROLES for a in accesses):
            return "technique"
        return "metier" if default == "metier" else "technique"

    # -- création d'un Project (FB26, scénario « Jumeau Argenteuil ») -------------------------------------------
    def create_project(self, email: str, domain_id: str, name: str, description: str = "",
                       groups: Iterable[str] = ()) -> Workspace:
        name = (name or "").strip()
        if not _NAME.match(name):
            raise ProviderConfigError("Nom de Project invalide (3 à 80 caractères, lettres, chiffres, ponctuation simple).")
        tree = self.tree()
        dom = tree.get(f"domain:{domain_id}")
        if dom is None:
            raise ProviderConfigError(f"Domain Workspace inconnu : {domain_id!r}.")
        acc = self.access(email, dom.key, groups)
        if acc is None or acc.read_only or not (set(acc.roles) & CREATE_PROJECT_ROLES):
            raise DataPermissionError("Création refusée : un rôle domain_admin, agent_developer ou platform_admin "
                                      "sur ce domaine est requis.")
        if any(p.parent_id == domain_id and p.name.lower() == name.lower() for p in tree.projects):
            raise ProviderConfigError(f"Un Project « {name} » existe déjà dans ce domaine.")
        pid = "prj_" + uuid.uuid4().hex[:10]
        now = _now()
        invalidate_cache()
        self.data.upsert(self.t("project_workspaces"), [{
            "project_id": pid, "domain_id": domain_id, "name": name, "description": (description or "")[:1000],
            "owner": email, "status": "actif", "created_by": email, "created_at": now, "updated_at": now}],
            keys=["project_id"])
        invalidate_cache()
        return Workspace(pid, PROJECT, name, domain_id, email, "actif", description)

    # -- ressources rattachées et contexte HAKIM (FB25 filtrage, FB27 / W1-W5) -------------------------------
    @staticmethod
    def domain_of(w: Workspace, tree: WorkspaceTree) -> Workspace | None:
        return next((x for x in tree.chain(w) if x.type == DOMAIN), None)

    @classmethod
    def team_visible(cls, team: Mapping, w: Workspace, tree: WorkspaceTree) -> bool:
        """Enterprise : toutes ; Domain / Project : équipes de la filière du domaine et équipes transverses."""
        if w.type == ENTERPRISE:
            return True
        dom = cls.domain_of(w, tree)
        fil = str(team.get("filiere") or "Transverse")
        return dom is not None and fil in (dom.name, "Transverse")

    def context(self, email: str, key: str, teams: Iterable[Mapping] = (), groups: Iterable[str] = ()) -> dict:
        """Contexte chargé par HAKIM pour le Workspace actif (aucune donnée d'un Workspace inaccessible)."""
        tree = self.tree()
        accs = self.accesses(email, groups, tree)
        acc = next((a for a in accs if a.workspace.key == key), None)
        if acc is None:
            acc = next(a for a in accs if not a.read_only) if any(not a.read_only for a in accs) else None
        if acc is None:
            return {"workspace": None, "message": "Aucun Workspace accessible."}
        w = acc.workspace
        vis = [t for t in teams if self.team_visible(t, w, tree)]
        return {"workspace": {"id": w.workspace_id, "type": w.type, "nom": w.name,
                              "chemin": " > ".join(x.name for x in reversed(tree.chain(w))),
                              "roles": list(acc.roles), "acces": acc.via, "lecture_seule": acc.read_only},
                "equipes": [{"nom": t.get("name"), "filiere": t.get("filiere") or "Transverse",
                             "statut": t.get("status")} for t in vis][:30],
                "projets": [p.name for p in tree.projects if p.parent_id == w.workspace_id][:30],
                "autres_workspaces": [{"cle": a.workspace.key, "nom": a.workspace.name, "type": a.workspace.type}
                                      for a in accs if a.workspace.key != w.key and not a.read_only][:20],
                "profil": self.profile(accs)}
