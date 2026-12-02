# Org Atlas

A system that maps how work actually gets done across an organization into a knowledge graph, then uses that graph to say what AI can automate, at what cost, and at what risk.

**Status:** first build. It runs end to end on invented sample data. Every cost and risk figure it produces rests on placeholder assumptions (see `api/app/assumptions.py`) and nothing has been tried in a real organization.

## How it works

1. **Seed** a graph of roles, tasks and systems from existing records (an event log, an org chart, written procedures, loaded cost per role).
2. **Ask** people short swipe-style questions, mostly yes or no, to confirm what the records suggest and fill the gaps. Each answer writes one thing to the graph. A handoff one person reports becomes a question for the person on the other side.
3. **Score** every task for automation potential, cost and risk, and roll tasks up to roles.
4. **Recommend** in 1-3-1 form: one problem, three options, one recommendation.

## Run it

With Docker, from the repository root:

```bash
docker compose up --build
```

That starts three containers: PostgreSQL, the API, and the web app. Then open:

| Page | Address |
| --- | --- |
| Question feed | http://localhost:5173/feed (add `?person=dan` to answer as someone else) |
| Process map | http://localhost:5173/map |
| Automation candidates | http://localhost:5173/candidates |
| API docs | http://localhost:8000/docs |

The first start loads the invented sample and answers the feed for every sample person except Daniel, so the result pages are filled in and his feed is left for you. The database is also reachable from your machine on port 5433 (user, password and database are all `orgatlas`).

| To | Run |
| --- | --- |
| Stop | Ctrl+C, or `docker compose down` |
| Start over with the same sample | `docker compose down -v`, then `docker compose up --build` |
| Start with the sample and no answers at all | `docker compose down -v`, then `ORG_ATLAS_SAMPLE=fresh docker compose up --build` |
| Start with an empty database | `docker compose down -v`, then `ORG_ATLAS_SAMPLE=none docker compose up --build` |

`down -v` deletes the database volume. Without it, your answers are kept between runs.

### Without Docker

You need Python 3.11+, Node 20+ and a local PostgreSQL 16 on port 5432. `bash scripts/dev.sh --demo` creates the sample database, installs dependencies, loads the sample and starts the API (port 8000) and the web app (port 5173, with live reload). `--fresh` loads the sample with no answers; no flag keeps what is in the database.

## Tests

The tests wipe the database they point at, so they refuse any database whose name does not contain `test`.

```bash
docker compose up -d db
docker compose exec db createdb -U orgatlas orgatlas_test
docker compose run --rm -e DATABASE_URL=postgresql+psycopg://orgatlas:orgatlas@db:5432/orgatlas_test api pytest
```

## Layout

| Folder | Contents |
| --- | --- |
| `api/app` | FastAPI service: graph tables, record import, card rules, analysis |
| `api/seed/sample` | Invented procure-to-pay records used as the sample |
| `api/tests` | Tests, run against PostgreSQL |
| `web` | React app: feed, process map, candidates, 1-3-1 page |
| `scripts` | `dev.sh`, which starts everything without Docker |
| `docker-compose.yml` | The three containers: database, API, web app |
| `docs` | Design notes. An [Obsidian](https://obsidian.md) vault: open the `docs` folder as a vault and start at `Home` |

## Data

This repository holds only the design, the code, and invented sample data. No organization's records or answers are stored here.

## License

GPL-3.0. See `LICENSE`.
