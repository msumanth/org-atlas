---
title: Version History
tags:
  - org-atlas
  - log
version: 0.8.0
created: 2026-12-01
---

# Version History

**Current version: 0.8.0** (21 December 2026). Built for a first pilot, not yet piloted.

## How versions are numbered

- **0.x** while nothing has been tried in a real organization. The middle number goes up by one for each build phase.
- **1.0.0** is reserved for the first version that has been through a pilot and passed the five checks in [[Definition of Done]].
- Each version is a tag in the repository (`v0.6.0` and so on), so any of them can be checked out and run.

## Versions

| Version | Phase | What it added | Tests | Notes |
| --- | --- | --- | --- | --- |
| 0.8.0 | Things and sign-offs | What tasks need and produce, who signs off and up to what amount, who answers for a task, a time on every fact | 129 | [[Things and Sign-offs]] |
| 0.7.0 | Time checks | Time measured from the log, a workload check, a timer card in the feed | 76 | [[Time Checks]] |
| 0.6.0 | Pilot hardening | Named administrators, change log, import update, undo a merge, one person's data, HTTPS setup | 63 | [[Pilot Hardening]] |
| 0.5.0 | Validation and reports | The five checks made real, process guide, Markdown reports | 53 | [[Validation and Reports]] |
| 0.4.0 | AI layer | Optional language model for wording, name matching and outlines | 45 | [[AI Layer]] |
| 0.3.0 | Smarter feed | People add tasks, names merge, comparison card, ranked questions | 37 | [[Smarter Feed]] |
| 0.2.0 | Pilot readiness | Personal links, administrator sign-in, CSV import, editable assumptions | 26 | [[Pilot Readiness]] |
| 0.1.0 | First build | Graph, question feed, result views, on sample data, in Docker | 15 | [[First Build]] |
| Before 0.1 | Design | Brief, deepened prompt, design notes, screen mockups | | [[Original Brief]], [[Deepened Prompt]], [[Screens]] |

Versions 0.1.0 to 0.6.0 are dated 1 December 2026, 0.7.0 is dated 7 December and 0.8.0 is dated 21 December; the design notes were started on 27 November.

### 0.8.0 Things and sign-offs

The first half of the design in [[Ontology]]: the facts an agent would need before it could be trusted with a task.

- Cards asking what each task needs before it can start and what it leaves behind. Things are suggested from task names and from the work next door, and settled by the people who do the task.
- Two names for one thing can be agreed to be the same, and separated again by an administrator.
- A Decision beside each task that needs sign-off. Cards ask who signs it off, whether there is a limit, the exact amount, who signs off above it, and whether the next task has to wait for it.
- A card asking which role answers for each task today, confirmed by that role.
- A number card, for the amount.
- Every node and edge carries when it was first said, last changed and last agreed. A fact older than a set number of days is flagged.
- Departments became nodes of their own, beside the text that was already there.
- A task's page lists the new facts, each with how it stands and when it was last said.
- Eighteen competency questions as plain SQL in the tests; the six this phase makes answerable are checked against the sample.

### 0.7.0 Time checks

- The event log import takes an optional start time; where a task has enough runs with both times, its time is measured, not asked.
- A workload check: each person's stated time at their logged volume, against a working month.
- A timer card in the feed: start and stop a clock while doing the task. It can be put off until the task next comes up.
- Hours, payback and recommendations use measured time where there is any, and every figure says what it rests on.
- Check 2 gained a time part and a workload part.

### 0.6.0 Pilot hardening

- The main administrator token became the owner's. The owner gives each other administrator their own token and can remove them.
- Every administrator change is written to a change log: who, what, when. Never a token or link.
- Administrator sign-in pauses for five minutes after ten wrong tokens.
- An import can update in place and keep every answer, link and task people added.
- An administrator can separate two names that were merged by mistake.
- One person's answers can be downloaded or deleted. Deleting also takes their votes out of the map.
- A second Compose file puts the app behind HTTPS with a Caddy proxy.
- Existing databases are brought up to date on start.

### 0.5.0 Validation and reports

- A Checks page showing the five definition-of-done checks, each computed or recorded.
- A card asking people how often they do a logged task, compared with their own logged volume.
- Walkthroughs and shadow runs recorded by an administrator. A shadow run's error rate is charged to full automation.
- A process guide: the map written out as prose, in flow order.
- Three Markdown downloads: one task, the whole process, the guide.

### 0.4.0 AI layer

- Off unless configured. Works with Anthropic, OpenAI-style servers, or a model on your own machine.
- Proposes friendlier card wording, which an administrator approves before anyone sees it.
- Suggests task names that may be the same work, which people then answer.
- Drafts an automation outline on the 1-3-1 page.
- Never sends people's names, links, or who answered what.

### 0.3.0 Smarter feed

- People can add a task no record lists.
- Two names for the same work are merged when every team involved agrees. Nothing is deleted.
- A comparison card for when the times people gave cannot tell two tasks apart.
- The next card is ranked: follow-ups first, then colleagues waiting on an answer, then the rest.
- A question stops being asked once two colleagues agree and nobody disagrees.

### 0.2.0 Pilot readiness

- Each person answers through a personal link. Administrators sign in with a token.
- A notice people must read before their first question.
- Import of real records from CSV with column mapping, all-or-nothing, errors by row.
- Assumptions editable in the app, with a Finance sign-off.
- People and links, Import, and Assumptions pages.

### 0.1.0 First build

- Roles, tasks and systems stored as a graph in PostgreSQL, seeded from invented procure-to-pay records.
- A swipe-style question feed where each answer writes one thing to the graph, and a handoff one person reports becomes a question for the other side.
- Automation score, three options with payback, risk and blast radius for every task, rolled up to roles.
- Process map, automation candidates and the 1-3-1 page.
- Runs with `docker compose up --build`, or without Docker through `scripts/dev.sh`.

### Before 0.1: design

- The original brief and a deepened version of it used as the build prompt.
- Design notes for the graph model, the question feed, seed data, scoring, cost, risk, and the definition of done.
- Seven screen mockups: four feed cards and three result views.

## Where 0.8.0 stands

**Works, on invented sample data:** the whole loop from records to a 1-3-1 recommendation, the feed, sign-in, import, the checks, the reports, and the administration pages. 129 automated tests pass against PostgreSQL 16, and each phase's screens were driven in a real browser.

**Not yet run or verified:**

- Nothing has been used in a real organization or on real records.
- The Docker images were built and run at 0.1.0 and 0.2.0, on the project owner's machine. Versions 0.3.0 to 0.8.0 have not been rebuilt in Docker.
- The HTTPS setup has been checked only as far as Compose combining the two files.
- No real language model has been connected; the AI layer was tested with a stand-in.
- The feed has not been opened on a real phone.
- Time is measured only where the log has start times or people have timed the task. Everything else still rests on estimates. See [[Time Checks]].
- The cards added in 0.8.0 have been answered only by the invented sample. How many a real person will sit through is not known. See [[Things and Sign-offs]].
- The map is not yet exported or served to agents; that is the second half of [[Ontology]].
- Every cost and threshold starts as a placeholder until Finance signs off.

**Open decisions** are in [[Open Questions]]. The ones that block a pilot are which organization, which process, and which records can be obtained.

## Next

No further build phase is planned. The next step is the pilot itself: [[Pilot Process]].
