---
title: Things and Sign-offs
tags:
  - org-atlas
  - build
status: built-not-piloted
created: 2026-12-21
---

# Things and Sign-offs

The eighth phase, and the first half of the design in [[Ontology]]. Until now the map said how work flows: who does what, in which system, and where it goes next. It could not say what a task needs before it can start, what it leaves behind, who has to sign it off and up to what amount, who answers for it, or how old any of that is. An agent would need every one of those before it could be trusted with a task. This phase collects them through the feed.

The schema had Artifact and Decision nodes from the first design note, and nothing ever wrote one. Now they are written.

## What the map now holds

| New | What it is | How it gets there |
| --- | --- | --- |
| Thing (Artifact node) | Something a task needs or produces | The first yes on a card |
| `requires`, `produces` | Task to thing | Votes of the people who do the task |
| `same_as` between two things | Two names for one thing | Votes of the people whose tasks touch either |
| Decision | The sign-off on one task | Made by the system while the task's "sign-off required" answer is settled as yes |
| `gates` | Decision to a task that waits for it | One to the Decision's own task, written with it. More from votes of the people who do the next task |
| `approves` | Role to Decision, with a limit | Named by someone who does the task, confirmed by someone in the role |
| `accountable_for` | Role to Task: who answers for it today | Named by someone who does the task, confirmed by someone in the role |
| Unit node and `part_of` | Department as a node | The importer. The department text on roles and tasks stays, so nothing that reads it changed |
| `created_at`, `updated_at`, `confirmed_at` | When a fact was first said, last changed, last agreed | Set on every write. Rows from before this version keep them empty: no time is made up |

## The new cards

| Card | Kind | Asked of |
| --- | --- | --- |
| "Do you need *Invoice* before you can start *Match invoice to PO*?" | Yes or no | People who do the task |
| "When *Match invoice to PO* is done, is there a new or changed *Invoice*?" | Yes or no | People who do the task |
| "Name one thing you need before you can start *X*" and its twin for what is produced | Short text, or "Nothing else" | People who do the task, only when every suggestion has been answered and nothing stands |
| "Are *PO* and *Purchase order* the same thing?" | Yes or no | People whose tasks touch either |
| "Who signs off *Release payment*?" | Pick a role | People who do the task |
| "Your role, Finance manager, signs off *Release payment*. Is that right?" | Yes or no | People in the role named |
| "Is there an amount above which you may not sign off *X*?" | Yes or no | The approving role |
| "What is that amount?" | A number | The approving role, after a yes |
| "Who signs off *X* above your limit?" | Pick a role | The approving role, after the amount |
| "Does *Release payment* have to wait until *Approve payment run* is signed off?" | Yes or no | People who do the next task |
| "Who answers for *Match invoice to PO* if it goes wrong?" | Pick a role | People who do the task |
| "Your role, Finance manager, answers for *Match invoice to PO* if it goes wrong. Is that right?" | Yes or no | People in the role named |

The number card is a new kind. It reads `10000`, `10,000`, `10 000`, `10.000` and `1,234.50` or `1.234,50`, and says the saved figure back so a slip is seen at once.

## The rules

- **Things are suggested, not typed.** Suggestions come from the task's own name ("Match invoice to PO" mentions an invoice and a PO), from what the task before produces and the task after needs, and from what a colleague already said. Typing is the fallback.
- **At most two suggestions are open** per task and direction at a time.
- **A thing exists from its first yes.** A suggestion nobody accepts leaves nothing in the graph.
- **Agreed** means two people who do the task said yes, or the only one who does it did, and nobody said no. One yes is one-sided. A yes and a no is disputed, even two against one.
- **A suggestion everyone declines leaves no edge.** The declines are kept on the task so it is not asked again.
- **A role is agreed when someone who holds it says yes.** Naming your own role is that yes. A no from the role disputes it, and the question opens again for the next person who does the task.
- **A limit is an exact amount.** If two people in the role type different amounts the limit is disputed and no amount is given out.
- **A Decision is switched off, never deleted,** when its task stops needing sign-off. It leaves every page and no card asks about it. It comes back with everything people said if the answer turns to yes again.
- **Two names for one thing are folded when read,** exactly as two names for one task are. An administrator can separate them on the process map.
- **Order.** The two "your role" confirmation cards rank just under handoff confirmations, because someone is waiting. Everything else ranks under the scoring cards, with a lift for tasks that already have a recommendation to automate.
- **Forgetting a person** takes their votes, the roles they named and their limits out, and works every status out again. A role nobody names any more and nobody in it agrees to goes. No date moves: what is left is as old as it was. An update import keeps all of it.
- **Two names for one task share one sign-off.** If each name had brought its own Decision, the first stands for both and what was said on the other is read through it. Separating the tasks gives each its own back.
- **A database from 0.7.0** gets its Decisions when 0.8.0 first starts, from the sign-off answers already there. Its department nodes come with the next import.

## What people see

- **Feed**: the cards above.
- **A task's page**: a new section, "What the task takes", listing what it needs and produces, who signs it off and up to what amount, what it waits for and who answers for it. Each line says how it stands (agreed, one person said so, people disagree) and when it was last said. A fact older than the stale setting is marked.
- **Process map**: merged things have their own list, with the same Separate button merged work has.
- **Assumptions**: the number of days after which a fact counts as old (180 to start), and a currency label shown beside limits.
- **People and links**: a person's download lists the roles they named. Deleting their answers covers everything above.
- The drafted automation outline is given the new facts. It stays an unreviewed draft.

No person's name or id is in anything the task page or the outline is given.

## What the sample shows

The invented answers were extended. After they run, with Daniel left out as before:

| | |
| --- | --- |
| Things | 9, two of them agreed to be one ("PO" and "Purchase order") |
| Needs and produces | 12 agreed, 4 one-sided, 1 disputed (two colleagues disagree whether matching needs the approved PO list) |
| Decisions | 3: Approve purchase order, Approve payment run, Release payment |
| Approvers | Procurement manager signs off purchase orders up to 10,000, Finance manager above that with no limit. Finance manager signs off the payment run. Who signs off Release payment is named and left waiting on purpose |
| Waits | Receive invoice waits for the purchase order sign-off. Release payment waits for the payment run sign-off, and has its own |
| Who answers | 7 agreed, 2 left waiting on purpose |
| New cards per person | 11 to 17, against a limit of 20 that a test holds |

The hours, payback and recommendation figures are what they were at 0.7.0. A test compares them with figures recorded before this phase started.

## The eighteen questions

`api/tests/competency_questions.sql` holds eighteen questions the graph has to answer, as plain SQL. One to twelve are about flow and were answerable before. This phase adds:

| # | Question |
| --- | --- |
| 13 | What must exist before each task can start? |
| 14 | What does each task produce, and which task consumes it? |
| 15 | Who may approve a purchase order, and up to what limit? |
| 16 | Which task waits on which sign-off? |
| 17 | When was each fact last agreed or said, and is it still current? |
| 18 | Who answers for each task? |

A test runs all eighteen and checks the answers to 13 to 18 against the sample.

## How it was checked

- 129 automated tests pass against PostgreSQL 16, 53 of them new. The 76 from 0.7.0 pass unedited.
- A second reader went through the whole change, found five corner cases (upgrading from 0.7.0, two in forgetting, merged tasks with two sign-offs, dates moving on a forget), and each was fixed with a test that failed first.
- The web app type-checks and builds.
- The task page, the Assumptions page and the amount card were opened in a real browser against the sample, and an amount typed as "10,000" was saved and said back.

## Not in this phase, and known limits

- **Phase 9 is not started**: the vocabulary and the export, the "Ready for an agent?" checks, the read-only server for agents, and the answer test. See [[Ontology]].
- **The role picker shows at most eight roles**, the closest first: your own, your department, the teams next to the task, then the rest by name. A large organization needs a search box.
- **Old facts are flagged, not asked again.**
- **No language model suggests things.** Suggestions come from names and neighbours only.
- **One approver level at a time.** While a named approver stands, colleagues are not asked for another role at the same level.
- **A limit only one of several approvers has given reads as settled** on the task page and to the outline. The edge holds that it is one-sided; the page does not say so yet. This has to be closed before agents are given limits.
- **Suggesting same-thing pairs compares every thing with every other** each time a deck is built. Fine for one process; at several hundred things it would be felt.
- **Thing names are matched on Latin letters and digits.** Names in other scripts are refused or can collide.
- **A moved role keeps its old department node** after an update import, beside the new one. The department text is right.
- **Some new cards can come a card or two before a scoring card** on a task with much downstream, because the lift for downstream work is added to both.
- **An answer cannot be corrected**, here as elsewhere in the feed. A mistyped amount from the only approver stands until they are forgotten and asked again.
- **A figure typed as `1.234` is read as 1234.** The card says the saved figure back, which is the guard.
- **Nothing here has been used by real people.** The card counts and the minute or so of extra answering are from the invented sample.
