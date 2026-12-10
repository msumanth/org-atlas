---
title: Agent Harness
tags:
  - org-atlas
  - design
status: proposed
created: 2026-12-10
---

# Agent Harness

Org Atlas decides what should be automated. The agent harness is the part that does the work, and its results flow back into Org Atlas so the case for each automation rests on what actually happened. This note is a design only; nothing here is built.

## At a glance

```
  +----------------+      +----------------+      +----------------+
  |   Org Atlas    | ---> |   Task spec    | ---> |      Mode      |
  | what, who,risk |      | inputs, tools, |      | shadow, assist,|
  |                |      |     rules      |      |      full      |
  +----------------+      +----------------+      +----------------+
          ^                                               |
          |                                               v
          |   + - - - - - - - - - - Agent harness - - - - - - - - - - - +
          |   :                                                         :
          |   :  +---------+    +---------+    +---------+    +-------+ :
          |   :  | Trigger | -> |  Agent  | -> | Policy  | -> |Systems| :
          |   :  |  work   |    | code +  |    |  gate   |    |  act, | :
          |   :  | arrives |    |  model  |    |  checks |    |  hand | :
          |   :  |         |    |         |    |   risk  |    |  off  | :
          |   :  +---------+    +---------+    +---------+    +-------+ :
          |   :                                                         :
          |   :  +---------------------------------------------------+  :
          |   :  |       Run log: every action, result and cost      |  :
          |   :  +---------------------------------------------------+  :
          |   + - - - - - - - - - - - - - - - - - - - - - - - - - - - - +
          |                              |
          |                              v
          |      +---------------------------------------------------+
          +----- |   Back to Org Atlas: error rate, hours saved,     |
                 |   payback recalculated from real runs             |
                 +---------------------------------------------------+
```

## What carries over from Org Atlas

| Org Atlas already records | Becomes in the harness |
| --- | --- |
| Where the work arrives (the system and the step before it) | The trigger |
| Systems the task touches | The tools, each limited to what this task needs |
| Rubric answers (rules, judgment, inputs, sign-off, undo) | The agent's rules and the policy gate |
| The next task in the chain ([[Graph Model]] handoffs) | Where the result is handed off |
| The drafted automation outline ([[AI Layer]]) | The agent's instructions |
| Leave, assist or full ([[1-3-1 Candidate Template]]) | The mode it may reach |

## Modes

Every automation starts in shadow and earns its way up.

```
  shadow  ------------>  assist  ------------>  full
  runs beside the        drafts the result;     acts on its own;
  person, changes        the person approves    exceptions go to
  nothing; results       before anything        the person who
  are compared           happens                does it today

          promote when:          promote when:
          30+ cases, error       error rate holds
          rate under the bar     in assist
```

- **Shadow** is check 4 in [[Definition of Done]], run automatically: the agent works the same cases as the person and the differences are counted.
- **The bars for moving up are set by people**, per task, and recorded in the change log.
- **Any mode can be dropped back** to the one below at any time.

## The policy gate

The gate uses the risk data the map already holds ([[Risk and Blast Radius]]):

- **A named person must sign off:** always stops for that person, in every mode.
- **Large blast radius, or a mistake that cannot be undone:** approval before acting.
- **Low confidence, an error, or something unexpected:** sent to the person who does the task today.
- **Everything else:** allowed in the mode the task has reached.

## Code first, model second

Fixed rules, pay calculations and arithmetic stay as plain code that can be audited. The language model handles only judgment and messy input, such as reading an invoice or drafting a reply. This keeps the parts that must always be right out of the model's hands.

## The feedback loop

Every run is logged: what triggered it, what the agent did, what the gate decided, the result, and the cost. From those runs, measured error rates and hours saved replace the estimates in Org Atlas, the same way measured time replaced stated time in [[Time Checks]]. Payback is then recalculated from what actually happened.

## How it would be built

An `agents/` part of the same repository, sharing the database:

1. **Spec and run log:** a task spec and run records, using the existing change log.
2. **Runner:** a small runner on the Claude Agent SDK, with connectors (MCP) to each system, each limited to what its task needs.
3. **Shadow mode:** comparison against what the person did, with results flowing into the Checks page.
4. **Assist mode:** an approval queue in the web app.
5. **Full mode and promotion:** only after the earlier modes have run long enough to show their error rate.

> [!warning] No real systems yet
> The sample's ERP, email and bank portal do not exist, so a first version would run against simulated ones. That proves the harness works, not that any particular automation does.

**First candidate:** "Match invoice to PO", the sample's top candidate, run in shadow against a simulated ERP.

## Open questions

- [ ] Who sets the error bar for each move up, and who approves it?
- [ ] Which systems in the pilot have an API or connector, and which would need screen-level automation?
- [ ] Where does the harness run, and under whose credentials?
- [ ] How do people whose work moves to an agent take part in deciding the bars?
