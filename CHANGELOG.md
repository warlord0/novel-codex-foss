# Changelog

All notable changes to this project are documented in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). While the version is below 1.0, anything may change between minor releases.

## [Unreleased]

## [0.2.0] - 2026-12-30

### Upgrading

- **Breaking:** character portraits are removed. The migration that runs on start drops the `portrait_*` columns, so **back up the `data` volume first** if you have portraits you want to keep. Files already in `uploads/character-portraits` stay on disk and can be deleted by hand. The last release with portraits is `v0.1.1`

### Changed

- **Breaking:** removed character portrait images: the Portraits toggle, the card image and drop zone, the editor's portrait section, the upload and delete routes, and the `portrait_*` columns and GraphQL fields. The MCP character tools no longer return or accept portrait fields
- Choosing a theme sweeps the new one out in a circle from the theme button, using the browser's view transitions. It is skipped for people who ask for reduced motion and in browsers without view transitions
- Removed the GraphQL benchmark script and what only it used: the REST `GET /api/v1/lore-folders/` route, the dev-only `/ping` and `/debug/query-count` endpoints, and the cumulative query counter. The Server-Timing header stays
- The development compose services restart unless stopped, so they come back after a reboot

### Fixed

- The Create/Edit Novel, Series and Editions forms had labels beside some fields and above others, inputs of different widths, and a horizontal scrollbar, because they still used daisyUI 4 class names. Every label now sits above its field, inputs fill their column, and related fields are grouped
- Remaining daisyUI 4 class names across the frontend: the grid/list, Title/Content, Chapters/Characters and history compare button groups are now joined groups again, checkbox and toggle rows no longer use the old `label` classes, and the dead `*-bordered` classes are gone. `npm run format:check` now passes
- `POST /graphql` without the trailing slash returned 405 in the published image, because the frontend mount caught it. It now redirects to `/graphql/`
- The chapter, character and lore editors showed "0 words" until you typed. They now count the loaded text when they open
- Changing a character's role on the Characters tab no longer reloads the whole planner page and scrolls you back to the top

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
