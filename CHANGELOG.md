# Changelog

Versions are 0.x until Org Atlas has been through a real pilot; 1.0.0 is reserved for that. Each version is a git tag. Fuller notes for each are in `docs/05 Log/Version History.md` and `docs/06 Build/`.

## 0.8.0 (2026-12-21) Things and sign-offs

- Cards for what each task needs and produces, suggested from names and neighbouring work, settled by the people who do the task
- Two names for one thing can be merged, and separated again by an administrator
- A Decision beside each task that needs sign-off: who signs it off, up to what amount, who signs off above that, and which tasks wait for it
- A number card for the amount
- Who answers for each task today, confirmed by the role named
- Every fact carries when it was first said, last changed and last agreed; old facts are flagged
- Departments are also nodes
- Task page lists the new facts with how each stands; Assumptions gain a stale-after setting and a currency label
- Eighteen competency questions as SQL, with tests for the six new ones

## 0.7.0 (2026-12-07) Time checks

- Event log import takes an optional start time; time per run is measured from it
- Workload check: stated time at logged volume against a working month
- Timer card in the feed, which can be put off until the task next comes up
- Analysis uses measured time where there is any, and says what each figure rests on
- Check 2 extended with time and workload

## 0.6.0 (2026-12-01) Pilot hardening

- Owner and named administrators, each with their own token
- Change log of every administrator change
- Administrator sign-in pauses after repeated wrong tokens
- Import can update in place and keep answers
- Separate two names merged by mistake
- Download or delete one person's answers
- HTTPS setup: `docker-compose.https.yml` with a Caddy proxy (not yet run)
- Existing databases migrated on start

## 0.5.0 (2026-12-01) Validation and reports

- Checks page: the five definition-of-done checks, computed or recorded
- Stated volume compared with each person's logged volume
- Walkthroughs and shadow runs; shadow-run errors charged to full automation
- Process guide
- Markdown reports for a task, the process and the guide

## 0.4.0 (2026-12-01) AI layer

- Optional language model (Anthropic, OpenAI-style servers, or local)
- Proposed card wording with administrator approval
- Suggested same-work pairs
- Drafted automation outline on the 1-3-1 page

## 0.3.0 (2026-12-01) Smarter feed

- People can add tasks
- Merging two names for the same work, without deleting either
- Comparison card
- Ranked cards; settled questions dropped

## 0.2.0 (2026-12-01) Pilot readiness

- Personal links and administrator sign-in
- First-run notice
- CSV import with column mapping
- Editable assumptions with Finance sign-off

## 0.1.0 (2026-12-01) First build

- Graph in PostgreSQL seeded from sample records
- Question feed, with two-sided confirmation of handoffs
- Automation score, options with payback, risk and blast radius
- Process map, candidates and 1-3-1 pages
- Docker Compose and `scripts/dev.sh`
