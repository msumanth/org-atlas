---
title: Pilot Process
tags:
  - org-atlas
  - pilot
status: not-chosen
created: 2026-12-01
---

# Pilot Process

The architecture covers the whole organization, but the first build is proven on one process that crosses departments, end to end.

> [!todo] Not chosen yet
> The organization and the process are both open. See [[Open Questions]].

## Candidates

| Process | Departments crossed | Why it suits a pilot |
| --- | --- | --- |
| Order-to-cash | Sales, Finance, operations | Mostly runs in systems, so event logs exist for [[Definition of Done]] check 2 |
| Hire-to-onboard | HR, IT, Finance, hiring team | Many handoffs between people, which exercises confirmation cards |

Other processes can be added to this table.

## What makes a good pilot

- crosses at least two departments, so handoffs are tested
- leaves event logs in at least one system, so answers can be reconciled
- runs often enough to observe several full cycles within the pilot
- an error in it is recoverable, so a shadow run is safe

## Once chosen

1. Collect the records listed in [[Seed Data]] for the systems this process touches.
2. Seed the [[Graph Model]].
3. Run the [[Question Feed]] with the people in the process.
4. Work through [[Definition of Done]].
