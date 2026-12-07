"""Read an uploaded CSV into the rows build_graph expects.

Real exports never use our column names, so each field can be mapped to
whichever column holds it. Every problem found is reported with its row
number; nothing is loaded if any file has an error.
"""
import csv
import io
from datetime import datetime

from dateutil import parser as dateparser

from .seed_import import FREQUENCY_RUNS, ImportProblem

MAX_ERRORS_SHOWN = 15

# kind -> [(field, required)]
FIELDS = {
    "org_chart": [("person_id", True), ("name", False), ("role", True), ("department", True)],
    "loaded_cost": [("role", True), ("hourly_rate", True)],
    # timestamp is when the step was completed. started_at is optional: where the system records
    # when work on the step began, the time between the two measures how long the step takes.
    "event_log": [("case_id", True), ("activity", True), ("user", True), ("timestamp", True),
                  ("started_at", False), ("system", False)],
    "sop_tasks": [("task", True), ("role", True), ("system", False), ("frequency", False)],
}
LABELS = {
    "org_chart": "Org chart",
    "loaded_cost": "Loaded cost",
    "event_log": "Event log",
    "sop_tasks": "Procedures list",
}
UNKNOWN_SYSTEM = "Unknown system"


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _timestamp(value: str, dayfirst: bool) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        parsed = dateparser.parse(value, dayfirst=dayfirst)
    return parsed.replace(tzinfo=None)


def read_csv(data: bytes, kind: str, mapping: dict[str, str] | None = None, dayfirst: bool = False) -> tuple[list[dict], list[str]]:
    """Returns (rows, warnings). Raises ImportProblem with every error found."""
    label = LABELS[kind]
    mapping = {k: v for k, v in (mapping or {}).items() if v}
    reader = csv.DictReader(io.StringIO(_decode(data)))
    header = [h.strip() for h in (reader.fieldnames or [])]
    reader.fieldnames = header

    errors: list[str] = []
    column: dict[str, str | None] = {}
    for field, required in FIELDS[kind]:
        wanted = mapping.get(field, field)
        if wanted in header:
            column[field] = wanted
        elif required:
            errors.append(f"{label}: no column “{wanted}” for {field.replace('_', ' ')}. Columns found: {', '.join(header) or 'none'}.")
        else:
            column[field] = None
    if errors:
        raise ImportProblem(errors)

    rows: list[dict] = []
    warnings: list[str] = []
    seen_ids: set[str] = set()
    odd_frequencies: set[str] = set()
    total_errors = 0

    def problem(line: int, text: str) -> None:
        nonlocal total_errors
        total_errors += 1
        if total_errors <= MAX_ERRORS_SHOWN:
            errors.append(f"{label}, row {line}: {text}")

    for line, raw in enumerate(reader, start=2):
        values = {f: (raw.get(c) or "").strip() if c else "" for f, c in column.items()}
        if not any(values.values()):
            continue  # blank line
        missing = [f for f, required in FIELDS[kind] if required and not values[f]]
        if missing:
            problem(line, "missing " + ", ".join(m.replace("_", " ") for m in missing) + ".")
            continue

        if kind == "org_chart":
            if values["person_id"] in seen_ids:
                problem(line, f"person id “{values['person_id']}” appears more than once.")
                continue
            seen_ids.add(values["person_id"])
            values["name"] = values["name"] or values["person_id"]
        elif kind == "loaded_cost":
            try:
                values["hourly_rate"] = float(values["hourly_rate"].replace(",", "").lstrip("$€£ "))
            except ValueError:
                problem(line, f"hourly rate “{values['hourly_rate']}” is not a number.")
                continue
            if values["hourly_rate"] < 0:
                problem(line, "hourly rate cannot be negative.")
                continue
        elif kind == "event_log":
            try:
                values["timestamp"] = _timestamp(values["timestamp"], dayfirst)
            except (ValueError, OverflowError):
                problem(line, f"cannot read “{values['timestamp']}” as a date and time.")
                continue
            if values["started_at"]:
                try:
                    values["started_at"] = _timestamp(values["started_at"], dayfirst)
                except (ValueError, OverflowError):
                    problem(line, f"cannot read the start time “{values['started_at']}” as a date and time.")
                    continue
            else:
                values["started_at"] = None
            values["system"] = values["system"] or UNKNOWN_SYSTEM
        elif kind == "sop_tasks":
            frequency = values["frequency"].lower()
            if frequency and frequency not in FREQUENCY_RUNS:
                odd_frequencies.add(values["frequency"])
                frequency = ""
            values["frequency"] = frequency
        rows.append(values)

    if total_errors > MAX_ERRORS_SHOWN:
        errors.append(f"{label}: and {total_errors - MAX_ERRORS_SHOWN} more rows with problems.")
    if errors:
        raise ImportProblem(errors)
    if odd_frequencies:
        warnings.append(f"{label}: frequency should be daily, weekly or monthly. Left blank for: "
                        + ", ".join(sorted(odd_frequencies)) + ". The feed will ask instead.")
    return rows, warnings
