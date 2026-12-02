---
title: AI Layer
tags:
  - org-atlas
  - build
status: built-not-run-against-a-real-model
created: 2026-12-01
---

# AI Layer

The fourth phase: an optional language model. Everything built before works without it, and it is off unless configured. It does three things, and in each one a person has the last word.

> [!warning] Not run against a real model
> The code was tested with a stand-in for the model, including over real HTTP against a local stand-in server. No request has been sent to any real provider. How good a real model's wording, pair suggestions or outlines are is unknown.

## Connection

Chosen by configuration where the API runs; the README has examples.

| Setting | Meaning |
| --- | --- |
| `ORG_ATLAS_AI_PROVIDER` | `anthropic`, `openai`, or empty for none |
| `ORG_ATLAS_AI_MODEL` | The model's name. No default is built in, because model names change |
| `ORG_ATLAS_AI_KEY` | The API key. Not needed for a local server |
| `ORG_ATLAS_AI_BASE_URL` | For `openai` only: any server that speaks the same chat-completions API, such as Ollama on your own machine |

Plain HTTP calls, no vendor library. The key is never shown in the app or returned by the API.

## What it does

### 1. Proposes card wording

For the cards about one task, the model proposes a more natural wording of each question.

- **Nothing reaches a respondent until an administrator approves it**, one by one or all at once, on the Language model page.
- **Yes-or-no cards get a second check.** A separate model call is asked whether "yes" to the new wording means the same as "yes" to the original. A wording that fails cannot be approved at all.
- **Only the question changes.** What the answer records is fixed by the rule, not the wording.
- **A wording stops applying if the card under it changes**, for example after a merge renames the task.
- Cards that name a person (confirming a colleague's handoff) are never sent or reworded.

### 2. Suggests names that may be the same work

Word-matching in [[Smarter Feed#Two names for the same work]] cannot see that "PO" is "purchase order". The model is shown the task list and asked for pairs it would bet on.

A suggestion **only makes the usual same-work card appear** for the people who do either task. They answer; the same rule applies (every team involved must say yes). The model never merges anything. An administrator can dismiss a suggestion so nobody is asked.

### 3. Drafts an automation outline

On a task's 1-3-1 page, the model drafts an outline from the facts in the graph: purpose, what starts it, what it needs, steps, where a person checks, what happens when it fails, what to measure in a shadow run, and open questions.

It is shown under a notice saying a model wrote it and nobody has reviewed it. It is told to use only the facts given and to list what is missing as open questions.

## What is sent to the model

| Sent | Never sent |
| --- | --- |
| Task, role, department and system names | People's names or ids |
| The card questions and their choices | Personal links or sign-in tokens |
| Combined answers about a task (time, frequency, the five yes-or-no answers, failure causes) | Who answered what |
| Which tasks hand off to which | The first-run notice, assumptions, costs |

Task names that staff typed into the feed are sent as written, so a name someone typed could contain anything.

With a hosted provider this information leaves the organization. With a local model through Ollama it does not.

## Guards

- **Model output is treated as untrusted text.** It is checked for shape and length, matched against known card keys and task ids, and shown as plain text. It is never run and never written to the graph.
- **Instructions inside the data are not followed.** Record and staff text is passed as data with an instruction to that effect. This reduces the risk of a crafted task name steering the model; it does not remove it, which is why a person approves wording and people answer merge questions.
- **A failed or malformed reply is an error, not a guess.**

## Simplified or missing

- **No real model has been used**, so prompt quality is untested.
- **No cost or rate limits.** "Propose for every task" makes two calls per task.
- **No record of what was sent.** Requests are not logged.
- **The meaning check is itself a model call** and can be wrong in either direction.
- **Outlines are not versioned**; drafting again replaces the last one.
- **Typed task names are not screened** before being sent.

## Tested

45 automated tests pass against PostgreSQL 16. The 8 new ones use a stand-in model and cover: staying off unless configured; the exact request each provider is sent and how its reply is read; a non-JSON reply being an error; proposed wording reaching nobody until approved; a failed meaning check being impossible to approve; made-up keys and over-long wordings being dropped; an approved wording lapsing when the card changes; a suggested pair only causing a question, with nothing merged; outlines being cleaned and stored as drafts; and that no person's name or id appears in anything sent.

The pages were also driven in a real browser with the API calling a stand-in model server over HTTP: propose, the failed check shown, approve all, look for pairs, draft an outline.

Not tested: any real provider or model, the `anthropic` path over a real network, Ollama, and the Docker images with these changes.
