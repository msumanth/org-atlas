---
title: First Build
tags:
  - org-atlas
  - build
status: working-on-sample-data
created: 2026-12-01
---

# First Build

A thin version of the whole loop, running on invented sample data: records seed the graph, the feed asks questions, answers write to the graph, and the result views read from it. How to run it is in the repository `README.md`.

> [!warning] What this is not
> It has not been run in a real organization. Every cost and risk figure comes from placeholder numbers (now editable; see [[Pilot Readiness]]). None of the five checks in [[Definition of Done]] has been run.

## Choices

| Choice | Decision |
| --- | --- |
| Scope | Thin end to end: import, feed, and result views together |
| API | Python, FastAPI |
| Web | React with TypeScript, built with Vite |
| Graph storage | PostgreSQL, two tables (`nodes`, `edges`) with JSON properties |
| Next card | Rules and templates. No language model anywhere |

Recorded in [[Decisions]].

## What each part does

### Seeding from records

`api/app/seed_import.py` reads four files and builds the graph before anyone is asked anything, as [[Seed Data]] describes.

| File | Gives the graph |
| --- | --- |
| `org_chart.csv` | Roles, departments, people, headcount per role |
| `loaded_cost.csv` | Hourly rate per role |
| `event_log.csv` | Tasks, who performs them, which system, runs per month, rework rate, and which task follows which |
| `sop_tasks.csv` | Tasks no system logs, with no handoffs |

A step counts as following another when it does so in at least 20% of cases in the log.

### The feed

`api/app/cards.py`. Rules find a gap in the graph; a template words the card. Eight card types here, and four more added in [[Smarter Feed]]:

| Card | Asked when | Writes |
| --- | --- | --- |
| You do this task | A record says the person's role performs it | `performs` edge status |
| Where does it go next | A task has no outgoing handoff | A `hands_off_to` edge, marked one side only |
| Confirm a handoff | Someone on the other side reported one | That edge becomes confirmed or disputed |
| How long | Always, per person | Minutes per run (averaged across people) |
| How often | The records do not say | Runs per month |
| Did it fail last month | Always, per person | Share of people who recall a failure |
| What caused it | After a yes to the card above | Count per cause |
| Five yes or no questions about the task | Always, per person | One rubric property each |

Two rules from [[Question Feed]] are enforced in code and covered by tests:

- **One write per card.** An answer changes exactly one edge or one node.
- **Only the other side confirms.** The person who reported a handoff, and colleagues in the same role, never get its confirmation card.

The API also refuses any answer to a card the feed would not currently offer that person.

### Analysis

`api/app/analysis.py`, following [[Automation Scoring]], [[Cost Model]], [[Risk and Blast Radius]] and [[1-3-1 Candidate Template]].

- **Score:** share of rubric answers that favour automation, once at least three of five are answered.
- **Hours:** runs per month times minutes per run.
- **Options:** fully automate, AI-assist with review, leave as is; each with hours freed, build and run cost, payback, value over one to three years, and a risk score.
- **Blast radius:** tasks reachable downstream through handoffs that are not disputed.
- **Recommendation:** leave as is when sign-off is required, the score is low, or it does not pay back; fully automate only with a high score, easy-to-spot mistakes and lower risk; otherwise AI-assist.
- **Roles:** hours freed per role. They are not counted as a saving when one person holds the role and work is left over.

### Screens

`web/src/pages`. The four screens follow [[Screens]]: feed, process map, candidates, and the 1-3-1 page. The feed takes taps, swipes and arrow keys.

## Simplified or missing

- ~~**No sign-in.**~~ Added in the next phase; see [[Pilot Readiness]].
- **Approvals are tasks.** The Decision and Artifact node types from [[Graph Model]] exist in the schema but nothing creates them yet.
- ~~**No entity resolution.**~~ Tasks can now be merged; see [[Smarter Feed]].
- ~~**New tasks cannot be discovered through the feed.**~~ People can now add them; see [[Smarter Feed]].
- ~~**Next-card choice is a fixed priority order.**~~ Replaced by a ranking; see [[Smarter Feed#Which card comes next]].
- **Risk is a simple formula** standing in for a real FMEA with people in the room.
- **Two of the five checks are fixed text** ("Not started"). Handoff agreement is computed, Finance sign-off is recorded (see [[Pilot Readiness]]), and log reconciliation shows two numbers side by side without judging them.
- **Error cost is left out of the cost model** until a shadow run measures an error rate.

## Running it

`docker compose up --build` starts three containers: PostgreSQL, the API, and nginx serving the built web app and forwarding `/api` to the API. On first start the API container loads the sample and answers the feed for every sample person except Daniel. Sign in at `/admin` (see [[Pilot Readiness]]). Details and the non-Docker route are in the repository `README.md`.

## Tested

15 automated tests run against PostgreSQL 16 and pass: record import, each feed rule above, the one-write and other-side rules, rejection of cards not on offer, the payback arithmetic, blast radius, role rollup, and one pass through the HTTP API. The four screens were opened in a browser against the running API and looked right. The container start-up step (wait for the database, load the sample only if empty) and a clean install and build of the web app were run outside Docker.

Not tested: the Docker images themselves. The compose file passes Docker's own validation, but the place this was built could not download base images, so `docker compose up --build` has not been run end to end. Also untested: swipe gestures on a real phone, and anything with more than the nine sample tasks.
