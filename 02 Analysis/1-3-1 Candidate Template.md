---
title: 1-3-1 Candidate Template
tags:
  - org-atlas
  - analysis
  - template
status: draft
created: 2026-12-01
---

# 1-3-1 Candidate Template

Every automation candidate is presented the same way: **one** problem, **three** options, **one** recommendation.

> [!note] Reading of 1-3-1
> This is the working interpretation of "1-3-1" from the [[Original Brief]]. Recorded in [[Decisions]]; change it there if a different method was meant.

## Template

```markdown
## Candidate: <task name>

### 1 problem
<What the task is, who does it, how often, how long it takes, what it costs today.>

### 3 options

| | Fully automate | AI-assist with human review | Leave as is |
| --- | --- | --- | --- |
| Hours freed per month | | | 0 |
| Build cost | | | 0 |
| Monthly run + oversight cost | | | 0 |
| Payback (months) | | | n/a |
| FMEA risk score | | | |
| Blast radius | | | |
| Reversible? | | | n/a |

### 1 recommendation
<The option chosen and the reason, in two or three sentences. State what evidence
would change the recommendation.>
```

## Where the numbers come from

| Row | Source |
| --- | --- |
| Hours freed, costs, payback | [[Cost Model]] |
| Risk score, blast radius, reversibility | [[Risk and Blast Radius]] |
| Which tasks become candidates | [[Automation Scoring]] |
