---
title: Graph Model
tags:
  - org-atlas
  - design
status: draft
created: 2026-12-01
---

# Graph Model

The schema every record and every answer writes into. It has to exist before the first question, because a card that does not map to a node, edge or property cannot be connected to anyone else's answer.

> [!important] Unit of analysis
> The **Task** is the unit, never the person. People hold Roles; Roles perform Tasks. All scoring in [[Automation Scoring]], [[Cost Model]] and [[Risk and Blast Radius]] attaches to Tasks and is rolled up afterwards.

## Nodes

| Node | What it is | Example |
| --- | --- | --- |
| Role | A position that performs work. Several people can hold one role. | Accounts payable specialist |
| Task | One repeatable unit of work with a clear start and end. | Match invoice to purchase order |
| System | Software or tool a task runs in. | ERP, CRM, ticketing |
| Artifact | A thing that moves between tasks. | Invoice batch, offer letter |
| Decision | The sign-off on one task. | Sign-off on Approve purchase order |
| Unit | A department. | Finance |

## Edges

| Edge | From → To | Meaning |
| --- | --- | --- |
| performs | Role → Task | This role does this task |
| hands-off-to | Task → Task | Output of one task starts the next |
| requires | Task → Artifact | Task cannot start without it |
| produces | Task → Artifact | Task creates or changes it |
| uses | Task → System | Task is done in this system |
| approves | Role → Decision | This role may give the sign-off, up to a limit if there is one |
| gates | Decision → Task | Task waits on the decision |
| accountable-for | Role → Task | This role answers for the task when it goes wrong |
| part-of | Role → Unit | The role sits in this department |
| same-as | Task ↔ Task, Artifact ↔ Artifact | Two names for one thing |

```mermaid
graph LR
    R[Role] -->|performs| T1[Task]
    T1 -->|uses| S[System]
    T1 -->|requires| A1[Artifact]
    T1 -->|produces| A2[Artifact]
    T1 -->|hands-off-to| T2[Task]
    R2[Role] -->|approves| D[Decision]
    D -->|gates| T2
```

## Properties

On **Task**: frequency, typical duration, volume per period, exception rate, automation score, risk score.

On **every node and edge**, since 0.8.0: when it was first written and last changed. On every edge also when it was last agreed. Rows from before 0.8.0 have none.

On **every edge**: `source` (record or answer), `status` (record, one-sided, confirmed, disputed), who reported and who confirmed it. Edges settled by votes keep each person's yes or no. An edge reported by one side of a handoff stays unconfirmed until the other side answers its confirmation card. See [[Question Feed#Confirmation cards]].

## Entity resolution

Two people will call the same thing by different names ("invoice batch", "AP file"). Before an answer creates a new node:

1. Compare the name against existing nodes of the same type that sit near the respondent in the graph.
2. If a likely match exists, send a merge card: "Is *AP file* the same thing as *invoice batch*?"
3. Merge on yes; keep both names as aliases on the node.

## What is written today

Until 0.7.0 only Role, Task and System nodes were ever written. Since 0.8.0 the feed also writes Artifacts (called "things" on screen), Decisions, and the `requires`, `produces`, `approves`, `gates` and `accountable-for` edges. How each gets there, and when a fact counts as agreed, is in [[Things and Sign-offs]]. Where this is going is in [[Ontology]].

## Storage

The first build stores the graph in PostgreSQL as two tables, nodes and edges, with properties as JSON. See [[First Build]]. A graph database remains an option if traversal queries outgrow it.
