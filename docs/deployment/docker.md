---
title: "Docker Compose"
---

Novel Codex has two compose files:

| File              | Purpose                                                              |
| ----------------- | -------------------------------------------------------------------- |
| `compose.yml`     | Runs the app: one container, one port, one data volume               |
| `compose.dev.yml` | Development stack with live reload, the debugger and the MCP sidecar |

## Prerequisites

- Docker Engine 24+
- Docker Compose v2 (`docker compose`, not `docker-compose`)

## Running the app

```bash
docker compose up -d
```

The image contains the API and the built frontend, both served on port 8000. On start it applies the database migrations, then launches the server. Open <http://localhost:8000>.

### Logging in

There is one owner. On the first start the server generates a password and prints it once in its log:

```bash
docker compose logs novel-codex
```

Log in with it, then choose a new one under **Account** (at least 12 characters; this logs out every other browser). To pick the password up front instead, set `NOVEL_CODEX_PASSWORD` in `.env` before the first start; it is only read when the account is created. If you lose the password, this prints a new one:

```bash
docker compose exec novel-codex python scripts/reset_password.py
```

Only salted hashes are stored. Sessions last 14 days, and repeated wrong passwords are slowed down. Serve it over HTTPS (a reverse proxy such as Caddy) if it is reachable beyond your own network, since the password is sent when you log in.

**API token.** The MCP server and scripts use a token instead of the password: create one under **Account > API token**, shown once, and set it as `NOVEL_CODEX_API_TOKEN` (see the [MCP server quick start](../../mcp-server/README.md#quick-start)). A token cannot change the password or make tokens. Replacing or revoking it never logs you out.

| Setting              | Default            | Purpose                                 |
| -------------------- | ------------------ | --------------------------------------- |
| `PORT`               | `8000`             | Port on your machine                    |
| `OLLAMA_BASE_URL`    | (empty, off)       | Ollama server for semantic search       |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Embedding model                         |
| `LANGUAGETOOL_URL`   | (empty, off)       | LanguageTool server for spelling checks |

Set them in the shell or in a `.env` file next to `compose.yml`; `.env.example` lists them with comments.

### Your data

Everything you create is stored in the `data` Docker volume, mounted at `/data` in the container:

- `novel_codex.db`, the SQLite database
- `uploads/`, uploaded images such as book covers
- `backups/`, snapshots made by the backup endpoint

The volume survives `docker compose down`, rebuilds and updates. Only `docker compose down -v` deletes it.

To make a backup, call the backup endpoint, then copy it out of the volume:

```bash
curl -X POST http://localhost:8000/api/v1/backups/
docker compose cp novel-codex:/data/backups ./novel-codex-backups
```

### Updating

```bash
git pull
docker compose pull
docker compose up -d
```

Migrations run on every start, so there is nothing else to do. Back up the volume first if the data matters, since a 0.x release can change the data layout.

Compose runs `ghcr.io/warlord0/novel-codex-foss:latest`. To stay on a version, set `NOVEL_CODEX_VERSION` (for example `0.1.0`) in `.env`. To run your own build of this checkout, use `docker compose build` and then `docker compose up -d`.

### Moving in an existing database

Copy a `novel_codex.db` from a source install into the volume while the app is stopped:

```bash
docker compose down
docker compose run --rm -v "$PWD/api:/import:ro" novel-codex \
  sh -c "cp /import/novel_codex.db /data/novel_codex.db"
```

A database that was last migrated before the migration history was flattened (December 2026) needs a one-off step before the first start, because the app cannot find its old revision. Take a backup first, then:

```bash
docker compose run --rm novel-codex alembic stamp e5a1c0b7d3f2 --purge
```

Then start normally with `docker compose up -d`.

## Publish export

**Publish export** on the Projects page writes every book that is marked "Publish to website", belongs to a series and has a published edition. The output is plain files, so a static site generator or your own script can import them:

```text
<series-slug>/
  metadata.json          series_title, genres, rating, description
  series.png             series cover, if there is one
  <book-slug>/
    metadata.json        series-title, num, title, ASIN, published_date, goodreads_id, rating
    synopsis.txt
    cover.png            plus cover.webp if a thumbnail exists
    01-<book-slug>.epub  the latest published edition
```

`ASIN` is written as `urn:AMAZON:<asin>`. Fields you have not filled in are empty strings. Existing files are overwritten; files for books you later unpublish are left in place.

The files go to `/data/publish` inside the volume. Copy them out with:

```bash
docker compose cp novel-codex:/data/publish ./publish
```

The folder is fixed by the server and cannot be chosen in the browser. To change it, set `PUBLISH_DIR` in the container's environment to a mounted folder that the container's user can write to.

## Optional services

Semantic search needs [Ollama](https://ollama.com); the spelling cross-check needs [LanguageTool](https://languagetool.org). Without them the app uses full-text search and the built-in spelling word list. Search results for semantic queries are simply empty.

### Bundled

```bash
docker compose --profile search --profile spelling up -d
```

Add these to `.env` so the app can find them:

```bash
OLLAMA_BASE_URL=http://ollama:11434
LANGUAGETOOL_URL=http://languagetool:8081
```

The `search` profile starts Ollama and downloads the embedding model once (`ollama-pull`). Semantic search covers content as it is saved. To index content that already exists, run the reindex script once the model is ready:

```bash
docker compose exec novel-codex python scripts/reindex_embeddings.py
```

### Your own

Point the URLs at servers you already run.

- **On the same machine**: use `http://host.docker.internal:11434` for Ollama. This only reaches services that listen on all interfaces. A LanguageTool published on `127.0.0.1` only is not reachable this way.
- **In another Docker project**: join its network with an override file, as in [`compose.local.example.yml`](https://github.com/warlord0/novel-codex-foss/blob/main/compose.local.example.yml), and use the container name in the URL.

## Development stack

`compose.dev.yml` mounts the source into the containers for live reload.

```bash
docker compose -f compose.dev.yml --profile dev up --watch
```

To avoid typing `-f` every time, set `COMPOSE_FILE=compose.dev.yml` in your shell.

| Service   | URL                                            |
| --------- | ---------------------------------------------- |
| Frontend  | <http://localhost:5173>                        |
| API       | <http://localhost:8001>                        |
| API docs  | <http://localhost:8001/docs>                   |
| API ReDoc | <http://localhost:8001/redoc>                  |
| Debugger  | port `5679` (maps to debugpy inside container) |

> The API is exposed on host port **8001** (mapped from container port 8000) to avoid conflicts with other local services on 8000.

### Services

#### `api`

- Built from `./api/Dockerfile`, with the source mounted at `/app`
- Applies the database migrations on every start, then runs uvicorn with reload
- SQLite database at `./api/novel_codex.db` (created on first run)
- Cover images and exports written to `./output/`

#### `frontend-dev`

- Vite dev server with HMR
- Proxies `/api/*` requests to the `api` container (internal network, port 8000)

#### `mcp-server`

A sidecar that Claude Code reaches with `docker exec`. It talks to the API over the internal network (`http://api:8000`). To use the MCP server without Docker, see its [quick start](https://github.com/warlord0/novel-codex-foss/blob/main/mcp-server/README.md#quick-start).

### Ollama and LanguageTool in development

Copy `compose.local.example.yml` to `compose.local.yml` (gitignored), adjust it for your machine, and add it to the command:

```bash
docker compose -f compose.dev.yml -f compose.local.yml --profile dev up -d
```

### Exporting the OpenAPI spec

The export script runs inside the `api` container:

```bash
docker compose -f compose.dev.yml exec api ./export_openapi.py
```

Or via the npm script from the project root:

```bash
npm run docs:export
```

### Stopping

```bash
docker compose -f compose.dev.yml --profile dev down
```
