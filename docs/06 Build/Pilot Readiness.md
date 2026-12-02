---
title: Pilot Readiness
tags:
  - org-atlas
  - build
status: built-not-piloted
created: 2026-12-01
---

# Pilot Readiness

The second phase: what it takes to point the [[First Build]] at a real team. Three things were added: sign-in, importing real records, and editable assumptions. It has still only ever run on invented data.

## What was added

### Sign-in

- **Respondents** open a personal link. No password. The link carries a random token; the database stores only its hash, so a copy of the database cannot be used to rebuild anyone's link.
- **A link is shown once**, when an administrator creates it. Replacing a link signs that person out everywhere, which is the remedy if one leaks.
- **Administrators** sign in with one shared token, set where the API runs (`ORG_ATLAS_ADMIN_TOKEN`).
- **Answers are recorded against the signed-in person.** There is no longer any way to answer as someone else.

### Who sees what

| | Feed | Result pages | Set-up pages |
| --- | --- | --- | --- |
| Person with a link | Their own | No | No |
| Administrator | No | Yes | Yes |

An administrator cannot answer the feed, and a respondent cannot see the process map or the candidates. This is a working default, not a settled policy; see [[Open Questions]].

### The first-run notice

Before their first question each person is shown a notice, written by an administrator, saying what the tool is for and how answers will be used. If the text changes, everyone is shown it again before they can continue. The People page warns while it is still unwritten.

This is the mechanism for the question raised in [[Question Feed#What respondents are told]]. The wording itself is still open.

### Importing real records

On the Import page an administrator uploads CSV exports and says which column holds each thing, since real exports never use our names. Columns are guessed where the names are recognisable.

| File | Needed | Fields |
| --- | --- | --- |
| Org chart | Yes | person id, name, role, department |
| Event log | One of these two | case id, activity, user, timestamp, system |
| Procedures list | One of these two | task, role, system, frequency |
| Loaded cost | No | role, hourly rate |

- **Nothing is changed unless every file reads cleanly.** Problems are reported by file and row number.
- **Things worth checking are listed, not hidden:** log users missing from the org chart, logged tasks nobody in the org chart performs, roles with no cost, frequencies it could not read.
- **An import replaces everything**: the graph, every answer and every link.

### Assumptions

The placeholder numbers moved from code to an Assumptions page: what each option frees and costs, the discount rate, the thresholds behind the recommendation, and the loaded rate per role.

**Finance sign-off** is recorded there by name and date. It feeds the fifth check in [[Definition of Done]], so that check is now real. Saving any change to the numbers clears the sign-off.

## Running a pilot, in order

1. Set a real administrator token and serve the app over HTTPS (see the README).
2. Import the org chart and whatever records exist for the chosen process. Read the warnings.
3. Write the first-run notice.
4. Enter or correct loaded rates; have Finance review the assumptions and sign off.
5. Create a link for each person and send it to them privately.
6. Watch the process map for disputed and one-sided handoffs as answers come in.

## Not ready yet

> [!note] Updated
> The struck-through items were dealt with in [[Pilot Hardening]].

- ~~**One shared administrator token.** No named administrator accounts, so no record of who changed what.~~
- **No single sign-on.** Personal links suit a small pilot; a wider rollout would want the organization's own sign-in.
- ~~**HTTPS is not set up by the containers.**~~ An HTTPS setup now exists; it has not been run.
- ~~**An import cannot be added to.** A corrected file means importing again and losing the answers collected so far.~~
- **One process per database.**
- ~~**No export of answers, and no way to delete one person's answers.**~~ Backups are still a command to run by hand.
- **Individual answers are stored against the person who gave them.** Administrators see only counts in the app, but anyone with database access can see who answered what.
- Everything under [[First Build#Simplified or missing]] other than sign-in still applies.

## Tested

26 automated tests pass against PostgreSQL 16. The new ones cover: the feed refusing anyone without a link or who has not read the notice; wrong and replaced links; only hashes being stored; who can reach which pages; an import with differently named columns and day-first dates; bad files being reported by row and leaving existing data untouched; and edited assumptions changing the payback and clearing the sign-off.

The same flow was also driven in a real browser: administrator sign-in, creating a link, opening it in a separate browser profile, the notice, answering by tap and by arrow key, recording a sign-off, changing an assumption, and importing two files with mapped columns.

Not tested: the Docker images with these changes, links opened on a real phone, uploads larger than a few kilobytes, and any real organization's export.
