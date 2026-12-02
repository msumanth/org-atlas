---
title: Seed Data
tags:
  - org-atlas
  - design
status: draft
created: 2026-12-01
---

# Seed Data

The records that seed the graph before anyone is asked anything. Questions exist only to confirm what the records suggest and to fill what they cannot show.

Seeding is what makes the swipe format workable: it turns "what do you do?" into "You approve purchase orders in the ERP. Yes or no?"

## Sources

| Source | What it gives the graph | Who has it |
| --- | --- | --- |
| System event logs (ERP, CRM, ticketing, HRIS, Git) with timestamps and user IDs | Tasks, sequence, volume, duration | Each system's admin |
| Access and permission lists | Which roles touch which systems; the real connection map | IT |
| Integration inventory | System-to-system data flows that already exist | IT or engineering |
| Org chart and role descriptions | Role nodes, reporting lines | HR |
| Existing SOPs | Documented task sequences and decisions | Department heads |
| Fully loaded labor cost by role | Input to the [[Cost Model]] | Finance |

## What records cannot show

These are the gaps the [[Question Feed]] is for:

- work done outside systems (email, chat, spreadsheets, hallway approvals)
- why a step exists
- what happens when something goes wrong
- which of two names refer to the same thing

## Handling

Event logs carry user IDs. Before real data is loaded, decide how identities are stored and who can see task-level data about a named person. Tracked in [[Open Questions]].

> [!note]
> No organization's records are stored in this repository. The repository is public and holds only the design.
