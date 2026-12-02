---
title: Definition of Done
tags:
  - org-atlas
  - validation
status: draft
created: 2026-12-01
---

# Definition of Done

The pilot is done when it passes five checks that neither the builder nor the tool can talk their way past.

| # | Check | How | Reported |
| --- | --- | --- | --- |
| 1 | Two-sided agreement | Sender and receiver independently confirm every handoff in the pilot process | Disagreement rate |
| 2 | Log reconciliation | Self-reported volume and time for a sample of tasks compared with system event logs, using process mining (pm4py is an open-source option) | Variance per task |
| 3 | Cold walkthrough | Someone outside the department traces one real transaction end to end using only the knowledge base | Steps where they got stuck |
| 4 | Shadow pilot | The top automation candidate runs in parallel with the human; outputs compared | Measured error rate |
| 5 | Finance sign-off | Finance confirms the inputs to the [[Cost Model]] | Signed off or not |

## Order

Checks 1 to 3 test whether the graph is true. Check 4 tests whether the automation works. Check 5 tests whether the money is real. No headcount conclusion is drawn before check 4 has a measured error rate.

## In the build

All five are on the Checks page. How each is computed or recorded, and what cannot be checked, is in [[Validation and Reports]].

## Status

- [ ] 1 Two-sided agreement
- [ ] 2 Log reconciliation
- [ ] 3 Cold walkthrough
- [ ] 4 Shadow pilot
- [ ] 5 Finance sign-off

None can start until the pilot is chosen: [[Pilot Process]].
