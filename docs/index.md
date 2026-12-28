---
title: "Novel Codex"
---

A comprehensive novel writing management tool built with FastAPI and Svelte, designed for authors to organize and manage their writing projects.

## Features

### Project & Content Organization

- **Projects**: Top-level containers for your writing work
- **Series**: Group related books into series
- **Books**: Individual novels with metadata and cover images
- **Chapters**: Organize content with word count tracking
- **Acts**: Structure books into acts with chapter boundaries

### Character Management

- **Character Database**: Centralized character information across projects
- **Character Finder**: Intelligent detection of character mentions in chapters
  - Dialogue detection and context analysis
  - Name variations, titles, and aliases support
  - Presence scoring for featured vs. mentioned characters
- **Book & Chapter Linking**: Track which characters appear where

### Worldbuilding & Lore

- **Hierarchical Folders**: Organize lore documents in a tree structure
- **Markdown Documents**: Write detailed worldbuilding notes
- **Project-wide Access**: Reference lore across all books and chapters

### Tagging System

- **Flexible Tags**: Apply custom tags to books, chapters, characters, and series
- **Color-coded**: Visual organization with custom colors
- **Cross-entity**: Track themes, genres, or any custom categories

### Version Control

- **Chapter History**: Automatic versioning of chapter changes
- **Character History**: Track character description evolution
- **Rollback Support**: Review or restore previous versions

## Technology Stack

### Backend

- **FastAPI**: Modern Python web framework
- **SQLAlchemy**: ORM (SQLite)
- **Pydantic**: Data validation and serialization
- **Alembic**: Database migrations

### Frontend

- **Svelte 5 + TypeScript**: Reactive component framework
- **Vite**: Fast build tool and dev server
- **TailwindCSS + DaisyUI**: Utility-first styling
- **Marked**: Markdown rendering
- **Tiny Markdown Editor**: Lightweight editing

### Testing

- **pytest**: Python test framework
- **pytest-cov**: Code coverage reporting
- **httpx**: Async HTTP client for API testing

## Project Status

**Current Version**: 0.1.0
**Test Coverage**: 80%+
**Production Ready**: Yes, for single-user deployments

## Quick Links

- [Installation Guide](getting-started/installation)
- [Quick Start Tutorial](getting-started/quick-start)
- [Architecture Overview](architecture/overview)
- [API Documentation](architecture/api)
- [Contributing Guidelines](../CONTRIBUTING.md)

## Use Cases

Novel Codex is ideal for:

- **Authors** writing novel series with complex character relationships
- **Planners** who need detailed organization before/during writing
- **Worldbuilders** managing extensive lore and settings
- **Editors** tracking character appearances and consistency
- **Writing Teams** collaborating on shared story universes

## License

GNU Affero General Public License v3.0 or later. See the LICENSE file for details.
