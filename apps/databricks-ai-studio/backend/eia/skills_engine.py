"""EIA Factory L02 — Dynamic Business Skills Engine (SkillLLM déclaratives + SkillCompute existantes).

Pour chaque besoin (capacité d'un employé sur un domaine) : rechercher une Skill existante (registre publié,
Sector Packs), la réutiliser si elle convient, l'adapter si elle est proche, sinon générer une SkillLLM (modèle
en sortie structurée si disponible, sinon brouillon déterministe). Chaque Skill est déclarative : SKILL.md +
config + rules (export YAML sans dépendance), versionnée, « à valider » tant qu'un humain ne l'a pas validée.
Aucune classe ni moteur par métier : les calculs sont des SkillCompute qui référencent des fonctions existantes.
"""
from __future__ import annotations

import importlib
import json
import re
from typing import Any, Callable, Iterable

from backend import business_skills as BS
from backend import sector_packs as SP
from backend.eia import workforce_spec as ws
from backend.eia.contracts import fingerprint

STATUS = ("a_valider", "valide", "retire")
ORIGINS = ("existante", "adaptee", "generee", "deduite")
REUSE_SCORE, ADAPT_SCORE = 0.6, 0.3
_VERSION = re.compile(r"^\d+\.\d+\.\d+$")

# SkillCompute : traitements déterministes existants (aucun nouveau moteur). Chemins vérifiés par check_compute().
SKILL_COMPUTE = {
    "forecast": ("backend.eia.forecast:forecast", "Prévision avec backtest et fiabilité mesurée"),
    "kpi_compare": ("backend.eia.kpi:compare", "Variation d'un KPI entre périodes"),
    "kpi_by_dimension": ("backend.eia.kpi:by_dimension", "Répartition d'un KPI par dimension"),
    "alert_breach": ("backend.eia.alerting:breach", "Dépassement d'un seuil (seuil fourni, jamais inventé)"),
    "staffing_rank": ("backend.eia.staffing:rank_candidates", "Classement de ressources pour une tâche"),
    "profile_query": ("backend.transformation:profile_query", "Profil agrégé d'une table"),
    "excel_workbook": ("tools.excel_tools:build_workbook", "Classeur Excel réel (.xlsx)"),
    "scenario": ("backend.eia.simulation:simulate", "Simulation d'hypothèses saisies sur la prévision (L03)"),
    "scenario_choice": ("backend.eia.simulation:choose", "Choix d'un scénario simulé sous contraintes saisies (L03)"),
}
COMPUTE_BY_CAPABILITY = {"analytics": ["kpi_by_dimension", "profile_query"], "reporting": ["excel_workbook"],
                         "monitoring": ["kpi_compare", "alert_breach"], "prediction": ["forecast"],
                         "optimization": ["staffing_rank", "scenario_choice"], "evaluation": ["kpi_compare"],
                         "simulation": ["scenario", "scenario_choice"]}

SKILL_SCHEMA = {"type": "object", "additionalProperties": False,
                "required": ["nom", "description", "expertise", "instructions", "methodologie", "regles",
                             "contraintes", "criteres_qualite", "livrables"],
                "properties": {k: ({"type": "string"} if k in ("nom", "description", "expertise") else
                                   {"type": "array", "items": {"type": "string"}})
                               for k in ("nom", "description", "expertise", "instructions", "methodologie", "regles",
                                         "contraintes", "criteres_qualite", "livrables")}}


class SkillError(ValueError):
    pass


def resolve_compute(cid: str) -> Callable:
    path = SKILL_COMPUTE[cid][0]
    mod, fn = path.split(":")
    return getattr(importlib.import_module(mod), fn)


def check_compute() -> list[str]:
    errs = []
    for cid in SKILL_COMPUTE:
        try:
            if not callable(resolve_compute(cid)):
                errs.append(f"{cid} : non exécutable")
        except Exception as e:  # noqa: BLE001
            errs.append(f"{cid} : {type(e).__name__}")
    errs += [f"{cap} -> {c} inconnu" for cap, cs in COMPUTE_BY_CAPABILITY.items() for c in cs if c not in SKILL_COMPUTE]
    return errs


def _slug(text: str) -> str:
    t = BS._tok(text)
    return "-".join(sorted(t))[:40] or "skill"


def make_skill(*, nom: str, capacite: str, domaine: str, description: str = "", expertise: str = "",
               instructions: Iterable[str] = (), methodologie: Iterable[str] = (), regles: Iterable[str] = (),
               contraintes: Iterable[str] = (), criteres_qualite: Iterable[str] = (), livrables: Iterable[str] = (),
               outils: Iterable[str] = (), compute: Iterable[str] | None = None, origine: str = "generee",
               parent: str = "", version: str = "1.0.0", auteur: str = "") -> dict:
    cap = ws.capability(capacite)
    sid = f"sk-{capacite}-{_slug(domaine)}"[:60]
    compute = list(COMPUTE_BY_CAPABILITY.get(capacite, []) if compute is None else compute)
    s = {"skill_id": sid, "version": version, "nom": nom[:120], "description": description[:500],
         "skill_md": {"expertise": expertise, "instructions": list(instructions), "methodologie": list(methodologie)},
         "config": {"capacite": capacite, "domaine": domaine, "piliers": list(cap["piliers"]),
                    "outils": list(outils or cap["producteurs"]), "skill_compute": compute,
                    "livrables": list(livrables or cap["livrables"])},
         "rules": {"regles": list(regles), "contraintes": list(contraintes), "criteres_qualite": list(criteres_qualite)},
         "statut": "a_valider", "origine": origine, "parent": parent, "auteur": auteur}
    s["empreinte"] = fingerprint(json.dumps({k: v for k, v in s.items() if k != "auteur"}, sort_keys=True))
    return s


def validate_skill(s: dict, known_tools: Iterable[str] | None = None) -> list[str]:
    errs = []
    for k in ("skill_id", "version", "nom", "skill_md", "config", "rules", "statut", "origine"):
        if k not in s:
            errs.append(f"Champ absent : {k}")
    if errs:
        return errs
    if not _VERSION.match(s["version"]):
        errs.append("version : format x.y.z attendu")
    if s["statut"] not in STATUS or s["origine"] not in ORIGINS:
        errs.append("statut ou origine hors contrat")
    if not (s["skill_md"].get("expertise") or s["skill_md"].get("instructions")):
        errs.append("SKILL.md vide (expertise ou instructions requises)")
    if not s["rules"].get("criteres_qualite"):
        errs.append("rules : au moins un critère de qualité")
    try:
        ws.capability(s["config"].get("capacite", ""))
    except ws.SpecError as e:
        errs.append(str(e))
    errs += [f"SkillCompute inconnue : {c}" for c in s["config"].get("skill_compute") or [] if c not in SKILL_COMPUTE]
    if known_tools is not None:
        errs += [f"Outil inconnu : {t}" for t in s["config"].get("outils") or [] if t not in set(known_tools)]
    if any(callable(v) for part in (s["skill_md"], s["config"], s["rules"]) for v in part.values()):
        errs.append("Aucun code exécutable dans une Skill déclarative")
    if re.search(r"\b(seuil|threshold)\b[^.«]*\d", " ".join(s["rules"].get("regles") or []), re.I) and \
            "à valider" not in " ".join(s["rules"].get("regles") or []):
        errs.append("Un seuil chiffré doit être marqué « à valider »")
    return errs


# ------------------------------------------------------------------ export déclaratif (SKILL.md, config.yaml, rules.yaml)
def _yaml(v: Any, ind: int = 0) -> str:
    pad = "  " * ind
    if isinstance(v, dict):
        out = []
        for k, x in v.items():
            if isinstance(x, (dict, list)) and x:
                out.append(f"{pad}{k}:\n{_yaml(x, ind + 1)}")
            else:
                out.append(f"{pad}{k}: {_scalar(x)}")
        return "\n".join(out)
    if isinstance(v, list):
        return "\n".join(f"{pad}- {_scalar(x)}" if not isinstance(x, (dict, list)) else f"{pad}-\n{_yaml(x, ind + 1)}"
                         for x in v)
    return pad + _scalar(v)


def _scalar(x: Any) -> str:
    if isinstance(x, (list, dict)):
        return "[]" if isinstance(x, list) else "{}"
    if x is None:
        return "null"
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, (int, float)):
        return str(x)
    return json.dumps(str(x), ensure_ascii=False)        # chaîne entre guillemets : YAML valide


def to_files(s: dict) -> dict[str, str]:
    md = s["skill_md"]
    lines = [f"# {s['nom']}", "", s.get("description") or "", "", f"Version {s['version']} — statut {s['statut']} — "
             f"origine {s['origine']}", "", "## Expertise", md.get("expertise") or "À compléter.", "",
             "## Instructions", *[f"- {i}" for i in md.get("instructions") or []], "", "## Méthodologie",
             *[f"{n}. {i}" for n, i in enumerate(md.get("methodologie") or [], 1)]]
    cfg = {"skill_id": s["skill_id"], "version": s["version"], **s["config"]}
    return {"SKILL.md": "\n".join(lines).strip() + "\n", "config.yaml": _yaml(cfg) + "\n", "rules.yaml": _yaml(s["rules"]) + "\n"}


def prompt_block(skills: Iterable[dict]) -> str:
    """Texte injecté dans les instructions de l'employé (org_designer.instructions)."""
    out = []
    for s in skills:
        out += [f"### Skill {s['nom']} ({s['skill_id']}@{s['version']}, {s['statut']})", s["skill_md"].get("expertise") or ""]
        out += [f"- {i}" for i in s["skill_md"].get("instructions") or []]
        out += [f"- Règle : {r}" for r in s["rules"].get("regles") or []]
        out += [f"- Contrainte : {r}" for r in s["rules"].get("contraintes") or []]
        out += [f"- Qualité : {r}" for r in s["rules"].get("criteres_qualite") or []]
        if s["config"].get("skill_compute"):
            out.append("- Calculs déterministes : " + ", ".join(s["config"]["skill_compute"]) +
                       " (ne jamais inventer un résultat de calcul)")
    return "\n".join(x for x in out if x)


# ------------------------------------------------------------------ recherche, réutilisation, adaptation, génération
def catalogue(registered: Iterable[dict] = ()) -> list[dict]:
    """Skills existantes : registre publié (SkillLLM complètes) puis contributions des Sector Packs (à adapter)."""
    out = [dict(s, _source="registre") for s in registered]
    for p in SP.contributions("skills"):
        out.append({"skill_id": p["id"], "nom": p.get("nom", ""), "description": p.get("objectif", ""),
                    "config": {"outils": list(p.get("outils") or []), "capacite": p.get("capacite", "")},
                    "_source": f"pack:{p['pack_id']}"})
    return out


def _need_text(capacite: str, domaine: str, context: dict) -> str:
    c = ws.capability(capacite)
    return " ".join([c["nom"], *c["livrables"], domaine, *[str(x).rsplit(".", 1)[-1] for x in context.get("tables") or []],
                     *map(str, context.get("kpis") or [])])


def search(capacite: str, domaine: str, context: dict, existing: Iterable[dict]) -> list[tuple[float, dict]]:
    need = BS._tok(_need_text(capacite, domaine, context))
    out = []
    for s in existing:
        cap = (s.get("config") or {}).get("capacite")
        if cap and cap != capacite:
            continue
        text = " ".join([s.get("nom", ""), s.get("description", ""), (s.get("config") or {}).get("domaine", "")])
        out.append((BS._score(need, text), s))
    return sorted(out, key=lambda x: -x[0])


def _draft(capacite: str, domaine: str, context: dict) -> dict:
    """Brouillon déterministe (sans modèle) : expertise générique de la capacité appliquée aux données découvertes."""
    c = ws.capability(capacite)
    tables = [str(t).rsplit(".", 1)[-1] for t in context.get("tables") or []]
    return {"nom": f"{c['nom']} — {domaine}", "description": f"{c['nom']} appliquée au domaine {domaine}.",
            "expertise": f"{c['nom']} sur les données du domaine {domaine} ({', '.join(tables[:8]) or 'périmètre découvert'}).",
            "instructions": ["Lire les données à la source avec les droits de l'utilisateur.",
                             f"Produire : {', '.join(c['livrables'])}.",
                             "Citer les tables et la période utilisées."],
            "methodologie": ["Qualifier la demande et le périmètre.", "Réutiliser un livrable valide s'il existe.",
                             "Calculer avec les SkillCompute déclarées.", "Restituer résultat, hypothèses et limites."],
            "regles": ["Aucun seuil ni objectif inventé : à valider par le métier."],
            "contraintes": [c["limite"]] if c.get("limite") else [],
            "criteres_qualite": ["Sources et période citées.", "Hypothèses distinguées des constats."],
            "livrables": list(c["livrables"])}


def _generate(capacite: str, domaine: str, context: dict, llm: Any = None, model: str = "", usage: dict | None = None) -> tuple[dict, str]:
    base = _draft(capacite, domaine, context)
    if llm is None or not model:
        return base, "deduite"
    from backend import llm_calls
    msgs = [{"role": "system", "content": "Tu rédiges une Business Skill déclarative pour un employé IA. Aucun seuil "
                                          "chiffré inventé ; toute règle métier est « à valider ». Réponds en français."},
            {"role": "user", "content": json.dumps({"capacite": ws.capability(capacite), "domaine": domaine,
                                                    "donnees": context, "brouillon": base}, ensure_ascii=False, default=str)}]
    try:
        out = llm_calls.call_structured(llm, model, msgs, SKILL_SCHEMA, name="business_skill", usage=usage)
        return {**base, **{k: out[k] for k in SKILL_SCHEMA["required"] if out.get(k)}}, "generee"
    except Exception:  # noqa: BLE001 - modèle indisponible : brouillon déterministe, tracé par l'origine
        return base, "deduite"


def resolve(capacite: str, domaine: str, context: dict, existing: Iterable[dict] = (), *, llm: Any = None,
            model: str = "", auteur: str = "", usage: dict | None = None) -> tuple[dict, str]:
    """(Skill, décision) avec décision : reutilisee | adaptee | generee | deduite."""
    found = search(capacite, domaine, context, existing)
    if found and found[0][0] >= REUSE_SCORE and found[0][1].get("_source") == "registre":
        s = {k: v for k, v in found[0][1].items() if k != "_source"}
        return s, "reutilisee"
    if found and found[0][0] >= ADAPT_SCORE:
        src = found[0][1]
        d = _draft(capacite, domaine, context)
        s = make_skill(capacite=capacite, domaine=domaine, origine="adaptee", auteur=auteur,
                       parent=f"{src.get('_source')}:{src['skill_id']}",
                       **{**d, "nom": f"{src.get('nom') or d['nom']} — {domaine}"[:120]})
        return s, "adaptee"
    d, origin = _generate(capacite, domaine, context, llm, model, usage)
    return make_skill(capacite=capacite, domaine=domaine, origine="generee" if origin == "generee" else "deduite",
                      auteur=auteur, **d), origin


def test_skill(s: dict, known_tools: Iterable[str]) -> dict:
    """Contrôles déterministes avant affectation (le test comportemental avec le modèle relève de la recette)."""
    checks = [("contrat", not validate_skill(s, known_tools), "; ".join(validate_skill(s, known_tools)))]
    for c in s["config"].get("skill_compute") or []:
        try:
            ok = callable(resolve_compute(c))
        except Exception:  # noqa: BLE001
            ok = False
        checks.append((f"compute:{c}", ok, "" if ok else "introuvable"))
    files = to_files(s)
    checks.append(("fichiers", all(files.values()), ", ".join(files)))
    return {"ok": all(c[1] for c in checks), "controles": [{"controle": n, "ok": o, "detail": d} for n, o, d in checks]}


def equip(spec: dict, existing: Iterable[dict] = (), known_tools: Iterable[str] | None = None, *, llm: Any = None,
          model: str = "", auteur: str = "") -> tuple[dict, list[dict], list[dict]]:
    """Affecte les Skills : une Skill par (capacité, domaine), partagée par tous les employés concernés (Produce Once).

    Renvoie (spec, skills, journal). Les employés reçoivent les références skill_id@version ; missions et livrables
    reçoivent la Skill de leur capacité. Rien n'est validé : toutes les Skills nouvelles sont « à valider ».
    """
    existing = catalogue(existing)
    known = set(known_tools) if known_tools is not None else None
    spec = json.loads(json.dumps(spec, default=str))
    names = {d["cle"]: d.get("nom") or d["cle"] for d in (spec.get("domaine") or {}).get("domaines") or []}
    by_key: dict[tuple[str, str], dict] = {}
    journal = []
    for e in spec["employes"]:
        doms = e["contexte"].get("domaines") or [""]
        main = {ws.MAIN_OUTPUT.get(e["template"], (None,))[0]} - {None}
        caps = [c for c in e["capacites"] if c in main] + [c for c in e["capacites"] if c not in main]
        for cap in caps:
            for dk in doms:
                key = (cap, dk)
                if key not in by_key:
                    s, how = resolve(cap, names.get(dk, dk), e["contexte"], existing, llm=llm, model=model, auteur=auteur)
                    t = test_skill(s, known if known is not None else s["config"]["outils"])
                    by_key[key] = s
                    journal.append({"capacite": cap, "domaine": dk, "skill": f"{s['skill_id']}@{s['version']}",
                                    "decision": how, "test": t["ok"], "controles": t["controles"]})
                ref = f"{by_key[key]['skill_id']}@{by_key[key]['version']}"
                if ref not in e["skills"]:
                    e["skills"].append(ref)
    refs = {(cap, dk): f"{s['skill_id']}@{s['version']}" for (cap, dk), s in by_key.items()}
    for d in spec["livrables"]:
        r = refs.get((d["capacite"], d.get("domaine", "")))
        d["skills"] = [r] if r else []
    for m in spec["missions"]:
        m["skills"] = next((d["skills"] for d in spec["livrables"] if d["id"] == m["sortie"]), [])
    return spec, list({id(s): s for s in by_key.values()}.values()), journal


TRANSITIONS = {"a_valider": ("valide", "retire"), "valide": ("retire",), "retire": ()}


def decide(s: dict, decision: str, by: str, motif: str = "", now: str = "") -> dict:
    """Décision humaine sur une Skill : valide ou retire (transitions contrôlées, décision tracée).

    Le contenu n'est pas modifié : la version reste la même (une modification de contenu crée une nouvelle version).
    Un retrait exige un motif ; une Skill retirée n'est plus injectée ni réutilisée.
    """
    by = str(by or "").strip().lower()
    if not by:
        raise SkillError("Décision sans auteur identifié.")
    if decision not in TRANSITIONS.get(s.get("statut", ""), ()):
        raise SkillError(f"Transition impossible : {s.get('statut')} -> {decision}.")
    if decision == "retire" and not str(motif or "").strip():
        raise SkillError("Motif obligatoire pour retirer une Skill.")
    errs = validate_skill(s) if decision == "valide" else []
    if errs:
        raise SkillError("Skill non conforme, validation refusée : " + " ; ".join(errs))
    hist = list(s.get("decisions") or []) + [{"decision": decision, "par": by, "motif": str(motif or "")[:500],
                                               "le": now, "version": s["version"]}]
    return {**s, "statut": decision, "decisions": hist, "valide_par": by if decision == "valide" else s.get("valide_par", "")}


def apply_to_eia(eia: dict, spec: dict, skills: Iterable[dict]) -> dict:
    """Copie de la conception EIA où chaque agent porte le texte de ses Skills (injecté par org_designer.instructions)."""
    by_ref = {f"{s['skill_id']}@{s['version']}": s for s in skills}
    out = json.loads(json.dumps(eia, default=str))
    for e in spec["employes"]:
        if e["id"] in out.get("agents", {}):
            mine = [by_ref[r] for r in e["skills"] if r in by_ref and by_ref[r].get("statut") != "retire"]
            out["agents"][e["id"]]["skills"] = list(e["skills"])
            out["agents"][e["id"]]["skills_prompt"] = prompt_block(mine)
    return out


class SkillRegistry:
    """Registre versionné des SkillLLM : réutilise ArtifactStore (type « skill », table shared_artifacts)."""

    def __init__(self, store: Any):
        self.store = store

    def publish(self, s: dict, owner: str, workspace_key: str = "", visibility: str = "entreprise") -> dict:
        errs = validate_skill(s)
        if errs:
            raise SkillError("Skill refusée : " + " ; ".join(errs))
        return self.store.share(kind="skill", title=f"{s['nom']} ({s['skill_id']}@{s['version']})", owner=owner,
                                payload=s, workspace_key=workspace_key, visibility=visibility, nature=s["origine"],
                                source_ref=f"{s['skill_id']}@{s['version']}")

    @staticmethod
    def _rank(s: dict) -> tuple:
        return tuple(map(int, s["version"].split("."))), len(s.get("decisions") or [])

    def skills(self, user: str, workspace_keys: Iterable[str] | None = None) -> list[dict]:
        """Dernière version de chaque Skill visible (les versions retirées sont ignorées)."""
        latest: dict[str, dict] = {}
        for r in self.store.list(user, workspace_keys, kind="skill"):
            try:
                s = json.loads(r.get("payload_json") or "{}")
            except ValueError:
                continue
            if not s.get("skill_id"):
                continue
            cur = latest.get(s["skill_id"])      # à version égale, la décision la plus récente (historique le plus long)
            if cur is None or self._rank(s) > self._rank(cur):
                latest[s["skill_id"]] = s
        return [s for s in latest.values() if s.get("statut") != "retire"]   # un retrait masque la version retirée
