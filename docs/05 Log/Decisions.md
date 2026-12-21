---
title: Decisions
tags:
  - org-atlas
  - log
created: 2026-12-01
---

# Decisions

Newest first. Each entry: what was decided, and why.

## 2026-12-21

- **Direction: finish the map, then serve it to agents.** Out of three ways to take Org Atlas toward an ontology, this one comes first; connecting to where the data lives and letting agents do the work come after. See [[Ontology]].
- **Eighth phase: things and sign-offs.** What tasks need and produce, who signs off and up to what amount, who answers for a task, and a time on every fact. See [[Things and Sign-offs]].
- **Approvals stay tasks, with a Decision beside each.** The Decision is made by the system while the task's sign-off answer is yes, and switched off, not deleted, when it is not.
- **Things are suggested and voted on, not typed.** Typing is the fallback when no suggestion fits.
- **A fact about a task is agreed when two people who do it say yes, or the only one does.** A yes and a no is disputed, even two against one.
- **A role is agreed when someone who holds it says yes.** This goes for who signs off and for who answers.
- **A limit is an exact amount.** Two different amounts leave it disputed and no amount is given out.
- **"Who answers for it" asks about today**, never about what happens after automation.
- **Old facts are flagged, not asked again.** 180 days to start, editable.
- **The first yes to a new thing is the second card that makes two writes** (the thing and the edge to it), beside adding a task.
- **No time is made up.** Facts written before this version have no dates.
- **The graph stays in PostgreSQL** for the next phase too.

## 2026-12-07

- **Seventh phase: time checks.** Start times from the log, a workload check, and a timer card. See [[Time Checks]].
- **Measured time replaces what people said**, in the order log, then timer, then estimate. Every figure says which it rests on.
- **Measured time is the middle value, not the average**, so a few long outliers do not move it.
- **The timer card is the one card that can be put off**, because it can only be answered while doing the task.
- **A timing is asked for only after an estimate**, so there is always something to compare it with.
- **Check 2 now fails on a contradiction in time or workload**, but not on time simply being unmeasured. The page shows how much is unmeasured.

## 2026-12-01

- **Versions are 0.x until a pilot has been run**, one step per build phase; 1.0.0 is reserved for a version that has passed the five checks in a real pilot. Today's build is 0.6.0. See [[Version History]].

- **Sixth phase: pilot hardening.** Named administrators, a change log, updating an import, undoing a merge, one person's data, and an HTTPS setup. See [[Pilot Hardening]].
- **The main administrator token is now the owner's.** Other administrators get their own token; only the owner adds or removes them.
- **Every administrator change is logged**, with who and what, and never a token or link.
- **An import can now update in place and keeps every answer.** This replaces "an import replaces everything" below; starting again is still offered.
- **An update never removes a person or task**, because answers may refer to them. It names them instead.
- **Deleting a person's answers also removes their votes from the map** and recomputes what was derived from them. Their org chart line and logged volume stay, as the organization's records.
- **A wrong merge is undone by an administrator, not by the feed**, and the pair is not asked about again.
- **The HTTPS setup has no default token or password** and will not start without them.

- **Fifth phase: validation and reports.** See [[Validation and Reports]].
- **Answers are checked against the log for volume only.** A log cannot show how long work takes, so time answers stay unverified, and the notes say so.
- **Full automation is charged for its measured mistakes; AI-assist is not**, on the assumption that review catches them.
- **Reports are Markdown.**
- **Fourth phase: an optional language model.** See [[AI Layer]].
- **The model and provider are chosen by configuration.** No model name is built in. Hosted providers and a local model are both supported.
- **A person has the last word on everything the model produces.** Wording needs an administrator's approval; suggested merges are answered by the people who do the work; outlines are labelled unreviewed drafts.
- **No people's names, ids or individual answers are sent to the model.**
- **The feed itself still runs on rules.** The model never picks a card or writes to the graph.
- **Third phase: a smarter feed.** People can add tasks, two names for the same work can be merged, a comparison card was added, and the next card is ranked. See [[Smarter Feed]].
- **Merging never deletes.** Two names confirmed as the same work are folded together when read; both stay stored.
- **Two names are the same only when every team that does either one agrees**, and one no keeps them apart.
- **Adding a task is the one card that makes two writes** (the task and who does it). Every other card still makes one.
- **A yes-or-no question about a task stops being asked once two colleagues agree and nobody disagrees.**
- **Second phase: pilot readiness.** Sign-in, importing real records, editable assumptions. See [[Pilot Readiness]].
- **Respondents sign in with a personal link, no password.** Enough for a small pilot. Single sign-on is left for a wider rollout.
- **Result pages are for administrators only, for now.** Respondents see their own feed and nothing else. A working default, still listed in [[Open Questions]].
- **People are shown a notice before their first question**, and again if it changes. The tool provides the mechanism; the organization writes the words.
- **An import replaces everything and is all-or-nothing.** Simpler and safer than merging; the cost is that a corrected file loses collected answers.
- **First build is a thin slice of everything**: record import, feed, and result views together, on sample data. See [[First Build]].
- **Stack: Python (FastAPI) for the API, React with TypeScript for the web app.**
- **Graph is stored in PostgreSQL** as node and edge tables for now. It can move to a graph database later if blast-radius queries need it.
- **The feed picks and words cards with rules and templates.** No language model in the first build.
- **Notes moved into `docs/`, which is now the Obsidian vault.** Reason: with code at the repository root, the web app's installed packages would have flooded the vault with thousands of unrelated files. This replaces "the repository root is the vault" below.
- **First mockups drawn.** Seven screens: four feed cards for a phone, three result views for a desktop. They assume phone for answering and desktop for reading results; that split is a working assumption, not a decision. See [[Screens]].
- **Project name is Org Atlas** (`org-atlas`).
- **Notes and code share one repository.** The repository root is the Obsidian vault; code will live in its own folder when it starts.
- **Repository is public** at `github.com/msumanth/org-atlas`. Consequence: only the design lives here. No organization's records or answers are committed; see [[Seed Data]].

## 2026-11-27

- **Task is the unit of analysis, not the person.** Jobs are bundles of tasks, and savings only become real when a role's leftover work has an owner. See [[Automation Scoring]].
- **Records seed the graph; questions confirm and fill gaps.** See [[Seed Data]].
- **Schema before questions.** Every card writes exactly one node, edge or property. See [[Graph Model]] and [[Question Feed]].
- **Prove it on one cross-department process first.** See [[Pilot Process]].
- **1-3-1 is read as one problem, three options, one recommendation**, applied to each automation candidate. See [[1-3-1 Candidate Template]]. To be corrected here if a different method was meant.
- **Done is defined by five outside checks.** See [[Definition of Done]].
