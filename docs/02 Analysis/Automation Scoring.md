---
title: Automation Scoring
tags:
  - org-atlas
  - analysis
status: draft
created: 2026-12-01
---

# Automation Scoring

How each Task in the [[Graph Model]] gets a score for how automatable it is.

## Rubric

Each task is rated on five criteria. Weights and scale are not set yet; see [[Open Questions]].

| Criterion | Easier to automate when |
| --- | --- |
| Structured inputs | Inputs arrive in a system or fixed format, not free text or conversation |
| Explicit rules | The steps can be written down and rarely vary |
| Judgment required | Little weighing of context, relationships or ambiguity |
| Regulatory sign-off | No named human is legally required to approve |
| Error tolerance | Mistakes are cheap, visible and reversible |

A published starting point for task-level rating is the exposure rubric in Eloundou, Manning, Mishkin and Rock, *GPTs are GPTs: An Early Look at the Labor Market Impact Potential of Large Language Models* (2023). It rates tasks, not jobs, which matches this design.

## Rolling tasks up to roles

1. Score every task a role performs.
2. Weight by time spent, using frequency and duration from the graph.
3. List the **residual**: the tasks that stay with a human after automation.
4. Name who would own the residual.

> [!important] Rule
> No headcount saving is reported for a role whose residual work has no owner. Hours freed are reported instead.

## Output

Each candidate that clears the threshold is written up with [[1-3-1 Candidate Template]], with numbers from [[Cost Model]] and [[Risk and Blast Radius]].
