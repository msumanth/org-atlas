"""Reports as Markdown, so they can be read anywhere and dropped into the notes vault."""
from datetime import datetime, timezone


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()  # the same clock as every other date shown


def _cell(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _money(value) -> str:
    return "n/a" if value is None else f"{value:,.0f}"


def _sample_note(process: dict) -> str:
    return "> Sample data: every name and number here is invented.\n\n" if process.get("sample") else ""


def _option_rows(options: dict) -> str:
    order = ["full", "assist", "leave"]
    head = "| | " + " | ".join(_cell(options[k]["label"]) for k in order) + " |\n| --- | --- | --- | --- |\n"

    def row(label, fn) -> str:
        return f"| {label} | " + " | ".join(_cell(fn(options[k])) for k in order) + " |\n"

    def payback(o) -> str:
        if o["key"] == "leave":
            return "n/a"
        if o["hours_freed"] is None:
            return "Unknown"
        return f"{o['payback_months']} months" if o["payback_months"] else "Does not pay back"

    return head + "".join([
        row("Hours freed per month", lambda o: 0 if o["key"] == "leave" else ("Unknown" if o["hours_freed"] is None else o["hours_freed"])),
        row("Build cost", lambda o: _money(o["build_cost"])),
        row("Run cost per month", lambda o: _money(o["run_cost"])),
        row("Cost of its mistakes per month", lambda o: "Not measured" if o["error_cost"] is None else _money(o["error_cost"])),
        row("Payback", payback),
        row("Value over 3 years", lambda o: _money(o["npv"].get("36")) if o["npv"] else "n/a"),
        row("Risk score", lambda o: f"{o['risk']['score']}, {o['risk']['label']}"),
    ])


def _time_sentence(time: dict) -> str | None:
    said = f"people said about {time['stated']:g}" if time["stated"] is not None else "nobody has given an estimate"
    if time["source"] == "log":
        return f"One run takes {time['minutes']:g} minutes, measured from {time['logged_runs']} logged runs; {said}."
    if time["source"] == "timed":
        return f"One run takes {time['minutes']:g} minutes, from {time['timed_samples']} timings people took; {said}."
    if time["source"] == "stated":
        return f"One run takes about {time['minutes']:g} minutes by people's own estimate. Nothing has measured it."
    return None


def task_report(task: dict, process: dict) -> str:
    option = task["recommendation"]["option"]
    title = task["options"][option]["label"] if option else "No recommendation yet"
    facts = [
        f"**{task['role'] or 'Someone'}** does this {task['frequency']} in {task['system'] or 'an unknown system'}.",
        f"It takes {task['hours_per_month']} hours a month." if task["hours_per_month"] is not None else "How long it takes is not known yet.",
    ]
    if _time_sentence(task["time"]):
        facts.append(_time_sentence(task["time"]))
    if task["rework_rate_record"]:
        facts.append(f"The system log shows rework in {round(task['rework_rate_record'] * 100)}% of cases.")
    if task["also_called"]:
        facts.append("Also called: " + ", ".join(task["also_called"]) + ".")

    out = [
        f"# {task['name']}\n",
        f"{process['name']} · {task['department']} · {_today()}\n",
        _sample_note(process),
        "## 1 problem\n",
        " ".join(facts) + "\n",
        f"- Automation score: {task['score'] if task['score'] is not None else 'needs answers'}",
        f"- Loaded rate used: {_money(task['hourly_rate'])} an hour",
        f"- If it fails, it reaches: {', '.join(task['blast_radius']['tasks']) or 'nothing downstream'}\n",
    ]
    out += [f"> Check the time: {note}\n" for note in task["time_conflicts"]]
    out += ["## 3 options\n", _option_rows(task["options"]), "\n## 1 recommendation\n",
            f"**{title}.** {task['recommendation']['reason']}\n", "### Checks before any decision\n",
            "| Check | Where it stands |\n| --- | --- |\n"
            + "".join(f"| {_cell(c['name'])} | {'Done: ' if c['done'] else ''}{_cell(c['status'])} |\n" for c in task["checks"])]

    spec = task.get("spec")
    if spec:
        out += ["\n## Automation outline\n",
                f"> Draft written by a language model ({spec['model']}) on {spec['at'][:10]}. Nobody has reviewed it.\n"]
        if spec["purpose"]:
            out.append(spec["purpose"] + "\n")
        if spec["trigger"]:
            out.append(f"**Starts when:** {spec['trigger']}\n")
        for field, heading in [("inputs", "What it needs"), ("steps", "Steps"), ("human_review", "Where a person checks"),
                               ("failure_handling", "When it goes wrong"), ("shadow_run_measures", "What to measure in a shadow run"),
                               ("open_questions", "Open questions")]:
            if spec[field]:
                out.append(f"### {heading}\n\n" + "".join(f"- {item}\n" for item in spec[field]))
    return "\n".join(out).rstrip() + "\n"


def process_report(data: dict, checks: dict, process: dict) -> str:
    summary = data["summary"]
    out = [
        f"# {process['name']}: automation candidates\n",
        f"{_today()}\n",
        _sample_note(process),
        f"{summary['tasks_worth_automating']} of {summary['tasks_total']} tasks are worth automating, "
        f"freeing {summary['hours_freed']} hours a month. Hours freed are not a saving until the work left over has an owner.\n",
        "## Tasks\n",
        "| Task | Role | Score | Hours a month | Recommended | Payback | Risk | Blast radius |\n| --- | --- | --- | --- | --- | --- | --- | --- |\n",
    ]
    for t in data["tasks"]:
        option = t["recommendation"]["option"]
        chosen = t["options"][option] if option else None
        out[-1] += (f"| {_cell(t['name'])} | {_cell(t['role'])} | {t['score'] if t['score'] is not None else 'needs answers'} | "
                    f"{t['hours_per_month'] if t['hours_per_month'] is not None else 'unknown'} | "
                    f"{chosen['label'] if chosen else 'needs answers'} | "
                    f"{str(chosen['payback_months']) + ' months' if chosen and chosen['payback_months'] else 'n/a'} | "
                    f"{chosen['risk']['label'] if chosen else 'n/a'} | {t['blast_radius']['label']} |\n")

    out.append("\n## By role\n")
    words = {"none": "nothing freed", "counted": "counted as a saving", "not_counted": "not counted: no backup owner for the work left over"}
    for r in data["roles"]:
        left = "; ".join(r["left_over"] + [f"reviewing {n}" for n in r["reviewed"]]) or "nothing"
        out.append(f"- **{r['role']}** ({r['people']} people): {r['hours_freed']} of {r['hours_total']} hours a month freed, "
                   f"{words[r['saving']]}. Left over: {left}.")

    h, rec = checks["handoffs"], checks["reconciliation"]
    rate = "none answered yet" if h["disagreement_rate"] is None else f"{round(h['disagreement_rate'] * 100)}% disputed"
    match = "nobody asked yet" if rec["match_rate"] is None else f"{rec['matching']} of {rec['answers']} stated volumes match the log"
    time, load = checks["time"], checks["workload"]
    timing = (f"Time is measured for {time['measured']} of {time['of']} tasks"
              + (f", and {time['off']} answers are well off it" if time["measured"] else "")
              + f". {load['over']} of {len(load['people'])} people gave times that exceed a working month.")
    last = checks["walkthroughs"][0] if checks["walkthroughs"] else None
    walk = "not done" if not last else (f"followed by {last['walker']} on {last['at'][:10]}"
                                        + (f", stuck at: {', '.join(last['stuck_names'])}" if last["stuck"] else ", no step missed"))
    enough = [s for s in checks["shadow_runs"] if s["enough"]]
    signoff = checks["signoff"]
    out += [
        "\n## Checks\n",
        f"1. **Handoffs:** {h['confirmed']} confirmed by both sides, {h['disputed']} disputed, {h['waiting']} waiting ({rate}).",
        (f"2. **Answers against the log:** {match}. " if rec["has_log"]
         else "2. **Answers against the log:** no event log was imported. ") + timing,
        f"3. **Walkthrough by an outsider:** {walk}.",
        f"4. **Shadow runs:** {len(checks['shadow_runs'])} recorded, {len(enough)} with at least {checks['min_shadow_cases']} cases.",
        f"5. **Finance sign-off:** {'signed off by ' + signoff['name'] + ' on ' + signoff['at'][:10] if signoff else 'waiting'}.",
    ]
    return "\n".join(out).rstrip() + "\n"


def guide_markdown(steps: list[dict], process: dict) -> str:
    out = [f"# {process['name']}: how the work is done\n", f"{_today()}\n", _sample_note(process),
           "Each step, in the order the work flows. Built from system records and from what the people who do the work said.\n"]
    for number, step in enumerate(steps, start=1):
        who = " and ".join(step["roles"]) or "nobody recorded"
        out.append(f"## {number}. {step['name']}\n")
        if step["also_called"]:
            out.append("Also called: " + ", ".join(step["also_called"]) + ".\n")
        lines = [f"- **Who:** {who} ({step['department']})" + (". Only one person can do this." if step["only_one_person"] else ""),
                 f"- **Where:** {step['system'] or 'not recorded'}",
                 f"- **How often:** {step['frequency']}"
                 + (f", about {step['minutes_per_run']:g} minutes each time" if step["minutes_per_run"] else "")]
        note = {"one_side": " (one side says so)", "confirmed": "", "record": ""}
        if step["comes_from"]:
            lines.append("- **Starts when it arrives from:** " + ", ".join(c["task"] + note.get(c["status"], "") for c in step["comes_from"]))
        if step["goes_to"]:
            lines.append("- **Then it goes to:** " + ", ".join(c["task"] + note.get(c["status"], "") for c in step["goes_to"]))
        elif step["ends_here"]:
            lines.append("- **Then:** the work ends here")
        else:
            lines.append("- **Then:** nobody has said where it goes next")
        if step["sign_off_required"]:
            lines.append("- A named person has to sign this off")
        if step["needs_judgment"]:
            lines.append("- It usually needs a judgment call")
        if step["goes_wrong"]:
            lines.append("- **When it has gone wrong:** " + ", ".join(step["goes_wrong"]))
        out.append("\n".join(lines) + "\n")
    return "\n".join(out).rstrip() + "\n"
