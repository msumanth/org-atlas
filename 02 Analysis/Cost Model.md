---
title: Cost Model
tags:
  - org-atlas
  - analysis
status: draft
created: 2026-12-01
---

# Cost Model

Whether automating a task pays for itself, and when.

## Per candidate

**Benefit per month**

$$
\text{benefit} = \text{hours freed} \times \text{fully loaded hourly rate}
$$

**Cost**

| Item | Type | Notes |
| --- | --- | --- |
| Build | One-time | Design, integration, testing, shadow pilot |
| Run | Monthly | Model usage, hosting, licences, maintenance |
| Human oversight | Monthly | Review time for the share of cases a person still checks |
| Error cost | Monthly | Expected errors × cost per error, from the shadow pilot's measured rate |

**Reported at 12, 24 and 36 months:** payback period and net present value.

## Rules

- Hours freed come from the graph (frequency × duration), reconciled against event logs where logs exist. See [[Definition of Done]].
- Loaded rate comes from Finance, per role. See [[Seed Data]].
- Hours freed are not headcount. A role is only counted as removable when its residual work has an owner. See [[Automation Scoring#Rolling tasks up to roles]].
- Error cost uses a measured error rate, not an assumed one. Until the shadow pilot runs, it is shown as a range.

## Not yet decided

Discount rate for NPV, and whether one-time costs of reducing a role (severance, knowledge transfer) are included. Tracked in [[Open Questions]].
