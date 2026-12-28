---
title: "Installation"
---

## Docker (recommended)

You need Docker Engine 24+ with Docker Compose v2. Nothing else is installed on your machine.

```bash
git clone https://github.com/warlord0/novel-codex-foss.git
cd novel-codex-foss
docker compose up -d
```

Open <http://localhost:8000>. The first start downloads the image, creates an empty database and applies the migrations. Later starts take seconds.

Everything runs in one container on one port. Your data (the database, uploaded images and backups) lives in the `data` Docker volume, so it survives restarts, rebuilds and `docker compose down`. Only `docker compose down -v` removes it.

| Task                    | Command                                                   |
| ----------------------- | --------------------------------------------------------- |
| Use another port        | `PORT=9000 docker compose up -d`                          |
| Update to a new version | `git pull && docker compose pull && docker compose up -d` |
| Stop                    | `docker compose down`                                     |
| View logs               | `docker compose logs -f novel-codex`                      |

Migrations run automatically on every start, so an update needs no extra step.

### Optional: semantic search and spelling checks

Both are off by default. Full-text search and the built-in spelling word list work without them.

- **Semantic search** needs an [Ollama](https://ollama.com) server with the `nomic-embed-text` model.
- **LanguageTool** cross-checks the spelling word list to avoid false hits such as character names.

Run them alongside Novel Codex, or point at ones you already have. See [Docker Compose](../deployment/docker#optional-services) for the setup.

### Connect Claude Code (optional)

The MCP server lets Claude read and write your project. It runs on your machine, not in Docker. See the [MCP server quick start](https://github.com/warlord0/novel-codex-foss/blob/main/mcp-server/README.md#quick-start).

## From source (development)

Use this to work on the code. Docker is still the easiest way to run the app; see [Docker Compose](../deployment/docker#development-stack) for the development stack with live reload.

### Prerequisites

- **Python**: 3.13+ (recommended) or 3.9+
- **Node.js**: 20+
- **npm**: 10+
- **uv**: Fast Python package manager (recommended)

### 1. Clone the Repository

```bash
git clone https://github.com/warlord0/novel-codex-foss.git
cd novel-codex-foss
```

### 2. Backend Setup

```bash
# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Create virtual environment and install dependencies (inside api/)
cd api
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
uv pip install -r requirements.txt -r requirements-dev.txt
cd ..
```

### 3. Database Setup

Create or update the database schema with Alembic. The app does not create tables itself, so this is required before the first start and after pulling a version with new migrations:

```bash
cd api
alembic upgrade head
```

### 4. Frontend Setup

```bash
cd frontend
npm install
```

## Verify a source install

### Backend

```bash
# From project root
cd api
uvicorn main:app --reload
```

Visit [http://localhost:8000/docs](http://localhost:8000/docs) to see the API documentation.

### Frontend

```bash
# From project root
cd frontend
npm run dev
```

Visit [http://localhost:5173](http://localhost:5173) to see the application.

## Common Issues

### SQLite Database Location

By default, the database is created at `api/novel_codex.db`. You can change this via the `DATABASE_URL` environment variable:

```bash
export DATABASE_URL="sqlite:///./my_database.db"
```

### Port Conflicts

With Docker, set `PORT` (see above). From source, if ports 8000 or 5173 are in use:

**Backend:**

```bash
uvicorn main:app --port 8001
```

**Frontend:**

```bash
npm run dev -- --port 5174
```

Or edit `frontend/vite.config.cjs` to set a permanent `server.port`.

### CORS Issues

If the frontend can't connect to the backend, ensure CORS origins are configured in `.env`:

```bash
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

## Next Steps

- [Quick Start Tutorial](quick-start)
- [Configuration Guide](configuration)
