#!/bin/env python

"""Export OpenAPI specification from FastAPI application."""

import json
from pathlib import Path

from main import app


def export_openapi_spec():
    """Export the OpenAPI specification to a JSON file."""
    openapi_schema = app.openapi()

    # Enhance the OpenAPI spec with additional metadata
    openapi_schema["info"]["title"] = "Novel Codex API"
    openapi_schema["info"]["description"] = """
Novel Codex provides a RESTful API for managing novel writing projects, books, chapters, characters, and lore.

## Features

- **Project Management**: Organize multiple writing projects
- **Book Organization**: Manage books, series, and collections
- **Chapter Management**: Write and organize chapters with word count tracking
- **Character Database**: Track characters with aliases and descriptions
- **Character Finder**: Intelligent detection of characters in chapter content
- **Lore Management**: Hierarchical folder structure for worldbuilding notes
- **Tagging System**: Tag books, chapters, characters, and series
- **History Tracking**: Version history for chapters and characters

## Authentication

Currently, there is no authentication system. All endpoints are publicly accessible.

⚠️ **Warning**: Not suitable for multi-user or public deployments without adding authentication.

## Response Format

All responses include an `X-Request-ID` header for debugging purposes.

### Success Response (200/201)
```json
{
  "id": 123,
  "field": "value"
}
```

### List Response (200)
```json
[
  {"id": 1, ...},
  {"id": 2, ...}
]
```

### Error Response (4xx/5xx)
```json
{
  "detail": "Error message"
}
```
"""
    openapi_schema["info"]["version"] = "0.2.0"
    openapi_schema["info"]["contact"] = {
        "name": "Novel Codex",
        "url": "https://github.com/warlord0/novel-codex-foss",
    }
    openapi_schema["info"]["license"] = {
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT",
    }

    # Add server information
    openapi_schema["servers"] = [
        {
            "url": "http://localhost:8001",
            "description": "Docker dev server (api service, compose.yml)",
        },
        {
            "url": "http://localhost:8001/api/v1",
            "description": "Docker dev server (API v1)",
        },
        {
            "url": "http://localhost:8000",
            "description": "Native (non-Docker) dev server",
        },
        {
            "url": "http://localhost:8000/api/v1",
            "description": "Native (non-Docker) dev server (API v1)",
        },
    ]

    # Add tags descriptions
    openapi_schema["tags"] = [
        {
            "name": "projects",
            "description": "Manage writing projects - the top-level organization unit",
        },
        {
            "name": "series",
            "description": "Manage series - collections of related books",
        },
        {
            "name": "books",
            "description": "Manage books including metadata and cover images",
        },
        {
            "name": "acts",
            "description": "Manage acts - organizational units within books",
        },
        {
            "name": "chapters",
            "description": "Manage chapters with content, word counts, and version history",
        },
        {
            "name": "characters",
            "description": "Manage characters with descriptions, aliases, and history tracking",
        },
        {
            "name": "character-finder",
            "description": "Intelligent character detection in chapter content",
        },
        {
            "name": "book-characters",
            "description": "Link characters to books with role information",
        },
        {
            "name": "chapter-characters",
            "description": "Link characters to specific chapters",
        },
        {
            "name": "tags",
            "description": "Organize content with a flexible tagging system",
        },
        {
            "name": "lore-folders",
            "description": "Hierarchical folders for organizing worldbuilding notes",
        },
        {
            "name": "lore-documents",
            "description": "Store worldbuilding notes and lore documents",
        },
        {
            "name": "chapter-history",
            "description": "Access historical versions of chapters",
        },
        {
            "name": "character-history",
            "description": "Access historical versions of characters",
        },
    ]

    # Export to file
    output_path = Path(__file__).parent / "openapi.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(openapi_schema, f, indent=2, ensure_ascii=False)

    print(f"✓ OpenAPI specification exported to: {output_path}")
    return output_path


if __name__ == "__main__":
    export_openapi_spec()
