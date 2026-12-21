---
title: Ontology
tags:
  - org-atlas
  - design
status: phase-8-built
created: 2026-12-21
---

# Ontology: finish the map and serve it to agents

Status: approved by the project owner on 2026-12-21. Phase 8 (the cards and the new facts) is built as version 0.8.0, see [[Things and Sign-offs]]. Phase 9 (vocabulary and export, checks, the server for agents, the answer test) is not started. Written against version 0.7.0.

## What this is for

Org Atlas can say how work flows. It cannot yet say what an agent must know before it may act: what a task needs, what it produces, who signs it off and up to what amount, who answers for it, and how fresh each fact is. Option A adds those facts through the swipe feed, publishes the whole map in a standard form, checks it with published rules, and lets agents ask it questions. Nothing in option A lets an agent change anything.

It is the first step of the agreed order: A, then a simulated ERP, then agents in shadow mode. The checks built here become the gate an agent must pass before it leaves shadow mode.

![What option A adds to the graph](img/ontology-a1-what-option-a-adds.png)

The grey boxes are in the graph today. The green things, the red sign-off and the purple arrow are new. The example is the end of the sample process.

## Goals

1. The map answers competency questions 13 to 18, so 18 of the 28 instead of 12. All 28 are listed at the end of this document.
2. Every fact carries when it was first said and when it was last agreed.
3. The map can be exported as Turtle in W3C terms (ORG, PROV-O, SKOS) with no person's name in it.
4. A published set of SHACL shapes says, per task, whether the map is complete and whether the task is ready for an agent. The Checks page shows the result.
5. An agent can ask the map over a read-only MCP server and gets the evidence behind each fact with the answer.
6. A measured answer test shows an agent does better with the server than with the raw files.

## Non-goals

- Linking things to tables and columns, keeping the raw event log, runnable rule definitions. That is option B.
- Actions, permissions, triggers, runs, separation-of-duty rules. That is option C.
- Moving the graph out of PostgreSQL.
- Agents writing to the map, even as proposals.
- The state of a thing (an invoice that is received, matched, paid). A thing is one node in A.
- Asking a stale fact again. A flags stale facts and does not re-ask them.
- Changes to how the process map page is drawn.
- A free SPARQL tool for agents.

## Anti-goals

These would make A a failure even if everything above works.

- A person's name or id reaches an export, an agent or a model.
- An agent is given a disputed or one-sided fact as if it were settled.
- The feed gets so long that people stop answering. On the sample no person may be dealt more than 20 new cards, counting every new kind including the typed ones and the confirmations. This is a property a test checks, reached by tuning the suggestion rules. It is not a cap that drops cards at run time.
- Staff are asked what should happen if their work were automated. Cards ask only what is true today.
- Scores, costs or recommendations change as a side effect. Phase 8 must leave every existing figure as it is.
- Text that staff typed is treated by an agent as an instruction.

## Constraints found in the code

- One card writes one thing. The one existing exception is naming something new, which writes the new node and its first edge (`cards.py`, `_write_missing_task`).
- A person has the last word. A model may only suggest, and a suggestion only makes a normal card appear (`assist.py`).
- The feed core uses no language model and must keep working with none configured.
- Only cards in a person's current deck can be answered (`apply_answer`).
- Statuses are `record`, `one_side`, `confirmed`, `disputed`. A handoff is confirmed only when both ends agree.
- Forgetting a person removes their votes from inside the graph and works every affected status out again (`privacy.py`). Each new kind of vote must be covered there.
- An import in update mode keeps collected answers. New nodes and edges that came from answers must survive it.
- Schema changes are idempotent statements in `migrate.py`.
- Tests wipe a database whose name contains "test". 76 tests pass today.
- The project is GPL-3.0. The three new libraries are compatible: rdflib 7.6 (BSD-3-Clause), pySHACL 0.40 (Apache-2.0), the MCP Python SDK 2.4 (MIT, needs Python 3.11 or later; the image uses 3.12). pm4py is AGPL and stays out.
- Design notes in `docs/` are updated in the same change as the code, and decisions go in the decisions log.

## Approaches considered

The owner chose option A out of three directions: A finishes the map and serves it to agents, B connects the map to where the data lives, C lets agents do the work under supervision. The four choices below are about how to build A. Each pick can be changed.

### 1. Where the things come from

| Way | What it costs |
| --- | --- |
| People type the name of each thing a task needs or produces | Slow on a phone, breaks the five-second card, and gives many spellings to merge |
| **Suggest things from what the records already say, and let people swipe yes or no. Typing is the fallback** | Suggestions can be wrong, and a wrong one costs one swipe |
| A model drafts all the things | Needs a model, and puts a model in the core of the feed |

Picked: the second. Suggestions come from the task's own name (the words after the verb, so "Match invoice to PO" suggests "invoice" and "PO"), from what the tasks before and after it already need or produce, and from what colleagues typed. When a model is configured it may add suggestions, on the same terms as today's "same work" suggestions.

### 2. How approvals are modelled

| Way | What it costs |
| --- | --- |
| Turn approval tasks into Decision nodes | The task's time, cost, volume and performer would move or be lost, and every score that reads tasks would change |
| **Keep approvals as tasks and put a Decision beside each task that needs sign-off** | Two nodes for one approval, which needs explaining once |
| Leave sign-off as the yes or no flag it is today | Questions 15 and 16 stay unanswered |

Picked: the second. This settles the open question in the notes ("Should approvals become Decision nodes now?"): the task stays, and the Decision holds who may say yes, up to what limit, and which tasks wait for it.

### 3. Where the checks run

| Way | What it costs |
| --- | --- |
| Checks written only in Python, as today | Nothing that another tool can run, and no standard file to hand to option C as its gate |
| **SHACL shapes check the export. The feed's cards still come from Python rules. A test keeps the two in step** | Two expressions of the same rule, held together by a test |
| SHACL drives the feed at run time | Every "next card" request would export and validate the whole graph |

Picked: the second. The shapes are the published contract. The test that keeps them in step is described under Done checks.

### 4. How agents reach the map

| Way | What it costs |
| --- | --- |
| **An MCP server inside Org Atlas that reads the tables, with a few fixed tools** | The tools must be designed and kept |
| A SPARQL endpoint over the export | Agents write queries, answers are harder to keep free of people, and it adds a second store |
| Publish into Unity Ontology and use its MCP server | Its import kept the names and dropped every task fact and handoff when I ran it |

Picked: the first.

## The design

### New in the graph

| New | What it is | How it gets there |
| --- | --- | --- |
| Artifact node, called a "thing" on screen | Something a task needs or produces | A card answer |
| `requires` edge, Task to Artifact | The task cannot start without it | Votes on a card |
| `produces` edge, Task to Artifact | The task creates or changes it | Votes on a card |
| `same_as` edge between two Artifacts | Two names for one thing | Votes, with today's merge logic |
| Decision node | The sign-off on one task | Made by the system for each task whose "sign-off required" answer is settled as yes. If that flips to no, the Decision and its edges are kept but switched off, so they leave the export, the checks and the tools, and come back with their answers if it flips again |
| `gates` edge, Decision to Task | The task waits for that sign-off | One from the Decision to its own task, written with it. More from votes of the people who do the next task |
| `approves` edge, Role to Decision | This role may say yes | A card, confirmed by the role named. Holds `up_to` when there is a limit |
| `accountable_for` edge, Role to Task (new edge type) | This role answers for the task when it goes wrong | A card, confirmed by the role named |
| Unit node (new node type) and `part_of` edge, Role to Unit | Department as a node | The importer, from the org chart. The `department` text stays where it is, so nothing that reads it changes |
| Time columns on nodes and edges | First said, last changed, last agreed | Set on every write |

On the sample this gives three Decisions: one each for Approve purchase order, Approve payment run and Release payment. A task can have its own sign-off and also wait for another task's. Release payment does both, and the tools report the two separately. The diagram above shows one of the three to stay readable.

A thing that crosses a handoff is not a separate fact. It is any thing the first task produces and the next task requires, so each side confirms its own half, as with handoffs today.

### New cards

| Card | Kind | Asked of | Writes |
| --- | --- | --- | --- |
| "Do you need the *invoice* before you can start *Match invoice to PO*?" | Yes or no | People who do the task | A vote on a `requires` edge |
| "When *Match invoice to PO* is done, is there a new or changed *invoice*?" | Yes or no | People who do the task | A vote on a `produces` edge |
| "Name one thing you need for *X*" and "Name one thing *X* produces" | Short text, can be skipped | People who do the task, once each, and only when every suggestion for that task and direction has been answered and none was confirmed | A new thing and its first edge |
| "Is *AP file* the same thing as *invoice batch*?" | Yes or no | People whose tasks touch either | A vote on `same_as` |
| "Who signs off *Release payment*?" | Pick a role | People who do the task | An `approves` edge, one-sided |
| "You sign off *Release payment*. Yes or no?" | Yes or no | People in the role named | Confirms or disputes it |
| "Is there an amount above which you may not sign off *X*?" | Yes or no | The approving role | `has_limit` on that edge |
| "What is that amount?" | A number | The approving role, only after a yes | `up_to` on that edge |
| "Who signs off above it?" | Pick a role | The approving role, only after a yes | A second `approves` edge |
| "Does *Release payment* have to wait until *Approve payment run* is signed off?" | Yes or no | People who do the next task | A vote on a `gates` edge |
| "Who answers for *Match invoice to PO* if it goes wrong?" | Pick a role | People who do the task | An `accountable_for` edge, one-sided |
| "You answer for *Match invoice to PO*. Yes or no?" | Yes or no | People in the role named | Confirms or disputes it |

Rules that apply to all of them:

- When a fact counts as agreed. A `requires`, `produces` or `gates` edge is `one_side` after the first yes, `confirmed` when two people have said yes and nobody has said no, or when the only person who does the task has said yes, and `disputed` when answers differ. An `approves` or `accountable_for` edge is `confirmed` when someone in the named role says yes. If the person who named the role holds it, their answer is that yes.
- A suggestion that everyone declines leaves no edge. The declines are kept so it is not asked again.
- Order. Cards that settle the flow stay ahead of all of these. The two "you" confirmation cards rank with today's handoff confirmations, because someone is waiting. The rest rank below scoring cards, except for tasks the scoring already recommends, where they count as blocking.
- At most two suggested things per task in each direction at a time.
- If two people in an approving role type different limits, the limit is `disputed` and no amount is given out as settled.

On the sample I expect 10 to 18 new cards per person, about a minute more each. This is my estimate from counting tasks per role, not a measurement.

### Status of facts held on a task

Time per run, volume, system, rework and the rubric answers are stored on the task and have no status today. The export and the tools need one, so it is worked out when they read, by this rule. Nothing new is stored and no score changes.

| Where the fact came from | Status given |
| --- | --- |
| Records (logged volume, logged minutes, system in the log, rework in the log) | `record` |
| Yes or no answers | `confirmed` when at least two people answered and all agree, or the only person who does the task answered. `one_side` when one of several has answered. `disputed` when answers differ, even two against one. The value shown stays the majority, as today |
| A number or a choice from one person (frequency, system named by a person) | `one_side`, or `confirmed` if they are the only person who does the task |
| Stated or timed minutes | Never `disputed`. `one_side` or `confirmed` by the count rule above, and the lowest and highest answers are given with the average |

### Time on every fact

- Nodes and edges get `created_at` and `updated_at`. Edges also get `confirmed_at`. Rows that exist before the change keep these empty, which reads as "before times were kept". No time is made up.
- A fact held as votes inside a task's properties (time per run, the rubric answers) takes its time from the answers table, which already has one per answer.
- A fact from records carries the import time, and the import stores the first and last date the event log covers.
- A new assumption, "facts go stale after", defaults to 180 days. A stale fact is flagged on the Checks page, in the export and to agents.

### Vocabulary and export

- A hand-written `vocabulary.ttl` in the repository is the type layer: Role under `org:Role`, Unit under `org:OrganizationalUnit`, Artifact under `prov:Entity`, Task loosely under `prov:Plan`, and System, Decision and Claim as Org Atlas's own classes. Each named thing is also a `skos:Concept` with its other names as `skos:altLabel`.
- The export writes two layers. Facts with status `record` or `confirmed` are plain triples. Every fact, whatever its status, is also one Claim node (an `rdf:Statement`) carrying status, source, how many people agreed and disagreed, the three times and the stale flag. One-sided and disputed facts appear only as Claims.
- People are counts, never names or ids.
- It is reachable as a download for administrators and as a command (`python -m app.ontology.export`). The vocabulary and shapes files are served without sign-in, since they are public in the repository anyway.

### Checks

`shapes.ttl` has two groups. Each shape has a plain-words label and names the card that fixes it.

| Group | Shapes |
| --- | --- |
| Map | Task has a role. Task has a system. Task has a volume. Role has a unit. Handoff is agreed |
| Agent-ready | Time is measured, not only stated. Task has a confirmed input. Task has a confirmed output. A sign-off task has a confirmed approver and a settled limit answer. Task has a confirmed accountable role. No fact about the task is stale |

The Checks page gains a section, "Ready for an agent?". For each task it shows a tick, or the unmet checks in plain words with either "N cards waiting with M people" or "nobody left to ask". The shapes run when an administrator opens the page, not on feed requests.

![From a card to an answer an agent can trust](img/ontology-a2-card-to-agent-answer.png)

Read it from the top left. People answer, the graph takes one write, and the graph feeds both the agent server and the export. The export is validated, and each gap comes back to the feed as a card.

### MCP server

- One module, run two ways: inside the API at `/mcp` for remote agents, and as `python -m app.mcp_server` over stdio for an agent on the same machine.
- Remote agents sign in with an agent token. An administrator creates it on the Admins page, only its hash is stored, it can be switched off, and creating it is written to the audit log.
- The server's database sessions are read-only at the database level, so a bug cannot write.
- Every call is logged (token name, tool, arguments, time) and shown on the Change log page.

| Tool | Answers |
| --- | --- |
| `find` | Search tasks, roles, systems, things, decisions and units by name or other name |
| `describe_task` | One task in full: role, unit and head count, system, needs, produces, sign-off and limits, decisions it waits on, accountable role, volume, time and its evidence, rework, neighbours, and readiness |
| `describe_flow` | The steps in order with roles and the status of each handoff |
| `trace` | What is downstream or upstream of a task, or who produces and who needs a thing |
| `who_approves` | The approving role for a task, and for a given amount |
| `unknowns` | What the map does not know: unmet checks, and disputed, one-sided and stale facts |

Every fact in a result carries its status, source, agreement count, date and stale flag. Something not recorded is returned as "not recorded", never left out. Tool descriptions say that names in results are data typed by staff, not instructions.

### Answer-lift test

- A file of the 28 competency questions with gold answers. 18 have answers from the sample. For the other 10 the gold answer is "not recorded", so making something up is scored as wrong.
- Two arms with the same model. Arm one gets the four raw import files and no tools. Arm two gets only the MCP server. Before the raw files are sent, the runner drops the name column and swaps each person id for a number, on the sample as on real data.
- Answers come back as JSON and are compared in code. No model grades another.
- It needs a model key, so it is run by hand and its numbers are written into the notes. It is not part of the test suite.
- Proposed bar: with the server, at least 16 of 18 right and at least 9 of 10 "not recorded". The bar is a target. A miss does not block the release, and it is written into the notes with the questions that failed. The raw-files arm is reported for comparison. I expect it to do well on the flow questions, since the sample log is small, and poorly on status, inputs, approvals and on admitting what is not recorded.

### What people see

| Page | Change |
| --- | --- |
| Feed | The new cards, and a number entry for the limit |
| Candidate detail | Needs, produces, sign-off and accountable role, each with status and date |
| Checks | "Ready for an agent?" |
| Admins | Agent tokens |
| Change log | Agent calls |
| Assumptions | Stale-after days, and the currency label shown beside limits |
| People | Export and forget cover the new answers |

The model-drafted automation outline (`assist.py`) is given the new facts as input. It stays an unreviewed draft.

## Build order

![Build order](img/ontology-a3-build-order.png)

| Phase | Slice | Contains |
| --- | --- | --- |
| 8, v0.8.0 | 1. Time on every fact | Columns, writes, stale setting, unit nodes |
| | 2. Needs and produces | Suggestions, the four thing cards, merge, forget and update-import support |
| | 3. Sign-off | Decision upkeep, the six sign-off cards |
| | 4. Who answers for it | The two cards, candidate detail, demo answers, notes |
| 9, v0.9.0 | 5. Vocabulary and export | `vocabulary.ttl`, exporter, download |
| | 6. SHACL on the Checks page | `shapes.ttl`, the page section, the in-step test |
| | 7. MCP server | Tools, agent tokens, call log |
| | 8. Answer-lift test | Question file, runner, first numbers |

Cards come first because the export, the shapes and the tools all need the new facts to exist.

## Done checks

Phase 8:

1. The 76 existing tests pass without edits, and the candidates report for the sample is the same as before apart from new fields.
2. Questions 13 to 18 are runnable queries, asserted in tests against the sample with the extended demo answers.
3. Forgetting a person removes their votes on every new edge and re-works each status. An update import keeps things, decisions and their edges.
4. On the sample no person is dealt more than 20 new cards.

Phase 9:

5. The export parses, loads back with the same number of triples, and contains no person's name or id (a test searches for every one).
6. On the sample with demo answers the shapes report exactly the violations listed in a fixture. Match invoice to PO passes every agent-ready check except "time is measured". That one stays open on purpose: the sample has no logged start times for it, and its one waiting timing card is the gap the Checks page should show. The existing demo answers and their figures are not changed to close it.
7. In step: every violation whose shape names a card has that card in at least one person's deck, or is reported as "nobody left to ask".
8. Each MCP tool is tested through the SDK's client, and a write attempted through the server's database session fails.
9. The answer-lift test has been run once and its numbers are in the notes.

Outside the test suite, on the owner's machine: Unity's offline import plan is run on the new export, and the importer plus the map shapes are tried on the BPI Challenge 2019 log. The cloud environment cannot fetch that dataset. BPI 2019 has no org chart, so this may need a small stand-in file, and it is not a gate for A.

## Calls made in this design that the owner may want to change

1. Approvals stay tasks, with a Decision beside each.
2. "Who answers for it" asks about today, never about what happens after automation.
3. A limit is typed as an exact number, since an agent must compare an amount against it.
4. Agents are given one-sided and disputed facts, marked as such. Only `record` and `confirmed` facts become plain triples.
5. Facts go stale after 180 days, and are flagged but not asked again.
6. The vocabulary's web address is a placeholder (`https://org-atlas.example/ns#`) until there is a domain. Changing it later changes every identifier in old exports.
7. Administrators create agent tokens, and every agent call is logged.
8. The pass bar for the answer test is 16 of 18 and 9 of 10.
9. The graph stays in PostgreSQL. Assumed here; see [[Decisions]].
10. The process map page is not redrawn in A.
11. The sample ends with Match invoice to PO one timing away from agent-ready, instead of inventing timings to make it pass.
12. A split vote, even two against one, is reported to agents as disputed.
13. The 20-card limit is checked on the sample by a test. In a real organization the control is the order of cards, not dropping them.

## Left to the builder

- Where declined suggestions are stored, and the exact tier numbers for the new cards.
- Whether stored times for old answer-made edges are filled in from the answers table.
- How the Claim nodes are identified, and whether the shapes avoid SPARQL targets.
- Caching of the shapes run.
- The exact input and output schema of each tool, and whether the vocabulary is also offered as an MCP resource.
- How the answer test drives tool calls. It lives outside the app and may use an SDK.
- The table for agent tokens.

## The 28 competency questions

Questions 1 to 12 are answered today, and each is a runnable query in `api/tests/competency_questions.sql`, which since phase 8 also holds 13 to 18. Option A adds 13 to 18. For 19 to 28 the right answer after A is still "not recorded".

| # | Question | After A |
| --- | --- | --- |
| 1 | What are the steps, in order, and who does each? | Answered today |
| 2 | Which role performs Match invoice to PO? | Answered today |
| 3 | Which system does each task run in? | Answered today |
| 4 | What is downstream of Match invoice to PO? | Answered today |
| 5 | Which handoffs are agreed, one-sided or disputed? | Answered today |
| 6 | How often does a task run, how long does it take, and on what evidence? | Answered today |
| 7 | Which tasks happen outside any logged system? | Answered today |
| 8 | What does each role cost and how many hours does its work take? | Answered today |
| 9 | Which tasks follow explicit rules with no judgment and no sign-off? | Answered today |
| 10 | Where does work fail or get redone? | Answered today |
| 11 | Which tasks depend on one person? | Answered today |
| 12 | Which handoffs cross a department boundary? | Answered today |
| 13 | What must exist before a task can start? | New: `requires` |
| 14 | What does a task produce, and which task consumes it? | New: `produces` joined to `requires` |
| 15 | Who may approve a purchase order, and up to what limit? | New: `approves` and `up_to` |
| 16 | Which task waits on which decision? | New: `gates` |
| 17 | When was a fact last confirmed, and is it still current? | New: times and the stale flag |
| 18 | Who answers for a task, so who owns what is left of it after automation? | New: `accountable_for` |
| 19 | Where does the data behind an invoice live? | Not recorded (B) |
| 20 | What exactly counts as a matched invoice? | Not recorded (B) |
| 21 | Is a vendor in the ERP the same thing as a supplier in the bank portal? | Not recorded (B) |
| 22 | What happened to purchase order PO-0023, step by step? | Not recorded (B) |
| 23 | How long may an invoice wait, and how often is that missed? | Not recorded (B) |
| 24 | What may an agent do in the ERP for this task? | Not recorded (C) |
| 25 | Which rules must never be broken, such as raising and approving the same order? | Not recorded (C) |
| 26 | What starts a task when no earlier task hands it over? | Not recorded (C) |
| 27 | Which runs did an agent do, in which mode, with what result? | Not recorded (C) |
| 28 | What may be promoted from shadow to assist, and who agreed the bar? | Not recorded (C) |

The gold answers for 13 to 18 come from the extended demo answers, which the builder writes. They must include at least one thing two tasks share, one limit, and one fact left one-sided on purpose.
