---
title: "Development Setup"
---

This guide covers setting up a development environment for contributing to Novel Codex.

## Prerequisites

- Python 3.13+ (or 3.9+)
- Node.js 20+
- Git
- uv (recommended) or pip

## Initial Setup

### 1. Fork and Clone

```bash
git clone https://github.com/warlord0/novel-codex-foss.git
cd novel-codex-foss
```

### 2. Backend Setup

```bash
# Create virtual environment and install dependencies
uv venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
uv pip install -e ".[dev]"
```

### 3. Frontend Setup

```bash
cd frontend
npm install
cd ..
```

### 4. Database Setup

Create or update the database schema with Alembic (the Docker setups do this on start):

```bash
cd api
alembic upgrade head
```

### 5. Git Hooks

The repo ships tracked hooks in `.githooks/` (a `pre-commit` hook blocks direct
commits to `main` — see [Contributing Guidelines](../../CONTRIBUTING.md)). Git
doesn't use them until you point it there, once per clone:

```bash
git config core.hooksPath .githooks
```

## Running in Development Mode

### Backend with Hot Reload

```bash
cd api
uvicorn main:app --reload
```

API available at: [http://localhost:8000](http://localhost:8000)

### Frontend with Hot Reload

```bash
cd frontend
npm run dev
```

Frontend available at: [http://localhost:5173](http://localhost:5173)

### With Docker

The development stack runs the API, the frontend and the MCP sidecar with live reload and applies migrations on start. See [Docker Compose](../deployment/docker#development-stack).

```bash
docker compose -f compose.dev.yml --profile dev up --watch
```

## Code Quality Tools

### Python Linting

Configuration in `pyproject.toml`:

```bash
# Run ruff linter
ruff check .

# Fix auto-fixable issues
ruff check --fix .

# Format code (ruff replaces black; trunk checks formatting with it)
ruff format .
```

Trunk runs ruff's format check on Python files, so install ruff on the host
at the trunk version:

```bash
uv tool install ruff==0.16.2
```

### JavaScript Linting

```bash
cd frontend

# Check code
npm run lint

# Fix issues
npm run lint:fix

# Format code
npm run format
```

## Database Migrations

### Creating Migrations

After modifying models in `api/models/__init__.py`:

```bash
cd api
alembic revision --autogenerate -m "Description of changes"
```

### Applying Migrations

```bash
cd api
alembic upgrade head
```

### Migration Tips

- Review auto-generated migrations before applying
- Test migrations on a copy of production data
- Include both upgrade and downgrade logic
- Document breaking changes

See `api/alembic/` for existing migrations.

## Running Tests

See [Testing Guide](testing) for detailed information.

```bash
# Backend tests
pytest

# With coverage report
pytest --cov=api --cov-report=html
```

## Development Workflow

1. Create a feature branch
2. Make changes
3. Run linters and formatters
4. Run tests
5. Commit with clear messages
6. Push and create pull request

## Debugging

### Backend Debugging

Add breakpoints in code:

```python
import debugpy

debugpy.listen(5678)
debugpy.wait_for_client()
```

Attach debugger on port 5678.

### Frontend Debugging

Use browser DevTools:

- Console for logs
- Network tab for API calls
- Sources for breakpoints

### Database Inspection

```bash
cd api
sqlite3 novel_codex.db

# List tables
.tables

# Query data
SELECT * FROM projects;

# Exit
.quit
```

## Environment Configuration

Create a `.env` file in project root:

```bash
DATABASE_URL=sqlite:///./api/novel_codex.db
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

See [Configuration Guide](../getting-started/configuration).

## Project Structure

See [Architecture Overview](../architecture/overview) for detailed structure.

## Common Issues

### Port Already in Use

Change ports in command line or config files.

### Database Locked

Close other connections to SQLite database.

### Module Not Found

Ensure virtual environment is activated and dependencies installed.

## Next Steps

- [Testing Guide](testing)
- [Contributing Guidelines](../../CONTRIBUTING.md)
- [Architecture Overview](../architecture/overview)
