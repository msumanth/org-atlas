---
title: Smarter Feed
tags:
  - org-atlas
  - build
status: built-not-piloted
created: 2026-12-01
---

# Smarter Feed

The third phase. The first feed could only ask about work the records already showed, in a fixed order. This phase lets it learn work nobody had listed, notice two names for the same thing, compare two tasks, and choose the next question by what it would settle. Still rules and templates; no language model.

## Adding a task nobody listed

Early in each person's feed, after they confirm what the records say they do, one card asks: *"Is there something you do in this process that we have not asked about?"* They type a few words, or press **Nothing missing**.

- The new task belongs to the person's role and is marked as added by a person.
- It then gets the same questions as any other task, plus one more: where it is done (a system from the list, or outside any system).
- Colleagues in the same role are asked to confirm they do it too.
- A name already in use is turned away with a pointer: it is on your list already, or it belongs to another team so name your part.
- After adding one, the card comes back as "Anything else?", up to five per person.

> [!note] The one exception to one-write-per-card
> Adding a task writes two things: the task, and the edge tying it to the person's role. A task cannot exist here without someone who does it. Every other card still writes exactly one edge or property. See [[Question Feed#Each card writes one thing]].

## Two names for the same work

When two task names look alike, the people who do either one are asked: *"Are A and B the same piece of work?"*

- **Looking alike** is judged on words only: ignoring small words and endings, either one name's words all appear in the other, or the two share most of their words. "Send PO list" and "Send approved PO list" match; "Raise purchase order" and "Approve purchase order" do not. Two tasks where one hands off to the other are never asked about: they are steps, not names.
- **Same work only when every team that does either one says yes.** One team's yes is not enough across teams, the same rule as handoffs.
- **A single no keeps them apart for good**, and the question stops.
- **Nothing is deleted.** Both tasks stay stored. When read, they are folded into one: the name from the records stands for both, the other shows as "also called", handoffs on either show on the one, and two logged volumes are added together. The process map lists every pair that was asked about and what people said.

This is the entity-resolution step from [[Graph Model#Entity resolution]], for tasks only.

## Which takes longer

When a person gives two of their tasks the same time bracket, a card shows both names: *"Which usually takes longer?"* At most three per person, and it comes last.

It is a cross-check, not a measurement. If people's "longer" answers contradict the minutes they gave, the task's 1-3-1 page says so. It does not change any hours figure.

## Which card comes next

Cards are in tiers, and a tier is never overtaken from below:

1. A follow-up to the answer just given
2. A handoff a colleague is waiting to have confirmed
3. Confirming what the records say the person does
4. Anything missing?
5. Two names for the same work
6. Where the work goes next, and where it is done
7. Inputs: how long, how often, did it fail, and the five questions about the task
8. Which takes longer

Within the inputs tier, a card moves up when:

| Reason | Points |
| --- | --- |
| Its answer is still missing before the task can get a recommendation | +20 |
| Each task downstream of this one, up to five | +2 each |
| How often the task happens | up to +5 |
| Colleagues have answered it differently, so this answer breaks a tie | +15 |

When the first or last of these applies, the card says so to the person in one line.

**A question is dropped** once two colleagues have given the same answer and nobody has disagreed. Asking a third person would settle nothing. This applies to the five yes-or-no questions about a task; time and failure questions are still asked of everyone because each person's answer adds to an average.

This replaces the fixed order in [[First Build]] and is a simple version of the idea in [[Question Feed#Choosing the next card]]. The points are judgment calls, written down in one place (`rank` in `api/app/cards.py`) so they can be argued with.

## Simplified or missing

- **Name matching knows no acronyms or synonyms.** "PO" and "purchase order" do not match. It decides who gets asked, never the answer. A language model can now suggest such pairs; see [[AI Layer]].
- **Only tasks are merged**, not systems, roles or the things that move between tasks.
- **A wrong merge cannot be undone in the app.** Nothing is lost, but reversing it means changing the stored edge by hand.
- **A merged task can end up with two roles.** Cost and recommendation use the first one, from the records.
- **Typed task names are free text from respondents.** They are length-limited and shown as plain text, but nobody reviews them before colleagues see them.
- **The "which takes longer" answers do not feed the numbers.**
- **New systems cannot be added through the feed**, only picked from the list.

## Tested

37 automated tests pass against PostgreSQL 16. The 11 new ones cover: adding a task and the two writes it makes; the name rules; word-based matching; merging within a team, across teams, and a refusal; that nothing is deleted by a merge; when the pairwise card appears and the conflict it can flag; the tier order; cards that unblock a recommendation coming first; and dropping a question colleagues agree on while raising one they split on.

The new cards were also driven in a real browser as one respondent: a too-short name was refused with the card kept, a task was added, the merge question appeared and was answered, the comparison card appeared at the end, and the process map showed the merged task with its other name.

Not tested: the Docker images with these changes, a team large enough for the "two colleagues agree" rule to matter in practice, and how the matching behaves on a real organization's task names.
