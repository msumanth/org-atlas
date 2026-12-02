"""The optional language-model layer, with a stand-in for the model.

No test here talks to a real model. `ai._post` (the one place a request leaves) is replaced,
so these check the request each provider would be sent, how replies are read, and above all
that nothing the model says reaches a respondent or the graph without a person in between.
"""
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import ai, assist, cards
from app.graph import Graph, answers_of
from app.main import app
from app.models import Edge, Person

MATCH = "task:match-invoice-to-po"
SEND = "task:send-approved-po-list"
RAISE, APPROVE_PO = "task:raise-purchase-order", "task:approve-purchase-order"
PEOPLE = ["Arjun", "Chen", "Priya", "Daniel", "Maria", "Olga", "Sam T", "arjun", "chen", "priya"]


class StandIn:
    """Plays the model. `reply` maps a word found in the system prompt to the JSON to answer with."""

    def __init__(self, monkeypatch, provider="anthropic", **replies):
        self.calls, self.replies, self.provider = [], replies, provider
        monkeypatch.setenv("ORG_ATLAS_AI_PROVIDER", provider)
        monkeypatch.setenv("ORG_ATLAS_AI_MODEL", "stand-in-model")
        monkeypatch.setenv("ORG_ATLAS_AI_KEY", "sk-test")
        monkeypatch.setattr(ai, "_post", self.post)

    def post(self, url, headers, payload):
        self.calls.append((url, headers, payload))
        system = payload["system"] if self.provider == "anthropic" else payload["messages"][0]["content"]
        answer = next(v for k, v in self.replies.items() if k in system)
        text = json.dumps(answer(payload) if callable(answer) else answer)
        if self.provider == "anthropic":
            return {"content": [{"type": "thinking", "thinking": "..."}, {"type": "text", "text": text}]}
        return {"choices": [{"message": {"role": "assistant", "content": f"Here you go:\n```json\n{text}\n```"}}]}

    def sent(self) -> str:
        return json.dumps([payload for _, _, payload in self.calls])


def deck(session, pid):
    return cards.deck_for(session, Graph(session), session.get(Person, pid))


def question(session, pid, key):
    return next(c for c in deck(session, pid) if c.key == key).question


# --- the connection ---------------------------------------------------------------

def test_off_unless_configured(monkeypatch):
    for name in ("ORG_ATLAS_AI_PROVIDER", "ORG_ATLAS_AI_MODEL", "ORG_ATLAS_AI_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert ai.config() is None and ai.describe() == {"configured": False, "problem": None}
    with pytest.raises(ai.AIUnavailable, match="No language model is configured"):
        ai.complete("s", "u")

    monkeypatch.setenv("ORG_ATLAS_AI_PROVIDER", "anthropic")
    assert "ORG_ATLAS_AI_MODEL" in ai.describe()["problem"]  # no default model: they change
    monkeypatch.setenv("ORG_ATLAS_AI_MODEL", "some-model")
    assert "ORG_ATLAS_AI_KEY" in ai.describe()["problem"]
    monkeypatch.setenv("ORG_ATLAS_AI_PROVIDER", "skynet")
    assert "anthropic or openai" in ai.describe()["problem"]


def test_what_each_provider_is_sent_and_how_its_reply_is_read(monkeypatch):
    model = StandIn(monkeypatch, "anthropic", **{"sys": {"ok": 1}})
    assert ai.complete_json("sys prompt", {"q": 1}) == {"ok": 1}
    url, headers, payload = model.calls[0]
    assert url == "https://api.anthropic.com/v1/messages"
    assert headers["Authorization"] == "Bearer sk-test" and headers["anthropic-version"] == "2026-10-21"
    assert payload == {"model": "stand-in-model", "max_tokens": 3000, "system": "sys prompt",
                       "messages": [{"role": "user", "content": '{"q": 1}'}]}
    assert "sk-test" not in json.dumps(ai.describe())  # the key is never reported back

    model = StandIn(monkeypatch, "openai", **{"sys": {"ok": 2}})
    monkeypatch.setenv("ORG_ATLAS_AI_BASE_URL", "http://localhost:11434/v1/")
    monkeypatch.delenv("ORG_ATLAS_AI_KEY")  # a local server needs none
    assert ai.complete_json("sys prompt", {"q": 1}) == {"ok": 2}  # read out of a fenced block with prose around it
    url, headers, payload = model.calls[0]
    assert url == "http://localhost:11434/v1/chat/completions" and "Authorization" not in headers
    assert payload["messages"] == [{"role": "system", "content": "sys prompt"}, {"role": "user", "content": '{"q": 1}'}]
    assert ai.describe()["sent_to"] == "http://localhost:11434/v1"


def test_a_reply_that_is_not_json_is_an_error_not_a_guess(monkeypatch):
    StandIn(monkeypatch)
    monkeypatch.setattr(ai, "_post", lambda *a: {"content": [{"type": "text", "text": "Sure! I would say yes."}]})
    with pytest.raises(ai.AIUnavailable, match="not the JSON"):
        ai.complete_json("s", {})
    monkeypatch.setattr(ai, "_post", lambda *a: {"content": []})
    with pytest.raises(ai.AIUnavailable, match="returned nothing"):
        ai.complete_json("s", {})


# --- wording ----------------------------------------------------------------------

def reword(payload):
    asked = json.loads(payload["messages"][0]["content"])["cards"]
    out = [{"key": c["key"], "question": "x" * 400 if c["key"].startswith("duration|") else "REWORDED " + c["question"]}
           for c in asked]  # the duration wording is far too long
    out.append({"key": "rubric|task:made-up|explicit_rules", "question": "A card that was never asked about?"})
    return {"items": out}


def check(payload):
    pairs = json.loads(payload["messages"][0]["content"])["pairs"]
    # Say every pair keeps its meaning except the judgment question, which the "model" flipped.
    return {"items": [{"key": p["key"], "same": "needs_judgment" not in p["key"]} for p in pairs]}


def test_proposed_wording_reaches_nobody_until_an_administrator_approves_it(session, monkeypatch):
    model = StandIn(monkeypatch, **{"rewrite": reword, "compare two wordings": check})
    rules, judgment = f"rubric|{MATCH}|explicit_rules", f"rubric|{MATCH}|needs_judgment"
    original = question(session, "arjun", rules)

    counts = assist.propose_wording(session, MATCH)
    assert counts["failed_check"] == 1 and counts["proposed"] >= 6
    stored = {w["key"]: w for w in assist.list_wording(session)}
    assert stored[rules]["status"] == "proposed" and stored[rules]["original"] == original
    assert stored[judgment]["status"] == "failed_check"
    assert "rubric|task:made-up|explicit_rules" not in stored      # a key that was not asked about
    assert f"duration|{MATCH}" not in stored                        # a wording that is too long
    assert question(session, "arjun", rules) == original            # proposed is not live

    assert assist.decide_wording(session, [rules, judgment], "approved") == 1   # the failed check cannot be approved
    assert question(session, "arjun", rules) == "REWORDED " + original
    assert question(session, "chen", rules) == "REWORDED " + original           # one wording, for everyone
    assert not question(session, "arjun", judgment).startswith("REWORDED")
    card = next(c for c in deck(session, "arjun") if c.key == rules)
    assert card.records == "explicit rules on Match invoice to PO"              # what it records is untouched
    cards.apply_answer(session, session.get(Person, "arjun"), rules, True)      # and it still answers the same card
    assert Graph(session).nodes[MATCH].props["explicit_rules"] is True

    assist.decide_wording(session, [rules], "rejected")
    assert question(session, "chen", rules) == original

    sent = model.sent()
    assert "Match invoice to PO" in sent and "AP specialist" in sent
    assert not [name for name in PEOPLE if name in sent]  # no person's name or id went to the model


def test_an_approved_wording_stops_applying_if_the_card_underneath_changes(session, monkeypatch):
    StandIn(monkeypatch, **{"rewrite": reword, "compare two wordings": check})
    key = f"exception|{MATCH}"
    assist.propose_wording(session, MATCH)
    assist.decide_wording(session, [key], "approved")
    assert question(session, "arjun", key).startswith("REWORDED")
    stale = {k: {**v, "original": "An older template"} for k, v in assist.get_setting(session, "wording").items()}
    assist.set_setting(session, "wording", stale)
    session.commit()
    assert not question(session, "arjun", key).startswith("REWORDED")


# --- same work --------------------------------------------------------------------

def test_a_suggested_pair_only_makes_people_get_asked(session, monkeypatch):
    cards.apply_answer(session, session.get(Person, "priya"), "missing_task|0", "Email weekly order summary")
    new = "task:email-weekly-order-summary"
    merge = "merge|" + "|".join(sorted((new, SEND)))
    assert merge not in [c.key for c in deck(session, "dan")]  # the names share no words

    model = StandIn(monkeypatch, **{"same piece of work": {"pairs": [
        {"a": new, "b": SEND, "reason": "Both send purchasing information by email each week."},
        {"a": RAISE, "b": APPROVE_PO, "reason": "consecutive steps, should be refused"},
        {"a": new, "b": "task:does-not-exist", "reason": "unknown id"},
        {"a": SEND, "b": new, "reason": "the first pair again"},
    ]}})
    assert assist.suggest_pairs(session) == 1
    assert session.scalars(select(Edge).where(Edge.type == "same_as")).all() == []  # nothing merged by the model
    card = next(c for c in deck(session, "dan") if c.key == merge)
    assert card.source == "A language model thought these two might be the same work."
    assert len(Graph(session).tasks()) == 10

    assert [p["state"] for p in assist.list_pairs(session)] == ["Being asked"]
    assert assist.dismiss_pair(session, SEND, new) is True
    assert merge not in [c.key for c in deck(session, "dan")]
    assert not [name for name in PEOPLE if name in model.sent()]


# --- automation spec draft ----------------------------------------------------------

def test_a_spec_draft_is_built_from_graph_facts_and_stored_as_a_draft(session, monkeypatch):
    for pid in ("arjun", "chen"):
        cards.apply_answer(session, session.get(Person, pid), f"duration|{MATCH}", "30")
    model = StandIn(monkeypatch, **{"outline for automating": {
        "purpose": "  Match invoices   to purchase orders. ", "trigger": "An invoice is registered.",
        "inputs": ["Invoice", "Purchase order", 7, {"not": "text"}], "steps": ["a"] * 30,
        "human_review": "should have been a list", "open_questions": ["x" * 900],
    }})
    spec = assist.draft_spec(session, MATCH)
    assert spec["purpose"] == "Match invoices to purchase orders."
    assert spec["inputs"] == ["Invoice", "Purchase order", "7"] and len(spec["steps"]) == 12
    assert spec["human_review"] == [] and len(spec["open_questions"][0]) == 400
    assert spec["model"] == "stand-in-model" and spec["for_option"] is None  # no recommendation yet
    assert assist.spec_for(session, MATCH) == spec

    facts = json.loads(model.calls[0][2]["messages"][0]["content"])
    assert facts["task"] == "Match invoice to PO" and facts["hours_per_month"] == 69.5
    assert facts["work_arrives_from"] == ["Receive invoice"] and facts["work_goes_to"] == ["Approve payment run"]
    assert not [name for name in PEOPLE if name in model.sent()]
    with pytest.raises(KeyError):
        assist.draft_spec(session, "task:nope")


# --- over HTTP ---------------------------------------------------------------------

def test_ai_pages_are_admin_only_and_say_so_when_no_model_is_set(session, monkeypatch):
    monkeypatch.setenv("ORG_ATLAS_ADMIN_TOKEN", "t")
    for name in ("ORG_ATLAS_AI_PROVIDER", "ORG_ATLAS_AI_MODEL", "ORG_ATLAS_AI_KEY"):
        monkeypatch.delenv(name, raising=False)
    anonymous, admin = TestClient(app), TestClient(app)
    admin.post("/api/session/admin", json={"token": "t"})
    assert anonymous.get("/api/admin/ai").status_code == 401
    assert anonymous.post(f"/api/admin/candidates/{MATCH}/spec").status_code == 401

    page = admin.get("/api/admin/ai").json()
    assert page["configured"] is False and len(page["tasks"]) == 9 and page["wording"] == []
    refused = admin.post("/api/admin/ai/wording/propose", json={"task_id": MATCH})
    assert refused.status_code == 503 and "No language model is configured" in refused.json()["detail"]
    assert admin.post("/api/admin/ai/pairs/suggest").status_code == 503
    assert admin.post(f"/api/admin/candidates/{MATCH}/spec").status_code == 503
    assert admin.get(f"/api/candidates/{MATCH}").json()["spec"] is None

    StandIn(monkeypatch, **{"rewrite": reword, "compare two wordings": check,
                            "outline for automating": {"purpose": "p", "steps": ["s"]}})
    assert admin.post("/api/admin/ai/wording/propose", json={"task_id": MATCH}).json()["failed_check"] == 1
    assert admin.post("/api/admin/ai/wording/propose", json={"task_id": "task:nope"}).status_code == 404
    key = f"rubric|{MATCH}|explicit_rules"
    assert admin.post("/api/admin/ai/wording/decide", json={"keys": [key], "decision": "approved"}).json() == {"changed": 1}
    assert admin.post("/api/admin/ai/wording/decide", json={"keys": [key], "decision": "maybe"}).status_code == 422
    assert admin.post(f"/api/admin/candidates/{MATCH}/spec").json()["purpose"] == "p"
    assert admin.get(f"/api/candidates/{MATCH}").json()["spec"]["steps"] == ["s"]
    assert admin.get("/api/admin/ai").json()["model"] == "stand-in-model"
