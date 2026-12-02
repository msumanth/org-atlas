---
title: Open Questions
tags:
  - org-atlas
  - log
created: 2026-12-01
---

# Open Questions

Things not yet decided. Move an item to [[Decisions]] when it is settled.

## Blocking the pilot

- [ ] Which organization is the pilot run in?
- [ ] Which process is the pilot? Candidates in [[Pilot Process]].
- [ ] Which records from [[Seed Data]] can actually be obtained for it?

## Design

- [ ] Is "1-3-1" correctly read as one problem, three options, one recommendation? See [[1-3-1 Candidate Template]].
- [x] Graph store: PostgreSQL tables for the first build. See [[Decisions]].
- [ ] What is the feed built as in the end: mobile web (what the first build uses), native app, or inside a chat tool people already use? See [[Question Feed]]. The mockups in [[Screens]] assume a phone.
- [ ] Which of the screens listed under [[Screens#Not drawn yet]] are needed before the pilot?
- [ ] Rubric scale and weights for [[Automation Scoring]].
- [ ] Discount rate, and whether costs of reducing a role are included in the [[Cost Model]].

## Raised by the first build

See [[First Build#Simplified or missing]].

- [ ] Who agrees the placeholder numbers in `api/app/assumptions.py` (build cost, run cost, share of hours freed, thresholds)?
- [ ] How do people sign in, and who may see the result views?
- [ ] How does a task get into the graph when no log and no written procedure lists it?
- [ ] Should approvals become Decision nodes now, or stay as tasks until the pilot needs them?

## People and data

- [ ] What are respondents told about the purpose of the tool? See [[Question Feed#What respondents are told]].
- [ ] How are identities from event logs stored, and who can see task-level data about a named person? See [[Seed Data#Handling]].
- [ ] Are there employment, consultation or monitoring rules that apply where the pilot runs? Needs someone qualified to answer.
