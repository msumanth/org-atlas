"""Every number the analysis assumes rather than measures.

These are placeholders so the first build produces output end to end. None
of them has been agreed with Finance or tested in a shadow run. They are the
open questions in docs/05 Log/Open Questions.md, written as code so they are
easy to find and change.
"""

# --- Automation score -------------------------------------------------------
# The answer that makes a task easier to automate, per rubric question.
# Equal weight each. A task needs at least MIN_RUBRIC_ANSWERS answered
# before it gets a score.
RUBRIC_GOOD = {
    "structured_inputs": True,
    "explicit_rules": True,
    "needs_judgment": False,
    "sign_off_required": False,
    "error_tolerant": True,
}
MIN_RUBRIC_ANSWERS = 3

# --- Options ----------------------------------------------------------------
# share_freed: share of today's hours the option removes.
# build_cost:  one-time, in the same currency as the loaded rates.
# run_cost:    per month, model usage and hosting. Human review time is
#              already inside share_freed (the hours not freed).
OPTIONS = {
    "full": {"label": "Fully automate", "share_freed": 0.9, "build_cost": 24000, "run_cost": 600},
    "assist": {"label": "AI-assist with review", "share_freed": 0.7, "build_cost": 10000, "run_cost": 400},
    "leave": {"label": "Leave as is", "share_freed": 0.0, "build_cost": 0, "run_cost": 0},
}
ANNUAL_DISCOUNT_RATE = 0.10
NPV_HORIZONS_MONTHS = (12, 24, 36)

# --- Recommendation thresholds ----------------------------------------------
SCORE_LEAVE_BELOW = 40
SCORE_FULL_FROM = 80
RISK_FULL_BELOW = 150

# --- Risk (FMEA: severity x occurrence x detection, each 1 to 10) -----------
RISK_LOW_BELOW = 60
RISK_MEDIUM_BELOW = 150
OCCURRENCE_UNKNOWN = 5
DETECTION = {True: 3, False: 8, None: 6}  # keyed by the error_tolerant answer
DETECTION_REVIEW_BONUS = 3  # a human reviewing each result catches more
DETECTION_HUMAN = 2  # today, with a person doing the task

# --- Feed -------------------------------------------------------------------
DAILY_TARGET = 20
