---
title: Pilot Hardening
tags:
  - org-atlas
  - build
status: built-not-piloted
created: 2026-12-01
---

# Pilot Hardening

The sixth phase. It closes most of the list under [[Pilot Readiness#Not ready yet]]: who changed what, what happens to answers when records are corrected, how a wrong merge is undone, what a person can ask for about their own data, and how to put the app behind HTTPS.

## Administrators and the change log

| Who | Signs in with | Can |
| --- | --- | --- |
| Owner | The token in `ORG_ATLAS_ADMIN_TOKEN` | Everything, including adding and removing administrators |
| Named administrator | A token the owner created for them | Everything except managing administrators |

A named administrator's token is shown once, when it is created, and stored only as a hash, the same as personal links. Removing an administrator ends their open sessions at once and their token stops working. Nobody else's sign-in changes.

Every change an administrator makes is written to a **change log**: who, what, when, and the details that matter (which person, which task, which numbers went from what to what). The log never holds a token or a personal link. It is a page in the app, newest first.

Logged: signing in, creating a link, changing the notice, changing assumptions, Finance sign-off, importing, loading the sample, recording a walkthrough or shadow run, every request to the language model and every approval of its wording, separating a merge, downloading or deleting a person's answers, and adding or removing an administrator.

Not logged: reading a page, and the answers people give in the feed (those are in the map itself).

**Wrong tokens.** After 10 wrong administrator tokens in five minutes, from anyone, administrator sign-in pauses for everyone until the five minutes pass. People already signed in carry on. The pause is written to the change log.

## Updating an import

The Import page now asks what to do with what is there:

- **Update** (the default): for a newer export of the same process. Volumes, roles, costs, new tasks, new people and new handoffs come from the new files. Every answer, personal link, vote and task that people added is kept. A person or task missing from the new files is kept too and named in the result, since their answers still refer to them.
- **Start again**: what import always did. Deletes the graph, answers and links.

Both are still all-or-nothing: a file with a problem changes nothing.

## Undoing a merge

On the process map, each pair of names that people merged has a **Separate** button. Because merging never deleted anything ([[Smarter Feed]]), separating brings both tasks back with their own answers. The pair is then treated like one where someone said no: nobody is asked about it again.

## One person's data

On the People page, for each person:

- **Download**: a file with every answer they gave and when, the tasks they added, and the handoffs they reported.
- **Delete**: removes their answers, and also takes them out of the map. The time they gave is taken out of the average, their yes or no out of each tally, and anything worked out from those is worked out again from the votes that remain. A handoff only they reported, that nobody confirmed, is removed. A handoff they confirmed goes back to waiting for someone to confirm it. Their link stops working.

What stays after a delete: their line in the org chart and their volume in the system log, which are the organization's records rather than answers; and a task they added, which may be real work, with their name taken off it.

> [!warning] What delete does not reach
> Backups made before the delete, reports already downloaded, and the change log entry saying that the delete happened (which names the person but none of their answers).

## HTTPS

A second Compose file, `docker-compose.https.yml`, used on top of the main one:

- adds a Caddy proxy that serves the app on port 443 and obtains its own certificate for the name in `ORG_ATLAS_DOMAIN`
- sets the sign-in cookie to HTTPS only
- stops publishing the database, API and web containers on the host
- has no default administrator token or database password, and refuses to start without them
- loads no sample data

The README has the commands, and a one-line database backup.

## Existing databases

Earlier phases created tables on start and never changed them. This phase adds a column to an existing table, so there is now a small migration step that runs on start. It was run against a database left over from the previous phase and added the column without touching the data.

## Simplified or missing

- **Still no single sign-on.** Tokens and links only.
- **The owner token is one shared secret.** Whoever holds it can add administrators. The change log shows "Owner", not a person.
- **The wrong-token pause is shared by everyone**, so someone guessing can lock administrators out for five minutes at a time. It lives in memory, so it resets when the API restarts and assumes one API process.
- **The change log can be read but not exported**, and anyone with database access could alter it.
- **An update never removes anything.** A task or person dropped from the records stays until someone starts again.
- **Separating a merge cannot be reversed in the app.**
- **Backups are a command to run, not something scheduled.**
- **One process per database**, as before.
- **Individual answers are still stored against the person who gave them.** Delete and download exist now; whether to store them that way at all is still in [[Open Questions]].

## Tested

63 automated tests pass against PostgreSQL 16. The 10 new ones cover: a named administrator signing in and being refused the administrators page; removal ending their session; the change log's contents and that it holds no token or link; the wrong-token pause; the migration; an update keeping answers, links and added tasks while refreshing volumes; separating a merge; the download; and a delete taking votes out of averages, tallies, handoffs and tasks.

The new screens were driven in a real browser: adding an administrator, signing in as them, downloading and deleting a person's answers, the update choice on the Import page, separating a merged pair, the change log, and removal signing the administrator out.

Not tested: the HTTPS setup beyond checking that Compose combines the two files as intended. Caddy has not been run, no certificate has been issued, and the Docker images have not been built with these changes. The backup command has not been run either.
