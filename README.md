# Novel Codex

A novel writing management tool for organizing projects, books, chapters, characters, and lore.

![The Novel Codex library, grouped by series](docs/getting-started/library.png)

## Quick Start

You need [Docker](https://docs.docker.com/get-docker/) with Compose v2. Nothing else.

```bash
git clone https://github.com/warlord0/novel-codex-foss.git
cd novel-codex-foss
docker compose up -d
```

Open <http://localhost:8000>. The first start downloads the image, which takes a minute or two.

Your projects, uploads and backups live in the `data` Docker volume and survive restarts and updates. To update, run `git pull && docker compose pull && docker compose up -d`; database migrations are applied automatically. To build the image from this checkout instead, use `docker compose build`.

The first start prints a generated password, once, in the log: run `docker compose logs novel-codex` to find it, log in, and change it under **Account**. To choose your own, set `NOVEL_CODEX_PASSWORD` in `.env` before the first start. Lost it? `docker compose exec novel-codex python scripts/reset_password.py`. There is one owner and no user accounts; put it behind HTTPS if you expose it beyond your own network.

### Try it with a sample book

To look around with something in it, load the sample project (one novel with its acts, four characters and a few world-building pages):

```bash
docker compose exec novel-codex python scripts/load_sample.py
```

Delete the project in the app to remove it.

### Optional extras

- **Semantic search** (Ollama) and **spelling cross-checks** (LanguageTool) are off by default and can be bundled with a compose profile or pointed at servers you already run: [Docker Compose](docs/deployment/docker.md#optional-services).
- **Claude Code integration** lets Claude read and write your project through MCP tools. It runs on your machine without Docker: [MCP server quick start](mcp-server/README.md#quick-start).

More detail: [installation](docs/getting-started/installation.md), [configuration](docs/getting-started/configuration.mdx), [production](docs/deployment/production.mdx).

## Tech Stack

- **Backend**: FastAPI + Ariadne (GraphQL) + SQLAlchemy + SQLite
- **Frontend**: Svelte 5 + TypeScript + Vite + TailwindCSS + DaisyUI
- **Database**: SQLite. PostgreSQL support is paused: its driver is not installed.
- **Search**: SQLite full-text search, plus optional semantic search through Ollama and sqlite-vec

## Development

The Docker development stack has live reload for the API and the frontend and runs the migrations on start:

```bash
docker compose -f compose.dev.yml --profile dev up --watch
```

The frontend is at <http://localhost:5173> and the API at <http://localhost:8001> (docs at `/docs`). To run from source without Docker, see [development setup](docs/development/setup.md).

## API Documentation

In addition to the interactive API docs, you can generate enhanced static documentation using Redocly:

```bash
# Generate and build all documentation
npm run docs:all

# Or run individual steps:
npm run docs:export   # Export OpenAPI spec from FastAPI
npm run docs:validate # Validate the specification
npm run docs:build    # Build static HTML documentation
npm run docs:preview  # Preview in browser
```

The static documentation is generated in `docs/api-reference/index.html`.

## Features

- **Project Management**: Organize multiple writing projects
- **Book Organization**: Manage books, series, and collections
- **Chapter Management**: Write and organize chapters with word count tracking
- **Character Database**: Track characters with aliases and descriptions
- **Character Finder**: Intelligent detection of characters in chapter content
  - Dialogue detection
  - Context-aware scoring
  - Featured vs. mentioned distinction
- **Lore Management**: Hierarchical folder structure for worldbuilding notes
- **Tagging System**: Tag books, chapters, characters, and series
- **History Tracking**: Version history for chapters and characters
- **Cover Image Upload**: Book cover management

## Configuration

With Docker, settings go in a `.env` file next to `compose.yml` (copy `.env.example`):

| Variable              | Default              | Purpose                                 |
| --------------------- | -------------------- | --------------------------------------- |
| `PORT`                | `8000`               | Port on your machine                    |
| `NOVEL_CODEX_VERSION` | `latest`             | Image version to run, such as `0.1.0`   |
| `OLLAMA_BASE_URL`     | (empty, off)         | Ollama server for semantic search       |
| `AUTHOR_NAME`         | (empty)              | Author and publisher name in EPUBs      |
| `BOOK_LICENSE`        | All rights reserved. | Licence text in EPUBs                   |
| `AUTHOR_WEBSITE`      | (empty)              | Website promoted in EPUBs               |
| `OLLAMA_EMBED_MODEL`  | `nomic-embed-text`   | Embedding model                         |
| `LANGUAGETOOL_URL`    | (empty, off)         | LanguageTool server for spelling checks |

Running from source reads further variables (`DATABASE_URL`, `ALLOWED_ORIGINS`, `ENVIRONMENT`, `BACKUP_DIR`, `BACKUP_KEEP`); they are all described in the [configuration guide](docs/getting-started/configuration.mdx).

## Testing and linting

Run the checks inside the development containers:

```bash
docker compose -f compose.dev.yml --profile dev run --rm --no-deps api pytest
trunk check          # linting and formatting for the whole repository
```

Frontend tests are not yet implemented; use `npm run lint` and `svelte-check` in `frontend/`.

## Project Structure

```text
novel-codex/
├── api/                    # Backend FastAPI application
│   ├── routes/            # REST route handlers (uploads, search, exports, backups)
│   ├── graphql_app/       # GraphQL schema and resolvers (the primary API)
│   ├── models/            # SQLAlchemy models
│   ├── alembic/           # Database migrations (one baseline revision)
│   ├── services/          # Search, embeddings, spelling
│   ├── database.py        # Database configuration
│   └── main.py            # FastAPI application entry
├── frontend/              # Frontend Svelte 5 application
│   └── src/               # Components, API client modules, state, routing
├── mcp-server/            # MCP server for Claude Code (installable Python package)
├── docs/                  # Documentation site content
├── docker/                # Container entrypoint
├── Dockerfile             # Production image: API plus built frontend
├── compose.yml            # Run the app
├── compose.dev.yml        # Development stack
└── .env.example           # Settings template
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to set up, check and submit a change, and [SECURITY.md](SECURITY.md) for the security model and how to report a problem.

## License

Copyright (C) 2025-2026 Warlord.

Novel Codex is free software under the [GNU Affero General Public License v3.0 or later](LICENSE). You may use, modify and sell it, including commercially. If you run a modified version as a network service, the AGPL requires you to offer its users the source code of your modifications.

The sample book in [`api/sample/`](api/sample/real-hero/LICENSE.md) is not covered by the AGPL. It is © 2024 Paul Green, licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
