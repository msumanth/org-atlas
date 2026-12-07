"""The definition-of-done checks, the process guide and the Markdown reports."""
import pytest
from fastapi.testclient import TestClient

from app import analysis, cards, validation
from app.graph import Graph, answers_of
from app.main import app
from app.models import Person

SEND = "task:send-approved-po-list"
MATCH = "task:match-invoice-to-po"
RECEIVE = "task:receive-invoice"
QUERY = "task:answer-mismatch-query"


def answer(session, pid, key, value):
    return cards.apply_answer(session, session.get(Person, pid), key, value)


def keys(session, pid):
    return [c.key for c in cards.build_cards(Graph(session), session.get(Person, pid), answers_of(session, pid))]


def checks(session, task_id) -> dict[str, dict]:
    rows = validation.task_checks(Graph(session), task_id, None, validation.walkthroughs(session), validation.shadow_runs(session))
    return {c["name"]: c for c in rows}


@pytest.fixture()
def admin(session, monkeypatch):
    monkeypatch.setenv("ORG_ATLAS_ADMIN_TOKEN", "t")
    client = TestClient(app)
    client.post("/api/session/admin", json={"token": "t"})
    return client


# --- 2. answers against the log ---------------------------------------------------

def test_volume_brackets():
    week = validation.WEEKS_PER_MONTH
    assert [validation.bracket_of(n * week) for n in (0.5, 1, 4.9, 5, 24, 25, 400)] == [0, 1, 1, 2, 2, 3, 3]


def test_stated_volume_is_checked_against_each_persons_own_logged_volume(session):
    logged = Graph(session).nodes[MATCH].props["runs_by_person"]
    assert set(logged) == {"arjun", "chen"} and sum(logged.values()) == 139
    card = f"volume_check|{MATCH}"
    assert card in keys(session, "arjun")
    assert not [k for k in keys(session, "priya") if k.startswith("volume_check|" + MATCH)]  # she is not in that log
    assert not [k for k in keys(session, "priya") if k == f"volume_check|{SEND}"]            # and no log covers this task
    assert checks(session, MATCH)["Answers match the system log"]["status"] == "Nobody asked yet; time not measured"
    assert checks(session, SEND)["Answers match the system log"]["status"] == "Not in any log; time not measured"

    answer(session, "arjun", card, str(validation.bracket_of(logged["arjun"])))   # says what the log says
    row = checks(session, MATCH)["Answers match the system log"]
    assert row == {"name": "Answers match the system log", "status": "Stated volume matches the log for 1 of 1; time not measured", "done": True}

    answer(session, "chen", card, "0")  # "a few times a month", against dozens a week in the log
    row = checks(session, MATCH)["Answers match the system log"]
    assert row["status"] == "Stated volume matches the log for 1 of 2; time not measured" and row["done"] is False
    overall = validation.log_reconciliation(Graph(session))
    assert (overall["answers"], overall["matching"], overall["off"], overall["done"]) == (2, 1, 1, False)
    assert overall["match_rate"] == 0.5


# --- 1. handoffs --------------------------------------------------------------------

def test_handoff_disagreement_rate(session):
    start = validation.handoff_agreement(Graph(session))
    assert (start["from_records"], start["reported"], start["disagreement_rate"], start["done"]) == (5, 0, None, False)

    answer(session, "priya", f"handoff_next|{SEND}", MATCH)
    waiting = validation.handoff_agreement(Graph(session))
    assert (waiting["waiting"], waiting["done"]) == (1, False)
    edge = Graph(session).handoffs_out(SEND)[0].edge
    answer(session, "arjun", f"confirm_handoff|{edge.id}", True)
    assert validation.handoff_agreement(Graph(session))["done"] is True

    answer(session, "dan", f"handoff_next|{QUERY}", MATCH)
    edge = Graph(session).handoffs_out(QUERY)[0].edge
    answer(session, "chen", f"confirm_handoff|{edge.id}", False)
    final = validation.handoff_agreement(Graph(session))
    assert (final["confirmed"], final["disputed"], final["disagreement_rate"], final["done"]) == (1, 1, 0.5, False)
    assert final["open"] == [{"from": "Answer mismatch query", "to": "Match invoice to PO", "status": "disputed"}]


# --- 3. walkthrough -----------------------------------------------------------------

def test_a_walkthrough_passes_only_when_no_step_was_missed(session):
    g = Graph(session)
    for walker, case, stuck in [("", "PO-0007", []), ("Kim", " ", []), ("Kim", "PO-0007", ["task:nope"])]:
        with pytest.raises(ValueError):
            validation.record_walkthrough(session, g, walker, case, stuck, "")
    assert checks(session, MATCH)["Outsider can follow the map"]["status"] == "Not started"

    validation.record_walkthrough(session, g, "Kim from Sales", "PO-0007", [MATCH], "Could not tell which PO an invoice belongs to.")
    assert checks(session, MATCH)["Outsider can follow the map"]["status"].startswith("Got stuck here on ")
    receive = checks(session, RECEIVE)["Outsider can follow the map"]
    assert receive["status"].startswith("Followed by Kim from Sales") and receive["done"] is False  # the walk as a whole failed
    assert validation.overview(session, g)["walkthrough_done"] is False

    validation.record_walkthrough(session, g, "Kim from Sales", "PO-0031", [], "")
    assert checks(session, MATCH)["Outsider can follow the map"]["done"] is True
    seen = validation.overview(session, g)
    assert seen["walkthrough_done"] is True
    assert [w["case"] for w in seen["walkthroughs"]] == ["PO-0031", "PO-0007"]  # newest first
    assert seen["walkthroughs"][1]["stuck_names"] == ["Match invoice to PO"]


# --- 4. shadow run ------------------------------------------------------------------

def describe_match(session):
    for pid in ("arjun", "chen"):
        answer(session, pid, f"duration|{MATCH}", "30")
    for prop, value in [("structured_inputs", True), ("explicit_rules", True), ("needs_judgment", False),
                        ("sign_off_required", False), ("error_tolerant", False)]:
        answer(session, "arjun", f"rubric|{MATCH}|{prop}", value)


def test_a_shadow_run_needs_enough_cases_and_prices_the_mistakes(session):
    describe_match(session)
    g = Graph(session)
    for cases, differences, cost in [(0, 0, None), (10, 11, None), (10, -1, None), (10, 1, -5)]:
        with pytest.raises(ValueError):
            validation.record_shadow_run(session, g, MATCH, cases, differences, cost, "", "")
    with pytest.raises(KeyError):
        validation.record_shadow_run(session, g, "task:nope", 10, 1, None, "", "")
    before = analysis.analyse_task(g, g.nodes[MATCH])["options"]
    assert before["full"]["error_cost"] is None

    validation.record_shadow_run(session, g, MATCH, 10, 1, 25, "", "")
    row = checks(session, MATCH)["Shadow run error rate"]
    assert row["status"] == "10.0% differed over 10 cases (too few: needs 30)" and row["done"] is False

    validation.record_shadow_run(session, g, MATCH, 50, 4, 25, "Two weeks in November", "")
    row = checks(session, MATCH)["Shadow run error rate"]
    assert row == {"name": "Shadow run error rate", "status": "8.0% differed over 50 cases", "done": True}

    after = analysis.analyse_task(g, g.nodes[MATCH], shadows=validation.shadow_runs(session))["options"]
    assert after["full"]["error_cost"] == round(139 * 0.08 * 25)          # runs a month x error rate x cost per error
    assert after["full"]["payback_months"] > before["full"]["payback_months"]   # mistakes make it pay back later
    assert after["full"]["npv"]["36"] < before["full"]["npv"]["36"]
    assert after["assist"] == before["assist"]                              # with review, a person catches them


# --- guide and reports ----------------------------------------------------------------

def test_the_guide_reads_in_flow_order(session):
    answer(session, "priya", f"handoff_next|{SEND}", MATCH)
    answer(session, "arjun", f"exception|{MATCH}", True)
    answer(session, "arjun", f"exception_cause|{MATCH}", "wrong")
    steps = analysis.guide(Graph(session))
    names = [s["name"] for s in steps]
    assert names.index("Raise purchase order") < names.index("Approve purchase order") < names.index("Receive invoice") \
        < names.index("Match invoice to PO") < names.index("Approve payment run") < names.index("Release payment")
    assert names.index("Send approved PO list") == names.index("Match invoice to PO") - 1   # just before the step it feeds
    assert names[-1] == "Reconcile bank statement" and names[-2] == "Answer mismatch query"  # tied to nothing yet
    match = steps[names.index("Match invoice to PO")]
    assert match["roles"] == ["AP specialist"] and match["system"] == "ERP"
    assert {"task": "Send approved PO list", "status": "one_side"} in match["comes_from"]
    assert match["goes_to"] == [{"task": "Approve payment run", "status": "record"}]
    assert match["goes_wrong"] == ["information was wrong"]
    assert steps[names.index("Release payment")]["only_one_person"] is True


def test_reports_download_as_markdown_for_administrators_only(admin, session):
    describe_match(session)
    validation.record_walkthrough(session, Graph(session), "Kim from Sales", "PO-0007", [], "")
    assert TestClient(app).get("/api/report.md").status_code == 401
    assert TestClient(app).get(f"/api/candidates/{MATCH}/report.md").status_code == 401

    one = admin.get(f"/api/candidates/{MATCH}/report.md")
    assert one.status_code == 200 and one.headers["content-type"].startswith("text/markdown")
    assert one.headers["content-disposition"] == 'attachment; filename="procure-to-pay-match-invoice-to-po.md"'
    text = one.text
    for expected in ("# Match invoice to PO", "> Sample data", "## 1 problem", "## 3 options", "## 1 recommendation",
                     "**AI-assist with review.**", "| Payback | 8 months | 4 months | n/a |",
                     "| Outsider can follow the map | Done: Followed by Kim from Sales", "| Cost of its mistakes per month | Not measured |"):
        assert expected in text, expected

    whole = admin.get("/api/report.md").text
    assert "# Procure to pay: automation candidates" in whole
    assert "| Match invoice to PO | AP specialist | 80 | 69.5 | AI-assist with review | 4 months |" in whole
    assert "3. **Walkthrough by an outsider:** followed by Kim from Sales" in whole and "5. **Finance sign-off:** waiting." in whole

    guide = admin.get("/api/guide.md").text
    assert "# Procure to pay: how the work is done" in guide and "- **Then it goes to:** Approve payment run" in guide
    assert "Only one person can do this." in guide
    assert admin.get("/api/guide").json()["steps"][0]["name"]
    assert admin.get("/api/candidates/task:nope/report.md").status_code == 404


def test_validation_over_http_and_a_new_import_clears_old_records(admin, session):
    assert admin.post("/api/admin/walkthroughs", json={"walker": "", "case": "x"}).status_code == 422
    assert admin.post("/api/admin/walkthroughs", json={"walker": "Kim", "case": "PO-1", "stuck": [MATCH]}).status_code == 200
    assert admin.post(f"/api/admin/shadow-runs/{MATCH}", json={"cases": 40, "differences": 2, "cost_per_error": 10}).json()["error_rate"] == 0.05
    assert admin.post("/api/admin/shadow-runs/task:nope", json={"cases": 4, "differences": 0}).status_code == 404
    assert admin.post(f"/api/admin/shadow-runs/{MATCH}", json={"cases": 4, "differences": 9}).status_code == 422
    seen = admin.get("/api/validation").json()
    assert seen["shadow_runs"][0]["task"] == "Match invoice to PO" and seen["shadow_runs"][0]["enough"] is True
    assert seen["walkthroughs"][0]["stuck_names"] == ["Match invoice to PO"] and seen["reconciliation"]["has_log"] is True
    assert admin.get(f"/api/candidates/{MATCH}").json()["shadow_run"]["cases"] == 40
    assert TestClient(app).get("/api/validation").status_code == 401

    admin.post("/api/admin/load-sample")  # a fresh process: the old walkthrough and shadow run are about tasks that are gone
    fresh = admin.get("/api/validation").json()
    assert fresh["walkthroughs"] == [] and fresh["shadow_runs"] == []
