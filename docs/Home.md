---
title: Org Atlas
tags:
  - org-atlas
  - moc
status: pilot-ready-untested
created: 2026-12-01
---

# Org Atlas

A system that maps how work actually gets done across an organization (HR, Finance, Sales, Engineering and so on) into a knowledge graph, then uses that graph to say what AI can automate, at what cost, and at what risk.

> [!abstract] Goal
> Run the organization with fewer people by automating work with AI. The first step is understanding the work: how departments and systems connect, what each task needs, and who is involved.

## Where things stand

Version **0.8.0**. What each version added, and what has and has not been run, is in [[Version History]].

- [x] Brief written: [[Original Brief]]
- [x] Brief deepened into a build prompt: [[Deepened Prompt]]
- [x] First screen mockups: [[Screens]]
- [x] First working build on sample data: [[First Build]]
- [x] Sign-in, record import and editable assumptions: [[Pilot Readiness]]
- [x] Feed that adds tasks, merges names and ranks its questions: [[Smarter Feed]]
- [x] Optional language model for wording, name matching and outlines: [[AI Layer]]
- [x] The five checks made real, a process guide, and downloadable reports: [[Validation and Reports]]
- [x] Named administrators, a change log, updating an import, one person's data, HTTPS: [[Pilot Hardening]]
- [x] The time people give checked against the log, a working month, and a timer in the feed: [[Time Checks]]
- [x] What tasks need and produce, who signs them off and who answers for them: [[Things and Sign-offs]]
- [ ] Publish the map in a standard form, check it, and let agents ask it questions: [[Ontology]]
- [ ] Pick the pilot process: [[Pilot Process]]
- [ ] Lock the graph schema: [[Graph Model]]
- [ ] Prototype the question feed: [[Question Feed]]
- [ ] Collect seed records for the pilot: [[Seed Data]]

## Map of the vault

| Area | Notes |
| --- | --- |
| Brief | [[Original Brief]], [[Deepened Prompt]] |
| Design | [[Graph Model]], [[Question Feed]], [[Seed Data]], [[Screens]], [[Agent Harness]], [[Ontology]] |
| Analysis | [[Automation Scoring]], [[Cost Model]], [[Risk and Blast Radius]], [[1-3-1 Candidate Template]] |
| Validation | [[Definition of Done]] |
| Pilot | [[Pilot Process]] |
| Build | [[First Build]], [[Pilot Readiness]], [[Smarter Feed]], [[AI Layer]], [[Validation and Reports]], [[Pilot Hardening]], [[Time Checks]], [[Things and Sign-offs]] |
| Log | [[Decisions]], [[Open Questions]], [[Version History]] |

## How the pieces fit

```mermaid
graph LR
    A[Seed records] --> B[Knowledge graph]
    C[Question feed] --> B
    B --> C
    B --> D[Automation scoring]
    D --> E[Cost model]
    D --> F[Risk and blast radius]
    E --> G[1-3-1 recommendation]
    F --> G
    G --> H[Shadow pilot]
```

Records seed the graph. The feed confirms and fills gaps, and the graph decides which question to ask next. Scoring, cost and risk are all computed per task and rolled up to roles.
