---
title: Decisions
tags:
  - org-atlas
  - log
created: 2026-12-01
---

# Decisions

Newest first. Each entry: what was decided, and why.

## 2026-12-01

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
