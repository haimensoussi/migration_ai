"""V1 L3 : aiguillage A-I, 4 agents système en lecture seule, contrats, cache réseau, panneau HAKIM."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend import hakim, routing
from backend import system_agents as SA
from backend.tool_registry import ToolContext, ToolError
from tools import system_agent_tools as SAT
from tools.hakim_tools import Platform

ROOT = Path(__file__).resolve().parents[1]
WRITE_IDS = {t.tool_id for t in hakim.TOOLS if not t.read_only or t.requires_confirmation}


def test_four_system_agents_read_only_and_resolvable():
    assert [a.handle for a in SA.AGENTS.values()] == ["decouverte", "architecte", "builder", "gouvernance"]
    ids = {t.tool_id for t in hakim.TOOLS}
    for a in SA.AGENTS.values():
        assert set(a.tools) <= ids, a.key                      # aucun outil fantôme
        specs = SA.specs_for(a, hakim.TOOLS)
        assert specs and len(specs) == len(a.tools)
        assert all(s.read_only and not s.requires_confirmation for s in specs)      # I2 : aucun agent n'écrit
        assert not ({s.tool_id for s in specs} & (WRITE_IDS | SA.NO_DELEGATION))
        cfg = SA.config(a, "m", hakim.TOOLS)
        assert cfg.tool_ids == [s.tool_id for s in specs] and "n'écris jamais" in cfg.instructions
    assert SA.find("@Gouvernance").key == "gouvernance" and SA.find("system_builder").key == "builder"
    assert SA.find("inconnu") is None


@pytest.mark.parametrize("demande,parcours", [
    ("Top 5 des régions par nombre de gares", "B"),
    ("Une baisse de fréquentation est détectée à Argenteuil, que faire ?", "C"),
    ("Et si un retard de 10 minutes touchait la gare d'Argenteuil ?", "D"),
    ("Et si la fréquentation augmentait de 20 %, quel effet sur les effectifs d'accueil ?", "D'"),
    ("Créer un agent d'analyse de la ponctualité", "E"),
    ("Ajouter la régularité TER au domaine Gares", "F"),
    ("Je n'ai pas accès à la table des incidents du domaine PTE", "G"),
    ("Faire le bilan de la mission : prévu vs réalisé", "H"),
    ("Créer un projet Jumeau Argenteuil sous Supply Chain", "I"),
    ("Guide-moi pour transformer mon activité avec l'IA", "A"),
])
def test_routing_typical_requests(demande, parcours):
    r = routing.qualify(demande)
    assert r.path == parcours, (demande, r.as_dict())
    assert r.announcement.startswith(f"Parcours {parcours} — ")


def test_routing_rules_r1_to_r5_and_modes():
    b = routing.qualify("Combien de gares par région ?")
    assert (b.simulation, b.validation, b.agents, b.mode, b.intent) == ("non", False, [], "mono", "lecture")   # R1
    d = routing.qualify("Et si on fermait la voie 2 de la gare de Lyon ?")
    assert d.simulation == "proposee" and "jamais imposée" in d.announcement                               # R2
    e = routing.qualify("Créer un outil SQL et le publier")
    assert e.validation and "gouvernance" in e.agents and e.mode == "multi"                                  # R3, I5
    a = routing.qualify("Plan de transformation complet")
    assert a.agents == ["decouverte", "architecte", "builder", "gouvernance"]
    m = routing.qualify("@architecte quelle cible pour le domaine ?")
    assert m.agents[0] == "architecte"                                                                        # I1
    r4 = routing.qualify("Analyse des stocks UDR", transformed_domains=["Supply Chain"],
                         known_domains=["Supply Chain", "UDR"])
    assert "UDR" in r4.suggestion and "parcours F" in r4.suggestion                                           # R4
    assert routing.qualify("Analyse Supply Chain", ["Supply Chain"], ["Supply Chain"]).suggestion == ""


def test_delegation_and_result_contracts():
    c = SA.DelegationContract("Profiler", "Profile la table x", workspace="SNCF Réseau > PTE").render()
    assert c.startswith("Objectif : Profiler") and "Workspace actif : SNCF Réseau > PTE" in c
    assert "aucune écriture" in c and c.endswith("Question : Profile la table x")
    a = SA.AGENTS["decouverte"]
    n = SA.normalize(a, "SYNTHÈSE : Deux tables.\nÉLÉMENTS :\n- t1 : 3 clés\n- t2\nRÉFÉRENCES :\n- cat.s.t1\n"
                        "LIMITES : PTE non lu.", ["explorer_donnees", "explorer_donnees"], 12)
    assert n["synthese"] == "Deux tables." and n["elements"] == ["t1 : 3 clés", "t2"]
    assert n["references"] == ["cat.s.t1"] and n["limites"] == "PTE non lu." and n["ecriture"] is False
    assert n["outils_consultes"] == ["explorer_donnees"]
    free = SA.normalize(a, "Texte libre sans sections.", [])
    assert free["synthese"] == "Texte libre sans sections." and free["elements"] == []


def test_network_cache_ttl():
    c = SA.NetworkCache(ttl=60)
    k = SA.NetworkCache.key("builder", " Quel  outil ? ", "ws")
    assert k == SA.NetworkCache.key("builder", "quel outil ?", "ws") != SA.NetworkCache.key("builder", "quel outil ?", "x")
    assert c.get(k) is None
    c.put(k, {"a": 1})
    assert c.get(k) == {"a": 1} and c.hits == 1
    c.ttl = 0
    assert c.get(k) is None


class FakeRT:
    def __init__(self, text="SYNTHÈSE : ok", pending=None):
        self.text, self.pending, self.calls = text, pending, []

    def run(self, cfg, msgs):
        self.calls.append((cfg, msgs))
        return SimpleNamespace(final_text=self.text, pending=self.pending, latency_ms=5,
                               events=[SimpleNamespace(tool_id="explorer_donnees", status="succes")])


def _ctx(rt, page=None):
    p = Platform(repo=None, teams=None, user="u@sncf.fr", page=page or {}, system_cache=SA.NetworkCache())
    p.system_runner = lambda a: (rt, SA.config(a, "m", hakim.TOOLS))
    return ToolContext(platform=p), p


def test_consult_system_agent_contract_cache_and_limits():
    rt = FakeRT()
    ctx, p = _ctx(rt, {"workspace_actif": {"workspace": {"chemin": "SNCF Réseau > Supply Chain"}}})
    out = SAT.consulter_agent_systeme(ctx, "@decouverte", "Profile la table stocks", objectif="Inventaire")
    assert out["statut"] == "succes" and out["synthese"] == "ok" and out["cache"] is False
    sent = rt.calls[0][1][0]["content"]
    assert "Objectif : Inventaire" in sent and "Workspace actif : SNCF Réseau > Supply Chain" in sent
    assert rt.calls[0][0].agent_id == "system_decouverte"
    again = SAT.consulter_agent_systeme(ctx, "decouverte", "Profile la table stocks", objectif="Inventaire")
    assert again["cache"] is True and len(rt.calls) == 1                     # OPT-15
    for i in range(SA.MAX_CALLS - 1):
        SAT.consulter_agent_systeme(ctx, "builder", f"question {i}")
    with pytest.raises(ToolError, match="Limite"):
        SAT.consulter_agent_systeme(ctx, "builder", "une de trop")          # I3
    with pytest.raises(ToolError, match="inconnu"):
        SAT.consulter_agent_systeme(ctx, "jumeau", "x")


def test_consult_refuses_write_request_and_needs_runner():
    ctx, _ = _ctx(FakeRT(pending={"tool": "creer_agent"}))
    with pytest.raises(ToolError, match="refusée"):
        SAT.consulter_agent_systeme(ctx, "builder", "Crée l'agent")
    p = Platform(repo=None, teams=None, user="u")
    with pytest.raises(ToolError, match="HakimAI"):
        SAT.consulter_agent_systeme(ToolContext(platform=p), "builder", "x")
    r = SAT.aiguiller_demande(ToolContext(platform=p), "Créer un agent et le publier")
    assert r["parcours"] == "E" and r["validation_requise"] and "R5" in r["regle"]


def test_hakim_wiring_panel_and_catalog():
    by = {t.tool_id: t for t in hakim.TOOLS}
    for tid in ("aiguiller_demande", "consulter_agent_systeme"):
        assert by[tid].read_only and not by[tid].requires_confirmation
        assert by[tid].executor == f"tools.system_agent_tools:{tid}"
    assert "aiguiller_demande" in hakim.config("m").tool_ids and "R5" in hakim.config("m").instructions
    v = (ROOT / "views/hakim.py").read_text(encoding="utf-8")
    assert "plat.system_runner = system_runner" in v and 'ctx["aiguillage"]' in v and "hakim_prefill" in v
    assert "hakim_panel.render(pg.title)" in (ROOT / "app.py").read_text(encoding="utf-8")
    assert "Agents système" in (ROOT / "views/agent_catalog.py").read_text(encoding="utf-8")
    panel = (ROOT / "ui/hakim_panel.py").read_text(encoding="utf-8")
    assert "switch_page(\"views/hakim.py\")" in panel and "icon=" not in panel
