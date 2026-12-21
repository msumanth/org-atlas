"""Every number the analysis assumes rather than measures.

DEFAULTS are placeholders so the system produces output end to end. An
administrator can change them on the Assumptions page; what they save is
stored in the database and used instead. Nothing here has been measured
in a shadow run.
"""
from copy import deepcopy

from sqlalchemy.orm import Session

# --- Editable (Assumptions page) ---------------------------------------------
# share_freed: share of today's hours the option removes.
# build_cost:  one-time, in the same currency as the loaded rates.
# run_cost:    per month, model usage and hosting. Human review time is
#              already inside share_freed (the hours not freed).
DEFAULTS = {
    "options": {
        "full": {"share_freed": 0.9, "build_cost": 24000, "run_cost": 600},
        "assist": {"share_freed": 0.7, "build_cost": 10000, "run_cost": 400},
    },
    "annual_discount_rate": 0.10,
    "score_leave_below": 40,   # below this score: leave as is
    "score_full_from": 80,     # from this score, full automation is considered
    "risk_full_below": 150,    # full automation only under this risk score
    "daily_target": 20,        # cards a person is nudged towards per day
    "working_hours_per_month": 160,  # one full-time person; what stated time is checked against
    "stale_after_days": 180,   # a fact nobody has said or agreed to for this long is flagged as stale
    "currency": "",            # shown beside sign-off limits; the same currency as the loaded rates
}

# --- Fixed for now -----------------------------------------------------------
OPTION_LABELS = {"full": "Fully automate", "assist": "AI-assist with review", "leave": "Leave as is"}
NPV_HORIZONS_MONTHS = (12, 24, 36)

# The answer that makes a task easier to automate, per rubric question. Equal
# weight each. A task needs MIN_RUBRIC_ANSWERS answered before it gets a score.
RUBRIC_GOOD = {
    "structured_inputs": True,
    "explicit_rules": True,
    "needs_judgment": False,
    "sign_off_required": False,
    "error_tolerant": True,
}
MIN_RUBRIC_ANSWERS = 3

# How much measured time it takes before it replaces what people said.
MIN_LOGGED_RUNS = 5     # logged runs with both a start and a finish
MIN_TIMED_SAMPLES = 3   # timings taken with the feed's timer, across everyone

# Risk (FMEA: severity x occurrence x detection, each 1 to 10)
RISK_LOW_BELOW = 60
RISK_MEDIUM_BELOW = 150
OCCURRENCE_UNKNOWN = 5
DETECTION = {True: 3, False: 8, None: 6}  # keyed by the error_tolerant answer
DETECTION_REVIEW_BONUS = 3  # a human reviewing each result catches more
DETECTION_HUMAN = 2  # today, with a person doing the task


def merged(stored: dict | None) -> dict:
    """DEFAULTS with anything stored laid over the top."""
    out = deepcopy(DEFAULTS)
    for key, value in (stored or {}).items():
        if key == "options":
            for option, numbers in value.items():
                if option in out["options"]:
                    out["options"][option].update(numbers)
        elif key in out:
            out[key] = value
    return out


def load(session: Session) -> dict:
    from .settings import get_setting

    return merged(get_setting(session, "assumptions"))


def validate(payload: dict) -> dict:
    """Check a full set of assumptions from the edit page. Raises ValueError listing every problem."""
    problems: list[str] = []

    def number(value, label: str, low: float, high: float) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            problems.append(f"{label} must be a number.")
            return low
        if not low <= value <= high:
            problems.append(f"{label} must be between {low:g} and {high:g}.")
        return value

    out = {"options": {}}
    for key in ("full", "assist"):
        given = (payload.get("options") or {}).get(key) or {}
        name = OPTION_LABELS[key]
        out["options"][key] = {
            "share_freed": number(given.get("share_freed"), f"{name}: share of hours freed", 0, 1),
            "build_cost": number(given.get("build_cost"), f"{name}: build cost", 0, 1e9),
            "run_cost": number(given.get("run_cost"), f"{name}: run cost", 0, 1e9),
        }
    out["annual_discount_rate"] = number(payload.get("annual_discount_rate"), "Discount rate", 0, 1)
    out["score_leave_below"] = number(payload.get("score_leave_below"), "Leave-as-is score", 0, 100)
    out["score_full_from"] = number(payload.get("score_full_from"), "Full-automation score", 0, 100)
    out["risk_full_below"] = number(payload.get("risk_full_below"), "Full-automation risk limit", 1, 1000)
    out["daily_target"] = number(payload.get("daily_target"), "Daily target", 1, 200)
    out["working_hours_per_month"] = number(payload.get("working_hours_per_month", DEFAULTS["working_hours_per_month"]),
                                            "Working hours in a month", 1, 744)
    out["stale_after_days"] = number(payload.get("stale_after_days", DEFAULTS["stale_after_days"]),
                                     "Days until a fact is stale", 1, 3650)
    currency = payload.get("currency", DEFAULTS["currency"])
    if not isinstance(currency, str) or len(currency.strip()) > 8:
        problems.append("The currency label must be text of at most 8 characters.")
        currency = ""
    out["currency"] = currency.strip()
    if not problems and out["score_leave_below"] > out["score_full_from"]:
        problems.append("The leave-as-is score cannot be above the full-automation score.")
    if problems:
        raise ValueError(" ".join(problems))
    return out
