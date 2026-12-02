---
title: Risk and Blast Radius
tags:
  - org-atlas
  - analysis
status: draft
created: 2026-12-01
---

# Risk and Blast Radius

What can go wrong if a task is automated, and how far the damage spreads.

## Risk per task: FMEA

Failure mode and effects analysis. For each way the automated task could fail, rate three things and multiply:

| Factor | Question |
| --- | --- |
| Severity | How bad is it when this fails? |
| Occurrence | How often is it likely to fail? |
| Detection | How likely is the failure to go unnoticed? |

Failure modes come from the exception cards in the [[Question Feed#Exception cards]] and from the shadow pilot.

## Blast radius: read from the graph

Blast radius is computed, not estimated. Starting from the task, follow `hands-off-to`, `produces` and `gates` edges in the [[Graph Model]] downstream.

- **Reach:** how many tasks, roles and departments sit downstream.
- **Crossing:** whether the failure leaves the department or reaches a customer, a regulator or money movement.
- **Time to notice:** how many steps before a human or a check would see it.

## Single points of failure

- A task only one person can perform.
- A decision only one role can approve.
- An artifact with one producer and many consumers.

These are flagged whether or not the task is an automation candidate, since removing the one person who holds it is its own risk.

## Reversibility

For each candidate: if the automation is switched off tomorrow, can the work go back to a person? If the role is gone, who still knows how? A candidate that cannot be reversed is held to a stricter bar in [[1-3-1 Candidate Template]].
