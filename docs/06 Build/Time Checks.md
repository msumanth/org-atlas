---
title: Time Checks
tags:
  - org-atlas
  - build
status: built-not-piloted
created: 2026-12-07
---

# Time Checks

The seventh phase. Until now the minutes people gave drove every hours and payback figure and were checked against nothing; [[Validation and Reports]] called this the largest gap between the checks and the numbers. This phase adds three ways to check them, two that ask nothing of anyone and one that asks for a measurement instead of an opinion.

## Where a task's time now comes from

| Order | Evidence | Needs | Used when |
| --- | --- | --- | --- |
| 1 | Start and finish times in the system log | Nothing from people | At least 5 logged runs have both times |
| 2 | Timings people took with the timer in their feed | A few taps while doing the task | At least 3 timings across everyone |
| 3 | What people said when asked | One tap | Nothing better exists |

The first that has enough behind it is the one the hours, payback and recommendation use. Both measured kinds take the **middle value**, not the average, so a few runs left open over lunch do not drag the figure up.

Every place that shows a time now says which kind it is. The 1-3-1 page reads, for example, "4.5 minutes, measured from 120 logged runs. People said about 10." A task still resting on estimates reads "by people's own estimate. Not measured."

## 1. Time from the log

The event log import takes one more column, optional: when work on the step **started**. The existing time column is when it finished. Where a row has both, the gap is how long that run took.

Left out, each with a count in the import result:

- rows that start after they finish
- rows over 12 hours from start to finish, which is not one sitting
- rows where both times are the same, which means the system did not really record a start

In the sample, the log times two tasks. One confirms what people said. The other shows "Receive invoice" at 4.5 minutes against the 10 people gave, and at that it no longer pays back: the sample now has two tasks worth automating, where estimates alone gave three.

## 2. The workload check

For each person: the time they gave for each logged task, multiplied by their own logged volume, against a working month (160 hours, editable on the Assumptions page).

> [!note] What it can and cannot show
> Only logged tasks count, so a low share proves nothing: the rest of the job is not in the log. A share over 100% does prove something: the times that person gave cannot all be right.

It needs no new data and no new question.

## 3. The timer card

A new kind of card: "Next time you do *this task*, time it." The person taps **Start timer** when they begin and **Stop and save** when they finish.

- It is asked only after the person has given an estimate for that task, so there is something to hold the timing against, and never for a task the log already times.
- It comes last in the feed, after every question that can be answered at a desk.
- Up to three timings per person per task.
- It is the one card that can be **put off**: "Later, when I next do it" moves on without recording anything, and it comes back on the next visit. "Don't ask me to time this" ends it for that task.
- The clock is kept on the person's device, so closing the page or locking the phone does not lose it, and the card stays in front until the clock is stopped. If saving fails, the stopped time is kept and can be saved again.
- A timing under 6 seconds or over 8 hours is refused as a mistake.

It still writes one thing: one timing on one task ([[Question Feed]]).

## Check 2, extended

Check 2 in [[Definition of Done]] ("what people say matches the system log") now has three parts on the Checks page:

| Part | Holds when |
| --- | --- |
| Volume | As before: nobody's stated volume is well off their logged volume |
| Time | No answer is two or more brackets away from the measured time, on any task that has measured time |
| Workload | Nobody's stated time exceeds a working month |

The time part uses the same brackets as the question (under 5 minutes, 5 to 15, 15 to 60, over an hour), and a bracket out counts as matching, the same rule as volume.

The page says how many tasks have measured time and that the rest are unchecked.

## Simplified or missing

- **A task with no measured time is still unchecked**, and check 2 can hold while that is true of most tasks. The page shows the count; nothing blocks on it.
- **Log time is elapsed time, not effort.** Start to finish includes interruptions, so it leans high. The middle value and the 12-hour cut reduce this; they do not remove it.
- **A timer is still self-reported.** Someone can start late or stop early. It measures one run that the person chose to time.
- **The minimums are judgment calls**: 5 logged runs, 3 timings, 12 hours, a bracket out counting as a match.
- **Measured time replaces stated time outright.** There is no blending and no confidence range.
- **The workload check assumes everyone is full time** at the one figure on the Assumptions page.
- **An update import that has no start column keeps the old measured times** rather than clearing them.
- **Putting a timer card off lasts for one visit.** There is no reminder when the person next does the task.

## Tested

76 automated tests pass against PostgreSQL 16. The 13 new ones cover: the sample's two timed tasks; measured time replacing stated time and being labelled; the minimums and the order of evidence; an import with a mapped start column and the three kinds of row left out; the time brackets; stated time held against measured time; the workload check and its assumption; when a timer card is offered; what a timing may be; declining; putting off and a running clock over HTTP; deleting a person's timings; and merged names sharing timings.

The timer was driven in a real browser at phone size: start, reload with the clock still running, stop and save, put off, show again, and a too-short timing refused. The Checks page and the 1-3-1 page were read back with the new figures.

Not tested: a real phone, a clock left running for hours or across a locked screen, and any real log with start times.
