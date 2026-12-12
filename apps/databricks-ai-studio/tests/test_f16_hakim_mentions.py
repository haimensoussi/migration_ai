"""F16 / F85 : mentions @agent dans HAKIM et page Chat (liste des agents a la saisie de @)."""
from pathlib import Path

from react_poc.api import hakim_service as HS
from tools import hakim_mesh_tools as HM

ROOT = Path(__file__).resolve().parents[1]
ME = "moi@sncf.fr"
AGENTS = [
    {"agent_id": "r1", "name": "Romane", "handle": "romane", "status": "publie", "owner": "autre@sncf.fr"},
    {"agent_id": "m1", "name": "Margot", "handle": "margot", "status": "brouillon", "owner": ME},
    {"agent_id": "x1", "name": "Xavier", "handle": "xavier", "status": "brouillon", "owner": "autre@sncf.fr"},
    {"agent_id": "z1", "name": "Zoe", "handle": "zoe", "status": "archive", "owner": ME},
]


def test_callable_agents_published_or_mine_never_archived():
    assert [a["agent_id"] for a in HM.callable_agents(AGENTS, ME)] == ["r1", "m1"]


def test_resolve_agent_by_id_name_or_handle_only_if_callable():
    pool = HM.callable_agents(AGENTS, ME)
    assert HM.resolve_agent("r1", pool)["agent_id"] == "r1"
    assert HM.resolve_agent("@margot", pool)["agent_id"] == "m1"
    assert HM.resolve_agent("Romane", pool)["agent_id"] == "r1"
    assert HM.resolve_agent("xavier", pool) is None              # brouillon d'un autre : non sollicitable


def test_business_mentions_feed_hakim_context_system_agents_excluded():
    m = HS.business_mentions("@romane et @margot comparez la régularité", AGENTS, ME)
    assert [a["agent_id"] for a in m["agents_mentionnes"]] == ["r1", "m1"]
    assert "@" not in m["question_sans_mention"]
    assert HS.business_mentions("@architecte propose une cible", AGENTS, ME) is None   # aiguillage système
    assert HS.business_mentions("Bonjour", AGENTS, ME) is None
    u = HS.business_mentions("@xavier bonjour", AGENTS, ME)
    assert u["agents_mentionnes"] == [] and u["inconnues"]


def test_hakim_declares_the_relay_tool_and_its_rule():
    from backend import hakim
    assert "demander_a_agent" in {t.tool_id for t in hakim.TOOLS}
    src = (ROOT / "backend/hakim.py").read_text(encoding="utf-8")
    assert "mentions.agents_mentionnes, appelle demander_a_agent" in src     # consigne du prompt


def test_chat_page_in_menu_and_mention_autocomplete_wired():
    from react_poc.api import navigation as NAV
    ids = [g["id"] for g in NAV.menu([])]
    assert ids[:3] == ["home", "hakim", "chat"]
    app = (ROOT / "react_poc/web/src/App.tsx").read_text(encoding="utf-8")
    assert 'path="/chat"' in app
    web = ROOT / "react_poc/web/src"
    assert "MentionTextarea" in (web / "components/hakim/HakimChat.tsx").read_text(encoding="utf-8")
    assert "MentionTextarea" in (web / "pages/ChatPage.tsx").read_text(encoding="utf-8")
    assert '"chat"' in (web / "components/shell/Sidebar.tsx").read_text(encoding="utf-8")
    comp = (web / "components/common/MentionTextarea.tsx").read_text(encoding="utf-8")
    assert 'api\n      .get<MentionsReply>("mentions")' in comp and "ArrowDown" in comp
