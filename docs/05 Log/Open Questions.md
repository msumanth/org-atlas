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

- [ ] Who agrees the placeholder numbers (build cost, run cost, share of hours freed, thresholds)? They can now be edited and signed off on the Assumptions page.
- [x] How do people sign in? Personal links for the pilot. See [[Pilot Readiness]].
- [ ] Who may see the result pages? Administrators only for now. Should respondents see what the system holds about their own work?
- [x] How does a task get into the graph when no log and no written procedure lists it? People add it through the feed. See [[Smarter Feed]].
- [ ] Should approvals become Decision nodes now, or stay as tasks until the pilot needs them?

## Raised by pilot readiness

See [[Pilot Readiness#Not ready yet]].

- [ ] Named administrator accounts or the organization's single sign-on, and when?
- [ ] Should a corrected import be able to keep the answers already collected?
- [ ] How long are answers kept, and how does one person's data get exported or deleted?
- [ ] Should individual answers be stored against a person at all, or only the combined result?

## Raised by the smarter feed

See [[Smarter Feed#Simplified or missing]].

- [ ] Should someone review task names people type before colleagues are asked about them?
- [ ] How is a wrong merge undone, and by whom?
- [ ] Are the ranking points right? They are judgment calls and no real feed has tested them.
- [ ] Is two agreeing colleagues the right bar for dropping a question, or should it scale with team size?

## Raised by the AI layer

See [[AI Layer#Simplified or missing]].

- [ ] Which provider and model, and is sending task and role names to a hosted provider acceptable to the organization, or must it be a local model?
- [ ] Who reviews proposed wording, and do they need a second reviewer for yes-or-no cards?
- [ ] Should requests to the model be logged so there is a record of what left the organization?
- [ ] Should typed task names be screened before they are sent?

## Raised by validation

See [[Validation and Reports#Simplified or missing]].

- [ ] How can the time people give be verified, since the log cannot do it? Sampling with a stopwatch, system timestamps for start and end, or something else?
- [ ] Should a recommendation be held back until its checks hold?
- [ ] Is 30 cases the right minimum for a shadow run, and should it depend on how often the task happens?

## People and data

- [ ] What are respondents told about the purpose of the tool? The first-run notice now exists to carry it ([[Pilot Readiness#The first-run notice]]); the wording is still to be written. See [[Question Feed#What respondents are told]].
- [ ] How are identities from event logs stored, and who can see task-level data about a named person? See [[Seed Data#Handling]].
- [ ] Are there employment, consultation or monitoring rules that apply where the pilot runs? Needs someone qualified to answer.
