---
title: Deepened Prompt
tags:
  - org-atlas
  - brief
created: 2026-11-27
---

# Deepened Prompt

The [[Original Brief]] rewritten to start from records, name its methods, and define done by checks nobody can talk their way past. This is the prompt to run when building.

## What changed from the original, and why

- **Tasks, not people, are the unit.** A job is a bundle of tasks. Automating 60% of someone's tasks does not remove 60% of a headcount, because the rest still needs an owner. See [[Automation Scoring#Rolling tasks up to roles]].
- **Self-reporting is treated as biased input.** People answering a tool whose goal is fewer people will under-report, and time estimates are inaccurate even with good intent. No number rests on one person's answer. See [[Definition of Done]].
- **Exceptions get their own question type.** Yes/no captures the routine path; most automation failures sit in what happens when things go wrong. See [[Question Feed#Exception cards]].
- **The graph schema comes before the first question.** Answers only connect if every question writes to one known node or edge. See [[Graph Model]].

## The prompt

```text
Design a system that maps how work actually gets done in [ORGANIZATION] (HR,
Finance, Sales, Engineering, etc.) into a knowledge graph, and uses it to
identify what can be automated with AI, at what cost, and at what risk. The
long-term goal is running the organization with fewer people.

START FROM RECORDS, NOT OPINIONS
I will provide (or tell you what's unavailable): system event log exports
(ERP, CRM, ticketing, HRIS, Git), access/permission lists, the integration
inventory, org chart and role descriptions, existing SOPs, and fully loaded
labor cost by role. Seed the graph from these first. Questions exist only to
confirm what the records suggest and fill what they can't show.

GRAPH MODEL (define before any questions)
Property graph. Nodes: Role, Task, System, Artifact, Decision. Edges:
hands-off-to, requires, approves, uses. Task is the unit of analysis, never
the person. Include an entity-resolution step so different names for the
same artifact or task merge into one node.

QUESTION FEED
A scroll/swipe feed, one card at a time, answerable in under 5 seconds.
- Formats: yes/no swipe, single-select, pairwise comparison.
- Every card writes exactly one edge or property to the graph. Show me the
  mapping from card type to graph write.
- Next-card selection: pick the question that most reduces uncertainty in
  the graph.
- Any handoff one person reports generates a confirmation card for the
  person on the other side. Track the disagreement rate.
- Exception cards using critical incident technique ("Did this fail or need
  rework in the last month?") so the non-routine path is captured.
- State what respondents are told about the purpose of the tool, and how
  the design limits under-reporting given that purpose.

ANALYSIS
- Automation score per task from a rubric: structured inputs, explicit
  rules, judgment required, regulatory sign-off, error tolerance.
- Roll tasks up to roles. For each role show the residual work that remains
  after automation and who would own it. Do not report headcount savings
  for a role whose residual has no owner.
- Cost model per candidate: hours freed x loaded rate vs. build, run, human
  oversight, and error cost. Payback and NPV at 12, 24, 36 months.
- Risk per candidate: FMEA (severity x occurrence x detection); blast radius
  as downstream reachability in the graph; single points of failure;
  reversibility.
- Present each automation candidate in 1-3-1 form: one problem, three
  options (fully automate / AI-assist with human review / leave as is),
  one recommendation with the reason.

SCOPE OF FIRST BUILD
Design the architecture for the whole organization, but build and prove it
on one cross-department process end to end (suggest one, e.g. order-to-cash
or hire-to-onboard, and say why).

DEFINITION OF DONE
The pilot process passes all of these, or you give me the plan to run them:
1. Sender and receiver independently agree on every handoff, with the
   disagreement rate reported.
2. Self-reported volume and time for a sample of tasks reconciled against
   system event logs (process mining, e.g. pm4py), with variance reported.
3. A person outside the department traces one real transaction end to end
   using only the knowledge base.
4. The top automation candidate runs in shadow mode beside the human, with
   measured error rate, before any headcount conclusion is drawn.
5. Finance signs off on the cost model inputs.

Flag anything you assumed rather than derived from the material I provided.
```
