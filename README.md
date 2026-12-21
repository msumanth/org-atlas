# Org Atlas

A system that maps how work actually gets done across an organization into a knowledge graph, then uses that graph to say what AI can automate, at what cost, and at what risk.

**Version 0.8.0.** Built for a first pilot, not yet piloted. It runs end to end on invented sample data, and can import a real process from CSV exports. Every cost and risk figure rests on assumptions that start as placeholders (editable in the app), and nothing has been tried in a real organization.

## How it works

1. **Seed** a graph of roles, tasks and systems from existing records (an event log, an org chart, written procedures, loaded cost per role).
2. **Ask** people short swipe-style questions, mostly yes or no, to confirm what the records suggest and fill the gaps. Each answer writes one thing to the graph. A handoff one person reports becomes a question for the person on the other side. The same cards collect what each task needs and produces, who signs it off and up to what amount, and who answers for it.
3. **Score** every task for automation potential, cost and risk, and roll tasks up to roles.
4. **Recommend** in 1-3-1 form: one problem, three options, one recommendation.

## Run it

With Docker, from the repository root:

```bash
docker compose up --build
```

That starts three containers: PostgreSQL, the API, and the web app. Then:

1. Open http://localhost:5173/admin and sign in with the administrator token. Locally it is `local-admin`. If port 5173 (or 8000, or 5433) is taken by another project, choose another before starting, for example `ORG_ATLAS_WEB_PORT=5180 docker compose up --build -d`, and open that port instead. `ORG_ATLAS_API_PORT` and `ORG_ATLAS_DB_PORT` work the same way.
2. Look at **Process map** and **Automation candidates**.
3. On **People and links**, create a link for Daniel and open it in a private window to answer the feed as him.

The first start loads the invented sample and answers the feed for every sample person except Daniel, so the result pages are filled in and his feed is left for you. The API's own docs are at http://localhost:8000/docs, and the database is reachable from your machine on port 5433 (user, password and database are all `orgatlas`).

| To | Run |
| --- | --- |
| Stop | Ctrl+C, or `docker compose down` |
| Start over with the same sample | `docker compose down -v`, then `docker compose up --build` |
| Start with the sample and no answers at all | `docker compose down -v`, then `ORG_ATLAS_SAMPLE=fresh docker compose up --build` |
| Start with an empty database | `docker compose down -v`, then `ORG_ATLAS_SAMPLE=none docker compose up --build` |

`down -v` deletes the database volume. Without it, your answers are kept between runs.

### Using it with a real team

The plain `docker compose up` serves HTTP with a default token, which is only for your own machine. For anything other people can reach, use the HTTPS setup. It adds a proxy that obtains its own certificate, keeps the database and API off the host's ports, and will not start without a token and a database password of your own:

```bash
export ORG_ATLAS_ADMIN_TOKEN="$(openssl rand -base64 32)"   # the owner's sign-in: keep it somewhere safe
export ORG_ATLAS_DB_PASSWORD="$(openssl rand -hex 24)"
export ORG_ATLAS_DOMAIN=atlas.example.com                    # must already point at this machine; ports 80 and 443 open
docker compose -f docker-compose.yml -f docker-compose.https.yml up --build -d
```

It needs Docker Compose 2.24 or newer. This setup has been checked only as far as Compose combining the two files; it has not been run end to end.

Then, signed in as the owner:

- **Add the other administrators** on **Administrators**, so each has their own token and the **Change log** shows who did what.
- **Import records**: an org chart and an event log or procedures list, mapping your column names to the fields it needs. A later, corrected export can be imported as an update, which keeps every answer. If the log also records when each step was started, map that column too: time per run is then measured from the log instead of asked.
- **Write the notice** on **People and links** before sending any links, and have Finance review and sign off the **Assumptions**.
- **Back up the database** on whatever schedule suits you: `docker compose -f docker-compose.yml -f docker-compose.https.yml exec -T db pg_dump -U orgatlas orgatlas | gzip > org-atlas-$(date +%F).sql.gz`

A person can ask for a copy of their answers, or to have them deleted; both are on **People and links**. What is and is not ready is listed in `docs/06 Build/Pilot Readiness.md` and `docs/06 Build/Pilot Hardening.md`.

### Optional: a language model

Everything works without one. With one connected, the **Language model** page can propose friendlier card wording, suggest task names that may be the same work, and the 1-3-1 page can draft an automation outline. A person approves or answers in every case. No model is built in and no model name is assumed; you choose both.

```bash
# A hosted model. Put the key in your shell, not in a file in this repository.
ORG_ATLAS_AI_PROVIDER=anthropic ORG_ATLAS_AI_MODEL=<model name> ORG_ATLAS_AI_KEY=<key> docker compose up --build

# Any server that speaks the OpenAI chat-completions API, including OpenAI itself
ORG_ATLAS_AI_PROVIDER=openai ORG_ATLAS_AI_MODEL=<model name> ORG_ATLAS_AI_KEY=<key> docker compose up --build

# A model on your own machine with Ollama: nothing leaves the machine, and no key is needed
ORG_ATLAS_AI_PROVIDER=openai ORG_ATLAS_AI_MODEL=<a model you have pulled> \
  ORG_ATLAS_AI_BASE_URL=http://host.docker.internal:11434/v1 docker compose up --build
```

What is sent to the model: task, role, department and system names, card texts, and combined answers. Never people's names, links, or who answered what. Details and limits are in `docs/06 Build/AI Layer.md`.

### Without Docker

You need Python 3.11+, Node 20+ and a local PostgreSQL 16 on port 5432. `bash scripts/dev.sh --demo` creates the sample database, installs dependencies, loads the sample and starts the API (port 8000) and the web app (port 5173, with live reload). Sign in at http://localhost:5173/admin with `local-admin`. `--fresh` loads the sample with no answers; no flag keeps what is in the database.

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
| `api/app` | FastAPI service: graph tables, sign-in, record import, card rules, analysis, optional language model |
| `api/seed/sample` | Invented procure-to-pay records used as the sample |
| `api/tests` | Tests, run against PostgreSQL |
| `web` | React app: feed, process map, candidates, 1-3-1 page, set-up pages |
| `scripts` | `dev.sh`, which starts everything without Docker |
| `docker-compose.yml` | The three containers: database, API, web app |
| `docker-compose.https.yml`, `deploy` | The HTTPS setup: a Caddy proxy in front, used on top of the main file |
| `CHANGELOG.md` | What each version added |
| `docs` | Design notes. An [Obsidian](https://obsidian.md) vault: open the `docs` folder as a vault and start at `Home` |

## Data

This repository holds only the design, the code, and invented sample data. No organization's records or answers are stored here.

## License

GPL-3.0. See `LICENSE`.
