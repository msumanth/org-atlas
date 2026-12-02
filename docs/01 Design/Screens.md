---
title: Screens
tags:
  - org-atlas
  - design
status: draft
created: 2026-12-01
---

# Screens

First mockups of what people see. Seven screens in two groups: the feed people answer on a phone, and the views used to read the results on a desktop.

> [!info] Design canvas
> [Org Atlas screens](https://claude.ai/artifact/4hFnFJacpjqAuYWez8bP1k). The canvas is private to its owner until shared, so this link will not open for other readers of the repository.

> [!warning] Sample data
> The mockups use a made-up procure-to-pay process with invented names and numbers. That is to show layout only; the pilot is still open. See [[Pilot Process]].

## Answering: the question feed (phone)

Every card has the same frame: progress for the day at the top, one question in the middle, the answer controls under it, and a line reading "Your answer records" that names the single graph write the answer makes. That line is the rule from [[Question Feed#Each card writes one thing]] made visible.

| Screen | What it shows | Design note it draws on |
| --- | --- | --- |
| Yes or no | A fact the records suggest, with a No / Yes pair and a skip. Clickable on the canvas: each answer moves to the next card type. | [[Question Feed#Card formats]] |
| Pick one | A gap the records cannot fill ("who gets it next?"), four options, one selected. | [[Seed Data#What records cannot show]] |
| Confirm a handoff | What a colleague reported, shown as their statement, and a question asking the other side if it is true. | [[Question Feed#Confirmation cards]] |
| What went wrong | Step 2 of 3 in the follow-up after someone says a task failed: the cause, that specific time. | [[Question Feed#Exception cards]] |

## Reading the results (desktop)

The three screens share a side menu and link to each other.

| Screen | What it shows | Design note it draws on |
| --- | --- | --- |
| Process map | Tasks in department lanes with who does them, where and how often. Flags for work outside any system and for tasks only one person can do. Below, a table of cross-department handoffs marked confirmed, one side only, or disputed. | [[Graph Model]], [[Risk and Blast Radius#Single points of failure]] |
| Automation candidates | Every task with its score, hours a month, recommended option, payback, risk and blast radius. Then a by-role view: hours freed, what work is left over, and who owns it. | [[Automation Scoring]], [[Cost Model]] |
| Candidate: 1-3-1 | One problem, three option cards side by side, one recommendation. Beside the recommendation, the five checks and where each stands. | [[1-3-1 Candidate Template]], [[Definition of Done]] |

## Assumptions in the mockups

- **Phone for answering, desktop for reading results.** The feed's platform is not decided; see [[Open Questions]].
- **Placeholders.** The "My work" and "Me" tabs in the feed and the "Start shadow run" button are drawn but nothing behind them is designed. The built feed leaves them out.
- **Set-up pages are not in the mockups.** People and links, Import records and Assumptions were built directly; see [[Pilot Readiness]].
- **Look.** Off-white ground, near-black text, one blue accent, orange for anything that needs attention. No brand or design system exists yet.

## Not drawn yet

- [ ] What a respondent sees about their own work ("My work")
- [x] First-run screen: what people are told about the purpose of the tool (built, not mocked up; see [[Pilot Readiness]])
- [x] The merge card ("Is *AP file* the same as *invoice batch*?") (built, not mocked up; see [[Smarter Feed]])
- [x] Pairwise card ("Which takes longer?") (built, not mocked up; see [[Smarter Feed]])
- [ ] Shadow run results
