---
title: Validation and Reports
tags:
  - org-atlas
  - build
status: built-not-piloted
created: 2026-12-01
---

# Validation and Reports

The fifth phase. Until now three of the five checks in [[Definition of Done]] were fixed text. This phase makes each one either computed or recorded, adds the readable version of the map that the brief called a knowledge base, and makes the 1-3-1 results something you can take away.

## The five checks, and what the system can know about each

The Checks page shows all five for the process. Each task's 1-3-1 page shows the same five for that task.

| # | Check | How it is known |
| --- | --- | --- |
| 1 | Both sides agree on every handoff | Computed from answers. Shows the disagreement rate and lists what is still open |
| 2 | What people say matches the system log | Computed, for volume only (see below) |
| 3 | Someone outside the team can follow one real case | Recorded by an administrator |
| 4 | The automation was run beside the person | Recorded by an administrator |
| 5 | Finance signed off the costs | Recorded on the Assumptions page (see [[Pilot Readiness]]) |

### 2. Answers against the log

The import now keeps each person's own logged volume for each task. A new card asks people roughly how often they do a logged task, in four brackets from "a few times a month" to "many times a day". The card does not show the logged figure. The answer is then held against that person's own log:

- **Match**: the same bracket.
- **A bracket out**: counted as matching, since the brackets are coarse.
- **Well off**: two or more brackets out. Any of these and the check does not hold.

It also shows the log's rework rate beside the share of people who recall a failure, without judging them.

> [!note] Updated
> [[Time Checks]] added three ways to check time. What follows describes this phase as it was built.

> [!warning] Time cannot be checked this way
> An event log records when a step finished, not how long the work took. So the minutes people give, which drive every hours and payback figure, are not reconciled against anything. The volume check says how far answers can be trusted in general; it does not verify the time answers.

No process-mining library is used; the comparison is a few lines of arithmetic.

### 3. Walkthrough

An administrator records who did it, which real case they followed, the steps where they got stuck, and what they could not work out. The check holds only when the latest walkthrough missed no step. Each stuck step shows on that task's page.

### 4. Shadow run

Per task: cases run, cases where the automation's result differed from the person's, and optionally what one mistake costs. The check needs at least 30 cases.

When a cost per mistake is given, **full automation is charged for its mistakes**: runs a month × error rate × cost per mistake comes off its monthly benefit, which lengthens its payback. AI-assist is not charged, on the assumption that the reviewer catches them. This is the error cost that [[Cost Model]] said had to wait for a measured rate.

## The process guide

A page that reads the map as prose: each step in flow order, with who does it, where, how often, what it waits for, where it goes next, whether it needs sign-off or judgment, and how it has gone wrong. A task that starts a chain is placed just before the step it feeds; tasks tied to nothing come last.

This is the knowledge-base output from the [[Original Brief]], and it is what the outsider follows in check 3. It prints, and downloads as Markdown.

## Reports

Three Markdown downloads, for administrators:

| Report | Contents |
| --- | --- |
| One task | The 1-3-1 page: one problem, the three options as a table, one recommendation, the five checks, and the outline if a model drafted one |
| The process | Every task with its score and recommendation, the by-role view, and where the five checks stand |
| The guide | The process guide |

Markdown so they open anywhere and can be dropped into this vault. The task report follows [[1-3-1 Candidate Template]].

## Simplified or missing

- **Time answers are not verified** (above). This is the largest gap between the checks and the numbers.
- **Walkthroughs and shadow runs are typed in.** The system does not run or observe either.
- **Only the latest shadow run per task is kept.**
- **The 30-case minimum and "a bracket out counts" are judgment calls.**
- **A recommendation does not wait for the checks.** The page shows both; nothing blocks a recommendation whose checks do not hold.
- **Reports are a snapshot** with no version or signature.

## Tested

53 automated tests pass against PostgreSQL 16. The 8 new ones cover: the volume brackets; stated volume checked against each person's own log, including someone well off; the disagreement rate; a walkthrough passing only when no step was missed; a shadow run needing enough cases and lengthening full automation's payback; the guide's order; the three downloads and that they are administrator-only; and a new import clearing old walkthroughs and shadow runs.

The Checks page was also driven in a real browser: a walkthrough and a shadow run were recorded, the checks flipped to "Holds", and the task page showed the cost of mistakes.

Not tested: printing, any real walkthrough or shadow run, and the Docker images with these changes.
