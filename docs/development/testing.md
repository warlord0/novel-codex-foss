---
title: "Testing"
---

Novel Codex uses pytest for backend testing with 80%+ coverage requirement.

## Test Structure

Tests are located in `api/tests/`:

```text
api/tests/
├── conftest.py              # Fixtures and test setup
├── test_projects.py         # Project CRUD tests
├── test_books.py            # Book CRUD tests
├── test_chapters.py         # Chapter CRUD tests
├── test_characters.py       # Character CRUD tests
├── test_character_finder.py # Character detection tests
├── test_book_characters.py  # Book-character linking
├── test_series.py           # Series tests
├── test_acts.py             # Act tests
├── test_lore_folders.py     # Lore folder tests
├── test_lore_documents.py   # Lore document tests
├── test_file_uploads.py     # File upload security tests
└── test_history.py          # Versioning tests
```

## Running Tests

### All Tests

```bash
pytest
```

### With Coverage

```bash
pytest --cov=api --cov-report=html --cov-report=term-missing
```

View HTML report: `htmlcov/index.html`

### Specific Test File

```bash
pytest api/tests/test_characters.py
```

### Specific Test

```bash
pytest api/tests/test_characters.py::test_create_character
```

### Verbose Output

```bash
pytest -v
```

## Test Configuration

Configuration in `pyproject.toml`:

```toml
[tool.pytest.ini_options]
testpaths = ["api/tests"]
python_files = ["test_*.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]
addopts = [
  "--cov=api",
  "--cov-report=html",
  "--cov-report=term-missing",
  "--cov-fail-under=80",  # Minimum 80% coverage
  "-v",
]
```

Coverage omits:

- Test files
- Alembic migrations
- Virtual environments

## Test Database

Tests use an in-memory SQLite database for isolation and speed.

Setup in `api/tests/conftest.py`:

```python
@pytest.fixture
def test_db():
    # Create in-memory database
    # Yield session
    # Cleanup
```

Each test gets a fresh database.

## Writing Tests

### Basic Test Pattern

```python
def test_create_project(client):
    response = client.post(
        "/api/v1/projects/", json={"title": "Test Project", "description": "Test description"}
    )

    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Test Project"
    assert "id" in data
```

### Using Fixtures

Common fixtures from conftest.py:

- `client`: Test HTTP client
- `test_db`: Database session
- `test_project`: Pre-created project
- `test_book`: Pre-created book
- `test_character`: Pre-created character

Example:

```python
def test_add_chapter(client, test_book):
    response = client.post(
        "/api/v1/chapters/", json={"book_id": test_book.id, "title": "Chapter 1", "sequence": 1}
    )
    assert response.status_code == 201
```

### Testing Errors

```python
def test_get_nonexistent_project(client):
    response = client.get("/api/v1/projects/99999")
    assert response.status_code == 404
```

### Testing File Uploads

See `api/tests/test_file_uploads.py` for examples.

## Coverage Goals

Minimum 80% overall coverage required.

### Current Coverage

Check recent coverage: `pytest --cov=api --cov-report=term`

### Improving Coverage

Focus on:

- Edge cases and error handling
- Complex logic (character finder)
- File operations
- Database constraints

## Test Categories

### Unit Tests

Test individual functions and methods in isolation.

### Integration Tests

Test API endpoints with database interactions.

### Security Tests

Test file upload validation, injection prevention, etc.

See `api/tests/test_file_uploads.py` for examples.

## Continuous Integration

Currently no CI pipeline.

## Debugging Tests

### Print Debugging

```python
def test_something(client):
    response = client.post("/api/v1/endpoint", json={...})
    print(response.json())  # Will show in pytest output
    assert ...
```

Run with: `pytest -s` (to see print statements)

### Breakpoint Debugging

```python
def test_something(client):
    response = client.post("/api/v1/endpoint", json={...})
    import pdb

    pdb.set_trace()  # Debugger
    assert ...
```

### Verbose Failures

```bash
pytest -vv  # Extra verbose
```

## Best Practices

1. **One assertion per concept**: Test one thing at a time
2. **Use descriptive names**: `test_create_book_with_series` not `test_book1`
3. **Arrange-Act-Assert**: Clear test structure
4. **Independent tests**: Tests shouldn't depend on each other
5. **Use fixtures**: Reduce code duplication
6. **Test edge cases**: Empty strings, null values, large numbers
7. **Test errors**: Invalid input, not found, etc.

## Frontend Testing

Frontend tests are not yet implemented. Recommended setup:

```bash
cd frontend
npm install --save-dev vitest @testing-library/dom
```

## Next Steps

- [Development Setup](setup)
- [Contributing Guidelines](../../CONTRIBUTING.md)
