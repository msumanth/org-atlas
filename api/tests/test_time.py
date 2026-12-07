"""Checking the time people give: start times in the log, the workload check, and the feed's timer."""
import io
import json

import pytest
from fastapi.testclient import TestClient

from app import analysis, cards, report, validation
from app.assumptions import DEFAULTS
from app.graph import Graph, answers_of
from app.main import app
from app.models import Node, Person

from test_pilot import COST, MAPPING, ORG, signed_in

MATCH = "task:match-invoice-to-po"
RECEIVE = "task:receive-invoice"
RAISE = "task:raise-purchase-order"
APPROVE_RUN = "task:approve-payment-run"
SEND = "task:send-approved-po-list"


@pytest.fixture()
def admin(session, monkeypatch):
    monkeypatch.setenv("ORG_ATLAS_ADMIN_TOKEN", "t")
    client = TestClient(app)
    client.post("/api/session/admin", json={"token": "t"})
    return client


def answer(session, pid, key, value, skip=False):
    return cards.apply_answer(session, session.get(Person, pid), key, value, skip)


def deck(session, pid):
    return cards.build_cards(Graph(session), session.get(Person, pid), answers_of(session, pid))


def keys(session, pid):
    return [c.key for c in deck(session, pid)]


def task(session, task_id) -> dict:
    g = Graph(session)
    return analysis.analyse_task(g, g.nodes[task_id])


# --- time measured from the log ------------------------------------------------------------

def test_the_sample_log_times_two_tasks_and_no_others(session):
    props = {n.id: n.props for n in Graph(session).tasks()}
    assert (props[RECEIVE]["logged_minutes"], props[RECEIVE]["logged_minutes_runs"]) == (4.5, 120)
    assert (props[APPROVE_RUN]["logged_minutes"], props[APPROVE_RUN]["logged_minutes_runs"]) == (2.1, 120)
    assert [t for t, p in props.items() if "logged_minutes" in p] == sorted([RECEIVE, APPROVE_RUN], key=list(props).index)


def test_measured_time_replaces_what_people_said_and_says_so(session):
    before = task(session, RECEIVE)
    assert before["time"]["source"] == "log" and before["minutes_per_run"] == 4.5
    assert "how long it takes" not in analysis.missing_inputs(Graph(session).props(RECEIVE))  # known before anyone is asked

    answer(session, "arjun", f"duration|{RECEIVE}", "30")
    after = task(session, RECEIVE)
    assert (after["time"]["minutes"], after["time"]["stated"], after["time"]["logged_runs"]) == (4.5, 30.0, 120)
    assert after["hours_per_month"] == before["hours_per_month"] == round(after["runs_per_month"] * 4.5 / 60, 1)

    # A task the log does not time still rests on what people say, and is labelled that way.
    answer(session, "arjun", f"duration|{MATCH}", "30")
    stated = task(session, MATCH)
    assert (stated["time"]["source"], stated["minutes_per_run"]) == ("stated", 30.0)
    assert "measured from 120 logged runs; people said about 30" in report.task_report(
        {**after, "checks": []}, {"name": "Procure to pay", "sample": True})
    assert "Nothing has measured it" in report.task_report({**stated, "checks": []}, {"name": "Procure to pay", "sample": True})


def test_evidence_needs_enough_behind_it_and_the_log_outranks_timings():
    few = {"minutes_per_run": 10.0, "logged_minutes": 2.0, "logged_minutes_runs": 4}
    assert analysis.time_evidence(few)["source"] == "stated"                 # four logged runs are too few
    two = {"minutes_per_run": 10.0, "timed_samples": {"a": [4.0], "b": [6.0]}}
    assert analysis.time_evidence(two)["source"] == "stated"                 # so are two timings
    three = {"minutes_per_run": 10.0, "timed_samples": {"a": [4.0, 30.0], "b": [6.0]}}
    assert analysis.time_evidence(three) == {
        "minutes": 6.0, "source": "timed", "stated": 10.0, "logged": None, "logged_runs": 0,
        "timed": 6.0, "timed_samples": 3, "timed_people": 2}                 # the middle timing, not the average
    both = {**three, "logged_minutes": 2.0, "logged_minutes_runs": 5}
    assert (analysis.time_evidence(both)["source"], analysis.time_evidence(both)["minutes"]) == ("log", 2.0)
    assert analysis.time_evidence({})["source"] is None


def upload(admin, log: str, mapping: dict):
    files = {"org_chart": ORG, "event_log": log, "loaded_cost": COST}
    return admin.post(
        "/api/admin/import",
        data={"process_name": "Hire to onboard", "mapping": json.dumps({**MAPPING, "event_log": mapping}), "dayfirst": "true"},
        files={kind: (f"{kind}.csv", io.BytesIO(body.encode()), "text/csv") for kind, body in files.items()},
    )


def test_an_import_reads_start_times_and_leaves_out_the_ones_that_cannot_be_right(admin, session):
    mapping = {"case_id": "Case", "activity": "Step", "user": "Who", "timestamp": "Done", "started_at": "Opened", "system": "App"}
    rows = [f"c{i},Post job,e1,0{i}/11/2026 09:00,0{i}/11/2026 09:{minutes:02d},ATS" for i, minutes in enumerate((4, 6, 8, 10, 50), start=1)]
    rows += [
        "c6,Post job,e1,06/11/2026 09:30,06/11/2026 09:00,ATS",        # starts after it finishes
        "c7,Post job,e1,05/11/2026 09:00,07/11/2026 09:00,ATS",        # open for two days: not one sitting
        "c8,Post job,e1,08/11/2026 09:00,08/11/2026 09:00,ATS",        # same stamp twice: no real start recorded
        "c9,Post job,e1,,09/11/2026 09:00,ATS",                        # no start at all
        "c1,Screen candidates,e2,,10/11/2026 10:00,ATS",
    ]
    reply = upload(admin, "Case,Step,Who,Opened,Done,App\n" + "\n".join(rows) + "\n", mapping)
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["summary"]["tasks_with_logged_time"] == 1
    warnings = " ".join(body["warnings"])
    assert "1 rows start after they finish" in warnings and "1 rows took over 12 hours" in warnings

    session.expire_all()
    props = Graph(session).nodes["task:post-job"].props
    assert (props["logged_minutes"], props["logged_minutes_runs"]) == (8.0, 5)   # the middle of 4, 6, 8, 10, 50
    assert props["runs_per_month"] == 9                                            # every row still counts as a run
    assert "logged_minutes" not in Graph(session).nodes["task:screen-candidates"].props

    bad = upload(admin, "Case,Step,Who,Opened,Done,App\nc1,Post job,e1,sometime,01/11/2026 09:00,ATS\n", mapping)
    assert bad.status_code == 422 and "row 2: cannot read the start time “sometime”" in bad.json()["detail"]["errors"][0]
    fields = {f["field"]: f["required"] for f in admin.get("/api/admin/import/fields").json()["event_log"]}
    assert fields["started_at"] is False and fields["timestamp"] is True


# --- stated time against measured time -----------------------------------------------------

def test_time_brackets():
    assert [validation.time_bracket(m) for m in (0.5, 4.9, 5, 14.9, 15, 59, 60, 300)] == [0, 0, 1, 1, 2, 2, 3, 3]


def test_stated_time_is_held_against_measured_time(session):
    rows = lambda: {r["task_id"]: r for r in validation.time_reconciliation(Graph(session))["tasks"]}  # noqa: E731
    assert set(rows()) == {RECEIVE, APPROVE_RUN} and rows()[RECEIVE]["people_answered"] == 0
    assert validation.time_reconciliation(Graph(session))["done"] is True      # nothing contradicted yet

    answer(session, "arjun", f"duration|{RECEIVE}", "3")     # under 5 minutes: the log says 4.5
    answer(session, "olga", f"duration|{APPROVE_RUN}", "10")  # 5 to 15, against 2.1: a bracket out
    row = rows()[RECEIVE]
    assert (row["source"], row["measured_minutes"], row["basis"], row["exact"], row["close"], row["off"]) == (
        "log", 4.5, "120 logged runs", 1, 0, 0)
    assert (rows()[APPROVE_RUN]["close"], rows()[APPROVE_RUN]["off"]) == (1, 0)
    assert validation.time_reconciliation(Graph(session))["done"] is True      # a bracket out still counts

    answer(session, "chen", f"duration|{RECEIVE}", "30")    # 15 to 60 minutes, against 4.5: well off
    overall = validation.time_reconciliation(Graph(session))
    assert (overall["measured"], overall["of"], overall["off"], overall["done"]) == (2, 9, 1, False)
    assert validation.overview(session, Graph(session))["answers_vs_log_done"] is False

    checks = {c["name"]: c for c in validation.task_checks(Graph(session), RECEIVE, None, [], {})}
    status = checks["Answers match the system log"]["status"]
    assert status.endswith("stated time matches the measured 4.5 minutes for 1 of 2")


def test_stated_time_must_fit_in_a_working_month(session, admin):
    load = lambda: validation.workload(Graph(session), DEFAULTS)  # noqa: E731
    assert load()["people"] == [] and load()["done"] is True     # nobody has given a time yet

    answer(session, "arjun", f"duration|{RECEIVE}", "10")
    answer(session, "chen", f"duration|{MATCH}", "30")
    people = {p["person"]: p for p in load()["people"]}
    assert set(people) == {"Arjun S.", "Chen W."} and load()["over"] == 0
    assert (people["Arjun S."]["logged_tasks"], people["Arjun S."]["unanswered"]) == (2, 1)

    # Over an hour for every invoice matched, at dozens a week, is more than a month holds.
    answer(session, "arjun", f"duration|{MATCH}", "90")
    arjun = {p["person"]: p for p in load()["people"]}["Arjun S."]
    runs = Graph(session).nodes[MATCH].props["runs_by_person"]["arjun"]
    assert arjun["stated_hours"] == round((runs * 90 + Graph(session).nodes[RECEIVE].props["runs_by_person"]["arjun"] * 10) / 60, 1)
    assert arjun["over"] is (arjun["stated_hours"] > 160) and load()["people"][0]["person"] in ("Arjun S.", "Chen W.")

    session.commit()
    numbers = admin.get("/api/admin/assumptions").json()["assumptions"]
    assert numbers["working_hours_per_month"] == 160
    assert admin.put("/api/admin/assumptions", json={"assumptions": {**numbers, "working_hours_per_month": 40}}).status_code == 200
    overview = admin.get("/api/validation").json()
    assert overview["workload"]["limit"] == 40 and overview["workload"]["over"] >= 1
    assert overview["workload"]["done"] is False and overview["answers_vs_log_done"] is False
    report_text = admin.get("/api/report.md").text
    assert "Time is measured for 2 of 9 tasks" in report_text and "gave times that exceed a working month" in report_text


# --- the timer card ------------------------------------------------------------------------

def test_a_timing_is_asked_for_only_after_an_estimate_and_never_where_the_log_times_it(session):
    assert not [k for k in keys(session, "dan") if k.startswith("timed|")]       # no estimate to hold it against yet
    answer(session, "dan", f"duration|{RAISE}", "10")
    timer = next(c for c in deck(session, "dan") if c.key == f"timed|{RAISE}|0")
    assert timer.kind == "timer" and timer.question == "Next time you do “Raise purchase order”, time it."
    assert timer.priority == min(c.priority for c in deck(session, "dan"))        # last: it cannot be answered at a desk

    answer(session, "arjun", f"duration|{RECEIVE}", "10")
    assert not [k for k in keys(session, "arjun") if k.startswith("timed|")]      # the log already times this one


def test_a_timing_is_a_number_of_minutes_and_three_per_person_is_enough(session):
    answer(session, "dan", f"duration|{RAISE}", "10")
    first = f"timed|{RAISE}|0"
    for wrong in (True, "10", None):
        with pytest.raises(ValueError):
            answer(session, "dan", first, wrong)
    with pytest.raises(ValueError, match="only a few seconds"):
        answer(session, "dan", first, 0.05)
    with pytest.raises(ValueError, match="over 8 hours"):
        answer(session, "dan", first, 481)

    assert answer(session, "dan", first, 0.5) == "a timed run of Raise purchase order: 30 seconds"
    assert answer(session, "dan", f"timed|{RAISE}|1", 7.26) == "a timed run of Raise purchase order: 7.3 minutes"
    session.expire_all()
    assert session.get(Node, RAISE).props["timed_samples"] == {"dan": [0.5, 7.26]}
    assert task(session, RAISE)["time"]["source"] == "stated"                     # two timings are not yet enough

    answer(session, "dan", f"timed|{RAISE}|2", 9)
    assert not [k for k in keys(session, "dan") if k.startswith(f"timed|{RAISE}")]  # three taken: no fourth
    result = task(session, RAISE)
    assert (result["time"]["source"], result["minutes_per_run"], result["time"]["stated"]) == ("timed", 7.3, 10.0)
    assert result["hours_per_month"] == round(result["runs_per_month"] * 7.3 / 60, 1)

    row = next(r for r in validation.time_reconciliation(Graph(session))["tasks"] if r["task_id"] == RAISE)
    assert (row["source"], row["basis"], row["exact"]) == ("timed", "3 timings from 1 person", 1)


def test_declining_to_time_a_task_ends_the_asking_and_colleagues_pool_their_timings(session):
    for person in ("dan", "priya"):
        answer(session, person, f"duration|{RAISE}", "30")
    answer(session, "dan", f"timed|{RAISE}|0", None, skip=True)
    assert not [k for k in keys(session, "dan") if k.startswith(f"timed|{RAISE}")]
    assert f"timed|{RAISE}|0" in keys(session, "priya")                            # his choice, not hers

    for index, minutes in enumerate((4.0, 5.0, 6.0)):
        answer(session, "priya", f"timed|{RAISE}|{index}", minutes)
    row = next(r for r in validation.time_reconciliation(Graph(session))["tasks"] if r["task_id"] == RAISE)
    assert (row["measured_minutes"], row["people_answered"], row["off"]) == (5.0, 2, 0)  # 30 said, 5 measured: a bracket out


def test_the_feed_lets_a_timing_wait_and_keeps_a_running_clock_in_front(admin, session):
    dan = signed_in(admin, "dan")
    session.expire_all()
    answer(session, "dan", f"duration|{RAISE}", "10")
    session.commit()
    timer = f"timed|{RAISE}|0"

    usual = dan.get("/api/feed/next").json()
    assert usual["card"]["kind"] != "timer" and usual["timers_waiting"] == 0
    # A clock already running on his phone stays in front of everything else until it is stopped.
    running = dan.get("/api/feed/next", params={"timing": timer}).json()
    assert running["card"]["key"] == timer and running["card"]["kind"] == "timer"

    # Only a timer card can be put off: naming any other card changes nothing.
    assert dan.get("/api/feed/next", params={"later": [usual["card"]["key"]]}).json()["card"]["key"] == usual["card"]["key"]

    saved = dan.post("/api/feed/answer", json={"card_key": timer, "value": 6.4})
    assert saved.status_code == 200 and saved.json()["saved"] == "a timed run of Raise purchase order: 6.4 minutes"
    assert dan.post("/api/feed/answer", json={"card_key": f"timed|{RAISE}|1", "value": "6.4"}).status_code == 422

    # Answer everything else; what is left is timings, and putting them off empties the feed.
    session.expire_all()
    person = session.get(Person, "dan")
    while (card := cards.next_card(session, person)[0]) is not None and card.kind != "timer":
        cards.apply_answer(session, person, card.key, None, skip=True)
    left = keys(session, "dan")
    assert left and all(k.startswith("timed|") for k in left)
    waiting = dan.get("/api/feed/next", params={"later": left}).json()
    assert waiting["card"] is None and waiting["timers_waiting"] == len(left)
    assert dan.get("/api/feed/next").json()["card"]["key"] == left[0]              # a new visit shows them again


def test_deleting_a_person_removes_their_timings(admin, session):
    for person in ("dan", "priya"):
        answer(session, person, f"duration|{RAISE}", "10")
        answer(session, person, f"timed|{RAISE}|0", 8.0)
    session.commit()
    assert admin.post("/api/admin/people/dan/forget").status_code == 200
    session.expire_all()
    assert session.get(Node, RAISE).props["timed_samples"] == {"priya": [8.0]}
    exported = admin.get("/api/admin/people/priya/data").json()
    assert (f"timed|{RAISE}|0", 8.0) in [(a["card"], a["answer"]) for a in exported["answers"]]


def test_two_names_for_one_task_share_their_timings(session):
    answer(session, "dan", "missing_task|0", "Send PO list")
    alias = "task:send-po-list"
    first, second = sorted((alias, SEND))
    answer(session, "priya", f"merge|{first}|{second}", True)
    for node_id, minutes in ((alias, [20.0, 22.0]), (SEND, [24.0])):
        node = session.get(Node, node_id)
        node.props = {**node.props, "timed_samples": {"dan" if node_id == alias else "priya": minutes}}
    session.commit()
    evidence = analysis.time_evidence(Graph(session).props(SEND))
    assert (evidence["source"], evidence["minutes"], evidence["timed_samples"], evidence["timed_people"]) == ("timed", 22.0, 3, 2)
