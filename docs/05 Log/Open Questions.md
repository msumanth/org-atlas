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
- [x] Should approvals become Decision nodes now, or stay as tasks until the pilot needs them? Both: the task stays, and a Decision stands beside it. See [[Things and Sign-offs]].

## Raised by pilot readiness

See [[Pilot Readiness#Not ready yet]].

- [x] Named administrator accounts: each gets their own token. See [[Pilot Hardening]].
- [ ] The organization's single sign-on, and when?
- [x] Should a corrected import be able to keep the answers already collected? Yes, an import can update in place. See [[Pilot Hardening]].
- [x] How does one person's data get exported or deleted? From the People page. See [[Pilot Hardening#One person's data]].
- [ ] How long are answers kept?
- [ ] Should individual answers be stored against a person at all, or only the combined result?

## Raised by the smarter feed

See [[Smarter Feed#Simplified or missing]].

- [ ] Should someone review task names people type before colleagues are asked about them?
- [x] How is a wrong merge undone, and by whom? An administrator separates it on the process map. See [[Pilot Hardening]].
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

- [x] How can the time people give be verified? Start and finish times in the log where it has them, a timer in the feed where it does not, and a workload check on everyone. See [[Time Checks]].
- [ ] Should a recommendation be held back until its checks hold?
- [ ] Is 30 cases the right minimum for a shadow run, and should it depend on how often the task happens?

## Raised by hardening

See [[Pilot Hardening#Simplified or missing]].

- [ ] Who holds the owner token, and who else should be an administrator?
- [ ] Does the change log need to be exported or kept somewhere administrators cannot alter?
- [ ] After an update, who decides what happens to a person or task that has left the records?
- [ ] Who runs backups, how often, and how long are they kept, given that a deleted person's answers remain in older backups?
- [ ] Where will it be hosted, and under what name?

## Raised by time checks

See [[Time Checks#Simplified or missing]].

- [ ] Do the pilot's systems record when a step was started, or only when it finished?
- [ ] Should a recommendation be held back for a task whose time is not measured?
- [ ] Are 5 logged runs and 3 timings enough before measured time replaces what people said?
- [ ] Will people time their own work if asked, and what are they told about why?

## People and data

- [ ] What are respondents told about the purpose of the tool? The first-run notice now exists to carry it ([[Pilot Readiness#The first-run notice]]); the wording is still to be written. See [[Question Feed#What respondents are told]].
- [ ] How are identities from event logs stored, and who can see task-level data about a named person? See [[Seed Data#Handling]].
- [ ] Are there employment, consultation or monitoring rules that apply where the pilot runs? Needs someone qualified to answer.
