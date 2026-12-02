# Org Atlas

A system that maps how work actually gets done across an organization into a knowledge graph, then uses that graph to say what AI can automate, at what cost, and at what risk.

**Status:** first build. It runs end to end on invented sample data. Every cost and risk figure it produces rests on placeholder assumptions (see `api/app/assumptions.py`) and nothing has been tried in a real organization.

## How it works

1. **Seed** a graph of roles, tasks and systems from existing records (an event log, an org chart, written procedures, loaded cost per role).
2. **Ask** people short swipe-style questions, mostly yes or no, to confirm what the records suggest and fill the gaps. Each answer writes one thing to the graph. A handoff one person reports becomes a question for the person on the other side.
3. **Score** every task for automation potential, cost and risk, and roll tasks up to roles.
4. **Recommend** in 1-3-1 form: one problem, three options, one recommendation.

## Run it

You need Python 3.11+, Node 20+, and a PostgreSQL 16 server (for example `brew install postgresql@16` on a Mac, or Docker).

The quick way, from the repository root:

```bash
bash scripts/dev.sh --demo
```

It creates the sample database if needed, installs dependencies, loads the sample records, and starts the API on port 8000 and the web app on port 5173. `--demo` also answers the feed for every sample person except Daniel, so the result pages are filled in and his feed is left for you. Use `--fresh` for the sample with no answers at all, or no flag to keep what is already in the database. Ctrl+C stops it.

Step by step instead:

```bash
# 1. Database (skip if you already run PostgreSQL; create a login and database
#    both called "orgatlas", password "orgatlas")
docker compose up -d

# 2. API, on http://localhost:8000
cd api
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m app.seed_import        # wipes the database and loads the sample records
python -m app.demo_answers       # optional: answers the feed for every sample person
uvicorn app.main:app --reload

# 3. Web app, on http://localhost:5173 (in a second terminal)
cd web
npm install
npm run dev
```

Then open:

| Page | Address |
| --- | --- |
| Question feed | http://localhost:5173/feed (add `?person=olga` to answer as someone else) |
| Process map | http://localhost:5173/map |
| Automation candidates | http://localhost:5173/candidates |

The API reads `DATABASE_URL` (default `postgresql+psycopg://orgatlas:orgatlas@localhost:5432/orgatlas`).

## Tests

The tests wipe the database they point at, so they refuse any database whose name does not contain `test`.

```bash
docker compose exec db createdb -U orgatlas orgatlas_test
cd api
DATABASE_URL=postgresql+psycopg://orgatlas:orgatlas@localhost:5432/orgatlas_test pytest
```

## Layout

| Folder | Contents |
| --- | --- |
| `api/app` | FastAPI service: graph tables, record import, card rules, analysis |
| `api/seed/sample` | Invented procure-to-pay records used as the sample |
| `api/tests` | Tests, run against PostgreSQL |
| `web` | React app: feed, process map, candidates, 1-3-1 page |
| `scripts` | `dev.sh`, which starts everything locally |
| `docs` | Design notes. An [Obsidian](https://obsidian.md) vault: open the `docs` folder as a vault and start at `Home` |

## Data

This repository holds only the design, the code, and invented sample data. No organization's records or answers are stored here.

## License

GPL-3.0. See `LICENSE`.
