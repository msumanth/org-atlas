"""Generate the sample procure-to-pay event log.

Everything here is invented. The output is committed so the sample is the
same for everyone; rerun only if you want to change the shape of the data.

    python seed/generate_sample.py
"""
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

OUT = Path(__file__).parent / "sample" / "event_log.csv"
CASES = 120
REWORK_SHARE = 0.11
# Only some systems record when work on a step began. In the sample the ERP does for these two,
# so they get a measured time; the rest rely on what people say. (low, high) minutes.
STARTED = {"Receive invoice": (2, 7), "Approve payment run": (1, 4)}


def main() -> None:
    rng = random.Random(7)
    took = random.Random(11)  # its own stream, so adding start times leaves every other value as it was
    rows = []
    for i in range(1, CASES + 1):
        case = f"PO-{i:04d}"
        t = datetime(2026, 10, 1, 9, 0) + timedelta(days=rng.randrange(0, 20), minutes=rng.randrange(0, 420))
        buyer = rng.choice(["priya", "dan"])
        ap = rng.choice(["arjun", "chen"])

        rows.append((case, "Raise purchase order", buyer, "ERP", t))
        t += timedelta(hours=rng.randrange(2, 9))
        rows.append((case, "Approve purchase order", "maria", "ERP", t))
        t += timedelta(days=rng.randrange(3, 8), hours=rng.randrange(0, 5))
        rows.append((case, "Receive invoice", ap, "ERP", t))
        t += timedelta(hours=rng.randrange(1, 5))
        rows.append((case, "Match invoice to PO", ap, "ERP", t))
        if rng.random() < REWORK_SHARE:
            t += timedelta(days=1)
            rows.append((case, "Match invoice to PO", ap, "ERP", t))
        t += timedelta(days=rng.randrange(1, 3))
        rows.append((case, "Approve payment run", "olga", "ERP", t))
        t += timedelta(days=1)
        rows.append((case, "Release payment", "sam", "Bank portal", t))

    rows.sort(key=lambda r: r[4])
    with OUT.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "activity", "user", "system", "started_at", "timestamp"])
        for case, activity, user, system, ts in rows:
            started = ""
            if activity in STARTED:
                low, high = STARTED[activity]
                started = (ts - timedelta(seconds=took.randrange(low * 60, high * 60))).isoformat(timespec="seconds")
            w.writerow([case, activity, user, system, started, ts.isoformat(timespec="minutes")])
    print(f"wrote {len(rows)} events for {CASES} cases to {OUT}")


if __name__ == "__main__":
    main()
