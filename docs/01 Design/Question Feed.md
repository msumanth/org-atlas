---
title: Question Feed
tags:
  - org-atlas
  - design
status: draft
created: 2026-12-01
---

# Question Feed

How people answer. One card at a time in a scroll, each answerable in under five seconds, most of them yes or no.

## Card formats

| Format | Gesture | Use |
| --- | --- | --- |
| Yes / no | Swipe left or right | Confirm a fact the records suggest |
| Single select | Tap one of a few options | Frequency, duration bucket, system used |
| Pairwise | Tap one of two | "Which takes longer?" Ranks without asking for numbers |
| Number | Type a figure | A sign-off limit, since 0.8.0. See [[Things and Sign-offs]] |
| Skip | Swipe up | "Not me" or "don't know"; itself a signal |

## Each card writes one thing

Every card maps to exactly one write in the [[Graph Model]]. If a question cannot be expressed as one write, it is split into several cards. The built feed has two exceptions, both for naming something new: adding a task nobody had listed (see [[Smarter Feed]]), and the first yes to a thing nobody has confirmed (see [[Things and Sign-offs]]).

| Card | Graph write |
| --- | --- |
| "You approve purchase orders in the ERP. Yes / no?" | `approves` edge, Role → Decision |
| "After you finish this, who gets it next?" (select) | `hands-off-to` edge, Task → Task |
| "How often do you do this?" (daily / weekly / monthly) | `frequency` property on Task |
| "Which takes longer: A or B?" | relative `duration` on two Tasks |
| "Is *AP file* the same as *invoice batch*?" | merge two Artifact nodes |
| "Did this need rework in the last month?" | `exception rate` property on Task |
| "Do you need the *invoice* before you can start this?" | a vote on a `requires` edge, Task → Artifact |
| "Who signs off *Release payment*?" (pick a role) | `approves` edge, Role → Decision |
| "What is that amount?" (a number) | the limit on an `approves` edge |
| "Who answers for this if it goes wrong?" (pick a role) | `accountable-for` edge, Role → Task |

## Choosing the next card

The graph picks the question. Each candidate card is ranked by how much uncertainty its answer would remove, weighted by how many downstream scores depend on it. In practice the feed favours:

- unconfirmed handoffs, since both ends must agree
- tasks with high volume but no duration
- nodes that look like duplicates
- tasks that score as automation candidates but have no exception data

## Confirmation cards

When one person reports a handoff, the person on the other side gets a card: "Priya says she sends you the invoice batch every Friday. True?" The edge is confirmed only when both agree. The disagreement rate is tracked as a quality measure; see [[Definition of Done]].

## Exception cards

Yes/no questions capture the routine path. Exceptions are captured with the critical incident technique: ask about a specific recent event, not about what usually happens.

1. "Did this task fail or need rework in the last month?"
2. If yes: "What caused it?" (select from causes seen so far, or other)
3. "Who fixed it?" (select)

Each answer is still one graph write.

## What respondents are told

> [!warning] Not yet decided
> People answering a tool whose goal is fewer people have a reason to under-report. What they are told about the purpose changes the quality of the data and carries legal weight in some places. This needs a decision before any real rollout. Tracked in [[Open Questions]].

Whatever is decided, the design does not depend on honesty alone: answers are checked against records ([[Seed Data]]) and against the other side of each handoff.
