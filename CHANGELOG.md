# Changelog

All notable changes to this project are documented in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). While the version is below 1.0, anything may change between minor releases.

## [Unreleased]

## [0.1.1] - 2026-12-28

### Changed

- The published image is built for both amd64 and arm64 (Raspberry Pi, Apple silicon, ARM servers). The frontend build stage runs on the build host rather than under emulation. A pull request that changes the Dockerfile, the Python requirements or the frontend dependencies now also checks that the image builds
- `compose.yml` now pulls the published image (`ghcr.io/warlord0/novel-codex-foss`) instead of building it, so the first start takes a minute rather than several. Update with `docker compose pull && docker compose up -d`; pin a release with `NOVEL_CODEX_VERSION` in `.env`. `docker compose build` still builds from the checkout

## [0.1.0] - 2026-12-28

First public release. The project had been developed privately before this, and that history is not included.

### Added

- **Library:** projects, series and books, with covers, synopses, dedications, genres, ISBN/ASIN and published dates. Group, sort and search the library, and export a whole project as Markdown
- **Writing:** acts and chapters in a Markdown editor, with autosave, word counts, per-chapter history, and `[[wiki links]]` to characters and lore
- **Characters:** profiles with aliases, roles and portraits, plus a character finder that detects who appears in a chapter
- **Lore:** nested folders of Markdown documents, tags, and archiving for documents you no longer want in listings
- **Timeline:** place chapters before, after or during each other, or on an absolute day, with calculated story-day positions and conflict detection, shown on a Gantt view
- **Editions:** record which version of a book was published, and export any past edition
- **Search:** full-text search throughout, a `Ctrl K` palette, and optional semantic search through Ollama
- **Spelling:** optional LanguageTool checks, with UK/US spelling conversion
- **Export:** EPUB per book (author, licence text and website come from `AUTHOR_NAME`, `BOOK_LICENSE` and `AUTHOR_WEBSITE`), and a publish export that writes covers, synopses, metadata and EPUBs to a folder
- **Backups:** on-demand database snapshots, keeping the newest `BACKUP_KEEP`
- **Owner login:** one owner password (generated on first start and shown once in the log, or set with `NOVEL_CODEX_PASSWORD`) and an API token for scripts. Sessions last 14 days, failed logins are throttled, and `python scripts/reset_password.py` sets a new password
- **MCP server:** lets Claude Code read and write your codex, installed as a normal Python package
- **Themes:** seventeen light and dark colour themes
- **Sample book:** `python scripts/load_sample.py` loads the first book of the Real Hero series, which is © Paul Green under CC BY-NC-SA 4.0 and not covered by the AGPL

### Deployment

- A single container serves the API and the built frontend on one port, with one `/data` volume for the database, uploads and backups. Database migrations run on start
- Ollama and LanguageTool are optional compose profiles (`search` and `spelling`), or point `OLLAMA_BASE_URL` / `LANGUAGETOOL_URL` at servers you already run
- Released images are published to `ghcr.io/warlord0/novel-codex-foss` on version tags

### Licence

- AGPL-3.0-or-later
