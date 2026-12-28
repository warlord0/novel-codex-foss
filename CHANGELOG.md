# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Changed

- The Lore folder tree uses the daisyUI menu, with indent lines and no folder icons. Folders are renamed in place, the folder actions menu stays open while you use it, and each book remembers its selected folder in the browser. Menu dividers elsewhere are now thin lines
- **Breaking:** the author and publisher name in EPUBs is now the `AUTHOR_NAME` setting instead of a hard-coded name. Set it in `.env`, or EPUBs are generated without an author
- **Breaking:** the EPUB copyright page no longer hard-codes a CC BY-NC-SA licence, "all rights reserved" text or a link to realhero.uk. The licence text is the `BOOK_LICENSE` setting (default "All rights reserved.") and the promoted website is `AUTHOR_WEBSITE` (omitted if empty)
- Added `SECURITY.md`, and replaced the out-of-date `docs/development/contributing.md` with a root `CONTRIBUTING.md`
- **Breaking:** the Hugo export is now the **publish export**, and it writes to a fixed server folder instead of any path the caller supplies. The folder is `PUBLISH_DIR`, or `publish/` beside the database (`/data/publish` in the image); `compose.dev.yml` sets it to `/output/books`. `POST /api/v1/exports/hugo` is now `POST /api/v1/exports/publish` with no body, the `output_dir` and cover image folder inputs are gone, and the GraphQL `hugoExportStatus` / `HugoBookStatus` are `publishExportStatus` / `PublishBookStatus`. The files written are unchanged
- Licensed under the GNU Affero General Public License v3.0 or later (previously the README said MIT but no licence file existed). EbookLib, which builds the EPUBs, is itself AGPLv3+, so this is the licence the dependencies require. Adds the `LICENSE` file and the licence field in the package metadata
- Documentation brought up to date with the single-image deployment: the README quick start is now `docker compose up -d`; the installation, quick start, configuration, Docker and production guides describe the two compose files, the `data` volume, optional services, migrate-on-start and moving an existing database in; stale PostgreSQL, `API_HOST`/`API_PORT` and `LOG_LEVEL` instructions are gone. The `docs:export` script now uses `compose.dev.yml`
- The MCP server installs as a normal Python package and runs without Docker: `uvx --from ./mcp-server novel-codex-mcp`, configured by `NOVEL_CODEX_URL` (default `http://localhost:8000`; replaces `NOVEL_CODEX_API_HOST` / `NOVEL_CODEX_API_PORT`). The `novel-codex-mcp` console script pointed at a function that did not exist; it now works. `NOVEL_CODEX_API_TOKEN`, if set, is sent as a bearer token on every request, ready for when the API requires authentication. The Docker dev container remains for development
- Ollama and LanguageTool are optional in `compose.yml`: off by default, bundled with `--profile search` / `--profile spelling` (a one-shot `ollama-pull` fetches the embedding model), or pointed at your own server through `OLLAMA_BASE_URL` / `LANGUAGETOOL_URL` (`host.docker.internal` works for services on the host). `compose.dev.yml` no longer needs the external `ollama-net` / `languagetool_default` networks; per-machine wiring goes in a gitignored `compose.local.yml` (template: `compose.local.example.yml`)
- Alembic migrations flattened again: the ten revisions are replaced by one baseline (`e5a1c0b7d3f2`) generated from the schema the app actually runs against. The old chain had drifted from the models (ten tables differed in `NOT NULL` constraints, defaults and foreign-key order, because the app's startup `create_all` had created them). Existing databases need a one-off `alembic stamp e5a1c0b7d3f2 --purge`; a new `test_migrations.py` checks the chain against the models. The app no longer calls `create_all` on startup, so Alembic is the only author of the schema; the dev start script and `api-prod` now run `alembic upgrade head` before uvicorn

### Added

- Five more colour themes, each in light and dark: harbour, kestrel, orchid, rhubarb and thistle (from cortex-manager). Cards (novels, chapters, characters, lore) lift slightly and take the primary border on hover; the lift is skipped for users who prefer reduced motion
- A sample project (`python scripts/load_sample.py`): book 1 of the Real Hero series with its acts, cover, four characters and five world-building pages. The sample content is CC BY-NC-SA 4.0, separate from the AGPL code licence
- Owner login. There is one owner and no user accounts. The first start generates a password and prints it once in the server log (or uses `NOVEL_CODEX_PASSWORD`); the browser logs in for a 14-day session cookie, and **Account** in the navbar changes the password (which logs out other sessions) and creates the API token the MCP server and scripts send as `Authorization: Bearer`. Every route except login/status and the frontend files requires one or the other, including `/graphql`, `/uploads` and `/docs`. Passwords are stored as salted scrypt hashes, tokens as SHA-256 hashes, and repeated failed logins are throttled. `python scripts/reset_password.py` sets a new random password. Adds the `owner_auth` table (migration `f2b8d4a61c90`). **Breaking:** anything calling the API directly now needs a token; set `NOVEL_CODEX_API_TOKEN` for the MCP server
- Headless AI chapter drafting: a "Draft with AI" button streams a headless Claude Code subprocess's output live into the chapter editor over SSE, restricted to read-only MCP tools so nothing is written until the author reviews and clicks Insert; a companion "Revise Selection" mode targets just the highlighted passage instead of redrafting the whole chapter
- Temporal timeline system: chapters get an author-entered or AI-assisted relation to other chapters/events (after/before/during/concurrent/flashback/absolute day), solved into calculated story-day positions with cycle and conflict detection. New `/timeline/:projectId` Gantt view (per-book lanes, zoom, event landmarks, unplaced-chapter tray, conflicts panel), a timespan editor reachable from both the Gantt and an inline "Day N" badge in the chapter editor, 5 new MCP tools, and the `/map-timeline` skill for AI-assisted extraction
- Character name registry: a local spaCy NER scan flags reused/collided character names across a project's prose, upserted into a persistent table with a curatable "ignored" flag; `check_name_availability` (optionally across every project at once) and `search_name_registry` MCP tools, plus a keyboard-driven triage page (↑/↓/j/k navigate, `i` toggles ignored)
- `/brainstorm-lore` skill — compiles an extended brainstorming conversation into a filed lore document, checking for near-duplicates first
- `/new-novel` skill — scaffolds a new novel's pre-codex planning structure and git-inits it
- Book dedication pages: optional field on books, editable in the book modal, rendered as a centred page in the EPUB spine before chapter 1
- EPUB title pages now link to the author's free-download site before the copyright notice
- Breadcrumbs ("Project › Book" or "Project") shown when opening a chapter, lore document, or character, regardless of entry point
- Lore document archiving: an `is_archived` flag hides bulky or superseded documents from listings, browsing, search, and project export while keeping them fetchable by ID — safer than hard-delete, which the lore history trigger can't reliably back up. New archive/unarchive MCP tools; a "Show archived" toggle, dimmed cards, and a Restore action in the Lore tab
- `create_book`, `update_timeline_event`, `create_characters_batch`, `create_lore_documents_batch` MCP tools
- Tracked pre-commit hook blocking direct commits to `main`, enabled per-clone

### Fixed

- The container healthcheck polled `/docs`, which needs a login since owner login was added, so the container never reported healthy. It now checks the public `/api/v1/auth/status`
- Timeline lanes now sort by each book's earliest calculated story-day instead of raw database ID, so prequels/interludes written later land in their correct chronological position
- `recalculate_timeline` was O(n²) on chapter chains and could time out on larger projects — now O(n)
- `get_timeline`'s unplaced-chapters list and `set_chapter_temporal_marker` respectively now honour book/series scoping and no longer silently clear a marker's relation target on an unrelated patch
- `get_lore_document` auto-truncates oversized content instead of hard-failing the call, with explicit preview/length controls
- Several daisyUI 5 migration leftovers: double-border focus halo on form fields, dead search-highlight styling, off-centre avatar initials, and a broken top-nav layout
- Chapter editor text no longer runs edge-to-edge, and the live markdown preview now actually styles headings/bold/italic/strikethrough instead of applying dead CSS classes
- `ChapterHistoryModal`'s native browser confirm dialog replaced with the app's own confirmation modal
- svelte-check baseline cleared from 27 errors to 0, including a real bug where chapter content search matched only titles (filtering on a field that doesn't exist on the summary type)
- Timeline Gantt readability and correctness pass: bigger marks and zoom, per-book day scale instead of one scale skewed by the longest book, cross-book anchor-event bleed, and gap/cluster compression so a single flashback no longer crushes every other lane

### Changed

- Added `SECURITY.md`, and replaced the out-of-date `docs/development/contributing.md` with a root `CONTRIBUTING.md`
- Timeline day badges now format large offsets as weeks/months/years instead of raw day counts, with the exact day kept in the hover title

### Added

- `/backfill` Claude Code skill (`.claude/skills/backfill/`): audits a filesystem writing directory against the codex and syncs it in — classifies files by content (not paths), diffs against existing chapters/lore/characters, decides direction by which side changed since they diverged (flagging true conflicts instead of merging silently), proposes a plan for approval, then executes via the MCP write tools with a pre-run backup snapshot. Encodes the procedure proven on the war-torn pilot backfill

- `/outline-book` Claude Code skill (`.claude/skills/outline-book/`): the planning companion to `/write-chapter` — shapes a book's act/chapter structure with the user in conversation, then files one guide per chapter (consistent template: POV, cast, goal, beats, ends-with) plus a book overview into `Chapter Guides/<book>` in lore via the MCP write tools. Respects drafted chapters and their "As drafted" notes, updates existing guides with the concurrency guard instead of duplicating, and files nothing the user hasn't agreed to in proposal form

- `/write-chapter` Claude Code skill (`.claude/skills/write-chapter/`): encodes the drafting ritual so "let's write chapter 4" is a complete prompt — resolves the book, reads the chapter guide from lore (offering to write one if missing), absorbs the previous chapters for voice and continuity, pulls the cast and referenced lore, drafts to the guide's beats, files the prose via the MCP write tools, and updates the guide with what actually happened. Includes the safety rules: guarded updates via `expected_updated_at`, and no overwriting existing chapter content without confirmation

- MCP write tools — the AI can now write into the codex, not just read it (REVIEW.md 2.2 / 2.12 Route A): `create_chapter` (auto-appending sequence, computed word count), `update_chapter_content`, `create_lore_folder`, `create_lore_document`, `update_lore_document`, `create_character` (optional book link), `update_character` (unspecified fields preserved). All writes proxy the REST API so FTS/embedding indexes refresh and history triggers snapshot previous versions; update tools take `expected_updated_at` for optimistic concurrency so an open editor session is never clobbered. Write responses don't echo full content back (token efficiency)
- `lore_history` table + `store_lore_history` trigger (migration `383d1c1decc8`) — lore documents now get the same trigger-based version history as chapters and characters, plus `GET /api/v1/lore-history/` to read it
- MCP dev container now mounts `tests/` and ships pytest, so `docker exec novel-codex-mcp python -m pytest` works

- Database backups: `POST /api/v1/backups/` creates a transactionally-consistent snapshot via SQLite `VACUUM INTO` (safe while the app runs, and the right thing to point restic/rsync at now the DB uses WAL); `GET /api/v1/backups/` lists snapshots. `BACKUP_DIR` (default `<db dir>/backups`) and `BACKUP_KEEP` (default 7, oldest pruned) configure it; cron example in the production docs
- Project export: `GET /api/v1/exports/project/{id}/markdown` downloads a whole project as a zip of Markdown — chapters organised by book and act, the lore tree mirrored as folders, and one profile per character. A download button appears on project rows (hover) on the Projects page

- Global search palette (Ctrl+K / ⌘K, or the navbar Search button): one query fans out to the hybrid BM25 + semantic search endpoints across chapters, lore, and characters; grouped results show FTS match snippets (matched terms highlighted) or semantic previews; ↑/↓/↵ keyboard navigation; selecting a result opens it in the read modal with all occurrences of the query highlighted — from any page, no navigation required. Opened from inside a book's planner, the search scopes to that book's project by default; a chip in the input (or Tab) toggles between the project and everywhere

### Fixed

- History triggers broke every content-changing chapter/character save (500, `NOT NULL constraint failed: chapter_history.history_created_at`): the flattened baseline migration dropped the server-side `CURRENT_TIMESTAMP` default that the trigger inserts rely on. Restored via migration `096431fedc6e` (drops/recreates the triggers around the table rebuild — SQLite's `RENAME` re-parses triggers referencing the rebuilt table) and `server_default=func.now()` on the models
- Embedding background task no longer holds a write transaction across Ollama HTTP calls (cold model load could lock the DB for up to 60 s, failing editor saves with "database is locked") — chunks are embedded first, then written in one short transaction
- SQLite connections now use WAL journal mode, `synchronous=NORMAL`, and a 15 s busy timeout, so editor saves and background index tasks can safely overlap

### Added

- Editor autosave and draft protection in ContentModal (chapters, characters, lore):
  - Debounced server autosave (30 s after the last edit) for existing items — no modal close, subtle Saving…/Saved/Unsaved indicator next to the word count; each autosave produces a normal history snapshot via the existing DB triggers
  - localStorage draft mirror (2 s debounce) keyed per item — on reopening the editor after a crash/refresh, a banner offers to restore or discard the recovered draft; also covers not-yet-created items
  - `beforeunload` guard when unpersisted changes exist (and a synchronous draft flush so the mirror is current)
  - Cancel/Discard now rolls the server back to the content loaded at open when an autosave has persisted mid-session (the autosaved text remains in history); the dirty check compares full field signatures instead of the previous content-only heuristic
- `tiny-markdown-editor.d.ts`: `setContent` added and interfaces exported (fixes 2 pre-existing svelte-check errors; baseline 29 → 27)

### Changed

- Added `SECURITY.md`, and replaced the out-of-date `docs/development/contributing.md` with a root `CONTRIBUTING.md`
- Alembic migrations flattened: all 16 historical revisions replaced by a single baseline (`4584c8acbb46`) generated from the SQLAlchemy models, including the chapter/character history triggers. Existing databases were rebuilt in place to match the models exactly — this fixed legacy schema drift (foreign keys on `chapters.book_id`, `book_characters.book_id`, and `tag_books.book_id` wrongly referencing `tags.id`; orphan `version` columns on `characters`/`character_history`; ~25 columns nullable in the DB but `NOT NULL` in the models) and removed 92 orphaned `chapter_characters`/`book_characters` rows pointing at deleted characters/chapters. A previously invisible lore folder (`/`, dangling `parent_folder_id=0`) was re-rooted and is visible again. Embeddings, FTS index, and chapter history were preserved; pre-rebuild DBs kept as `*.pre-flatten.bak`
- `alembic/env.py` now honours `DATABASE_URL` (falling back to `alembic.ini`), so alembic always targets the same database as the app

### Added

- Projects page: collapse/expand state for project, series, and standalone-novels sections is now persisted in localStorage — collapsing a section survives a page refresh

- FTS5 full-text search with BM25 relevance ranking across chapters, lore documents, and characters (`GET /api/v1/fts-search/{chapters,lore,characters}`)
- `api/services/fts_search.py` — sync background index tasks (`index_*/delete_*`) and search functions; porter unicode61 tokenizer for stemming
- `api/routes/fts_search.py` — three endpoints returning `rank` (negative float; more negative = more relevant) and `snippet` with matched terms highlighted by `[[` and `]]`
- FTS tables created at startup alongside vec tables: `fts_chapters`, `fts_lore_documents`, `fts_characters` (all with UNINDEXED filter columns)
- `--fts` flag on `scripts/reindex_embeddings.py` — rebuilds all three FTS tables from primary DB without Ollama calls; included in the default no-flag run
- Background FTS index tasks wired into chapter, lore document, and character create/update/delete routes (same pattern as embedding tasks)
- Three new MCP tools: `fts_search_chapters`, `fts_search_lore`, `fts_search_characters` — available alongside the existing semantic search tools

### Fixed

- Semantic search over-fetch: when filtering by `book_id` or `project_id`, always scan the full 500-chunk budget instead of `min(k×20, 500)` — previously, the best match in the filtered project could be silently dropped before the Python-side filter ran if it fell outside the global top-N
- Svelte 5 HMR configuration: removed deprecated `vitePlugin.hot` option, replaced with `compilerOptions.hmr` (conditional on dev mode to suppress production build warning)

### Security

- API container upgraded from `python:3.11-slim` to `python:3.13-slim` — clears the majority of Python binary CVEs
- API container: `apt-get upgrade -y` added to Dockerfile to pull latest Debian security patches on build
- API container: merged consecutive `RUN` layers, added `--no-cache-dir`/`--no-cache` flags to pip and uv installs, upgraded pip before uv installation
- Frontend container: `apk upgrade --no-cache` added to all three Dockerfile stages (dev, builder, nginx) — clears Alpine libssl/libcrypto/musl CVEs
- Frontend: `browserslist` database updated via `npx update-browserslist-db@latest` in Docker build
- `Pillow` minimum version raised to `>=12.2.0` (was `>=10.0.0`) — fixes GHSA-pwv6-vv43-88gr, GHSA-whj4-6x5x-4v2j, GHSA-5xmw-vc9v-4wf2, GHSA-wjx4-4jcj-g98j
- `python-multipart` minimum version raised to `>=0.0.27` (was `>=0.0.6`) — fixes GHSA-pp6c-gr5w-3c5g, GHSA-mj87-hwqh-73pj
- Added `lxml>=6.1.0`, `mako>=1.3.12`, `idna>=3.15`, `jaraco.context>=6.1.0` to `requirements.txt` to pin transitive deps at patched versions
- `pytest` minimum version raised to `>=9.0.3` (was `>=7.3.1`) in `requirements-dev.txt`; added `wheel>=0.46.2` — fixes GHSA-6w46-j5rx-g56g, GHSA-8rrh-rw8j-w5fx
- `svelte` floor raised to `^5.55.7` (was `^5.43.13`) — fixes GHSA-9rmh-mm8f-r9h6 and three other medium CVEs
- `vite` floor raised to `^6.4.2` (was `^6.4.1`) — fixes GHSA-p9ff-h696-f583 (High), GHSA-4w7w-66w2-5vf9
- `postcss` floor raised to `^8.5.10` (was `^8.4.35`) — fixes GHSA-qx2v-qp2m-jg93
- npm `overrides` added for `cross-spawn ^7.0.5`, `minimatch ^9.0.7`, `devalue ^5.8.1` — fixes transitive High CVEs

### Added

- Drag-and-drop character import from `.md` and `.txt` files onto the Characters tab — drop one or more files to parse characters from `# Heading` sections (multiple characters per file supported)
- Intelligent name matching for character import: compares forename/surname tokens in any order, strips honorifics (Dr., Lord, Captain, etc.), matches against name, reversed-name, and aliases; confidence-scored (exact 100 → forename+surname 90 → alias 85 → surname 60 → forename 50)
- `CharacterImportReviewModal` — per-character review before committing: auto-defaults to Update (≥85% match) or Create New; segmented action buttons per row; searchable target-character picker; bulk "set all" shortcuts; summary badges (N new · N update · N skip)
- Drop-zone overlay on the Characters tab activates only for text files (image drops still fall through to portrait upload on individual cards); subtle toolbar hint on desktop
- New review modal style: `flex flex-col max-h-[90vh]` modal box, inline `✕` close button in header row, `flex-1 overflow-y-auto` scrolling content, `border-t` footer with summary badges and `btn-sm` actions

### Changed

- Added `SECURITY.md`, and replaced the out-of-date `docs/development/contributing.md` with a root `CONTRIBUTING.md`
- `ChapterImportConflictModal` updated to match the new review modal style — table replaced with card rows (border colour reflects chosen resolution), `modal-action` footer replaced with `border-t` summary footer, bulk buttons shrunk to `btn-xs`, `✕` close button added
- `CharacterFinderModal` updated to match: `md:h-screen` → `md:max-h-[90vh]`, absolute close button merged into inline header row, `modal-action` footer replaced with `border-t` style and `btn-sm` actions, selection count badge
- `AddCharacterToBookModal` updated to match: `md:max-h-[90vh]` height cap, subtitle added to header, fixed `lg:max-h-96` list replaced with `flex-1 overflow-y-auto`, `alert` selection count replaced with summary badge in `border-t` footer, `btn` → `btn-sm`

### Fixed

- Export book as Markdown from the PlannerPage export dropdown (`/api/v1/books/{id}/export/markdown`) — produces a single `.md` file with act/chapter structure
- Character portrait image upload/delete API (`POST/DELETE /api/v1/characters/{id}/portrait-image`) with validation (10MB limit, jpg/png/webp)
- Portrait pan/zoom editor on CharacterCard — drag to reposition, scroll to zoom, stored as `portrait_x`, `portrait_y`, `portrait_zoom` fields
- Character portrait shown in ContentModal character read view
- Cover pan/zoom editor in BookModal — drag to reposition, scroll to zoom within a fixed preview frame
- `cover_x`, `cover_y`, `cover_zoom` fields on books; NovelCard and NovelListItem apply position/zoom when rendering cover thumbnails
- Alembic migration for `cover_x/y/zoom` on books and `portrait_image/x/y/zoom` on characters
- Tab components extracted from PlannerPage: `ChaptersTab.svelte`, `CharactersTab.svelte`, `LoreTab.svelte`
- Age rating field on books (Amazon age ranges: 0–2, 3–5, 6–8, 9–12, 13–17, 18+) — stored in DB, editable in Book Modal, included in Hugo book metadata export
- Hugo series metadata now derives `rating` from the unique set of book age ratings in canonical order (e.g., "13-17, 18+"), falling back to the series-level rating field
- Description and genres fields now editable in Series Edit Modal (both create and edit forms)
- `ThemeSelector.svelte` — theme picker migrated from vanilla TypeScript to a Svelte component with reactive checkmark state
- Series Edit Modal now handles create mode (series=null) in addition to edit mode — project selector and cover image upload available on creation
- Delete button in Series Edit Modal with confirmation dialog (same UX as other delete flows)
- Hover-reveal pencil icon on series rows in grouped view to open Series Edit Modal
- Hover-reveal + icon on series rows to create a novel pre-filled with that series and project
- Hover-reveal + icon on project rows to create a series pre-filled with that project
- `BookModal` accepts `defaultSeriesId` prop to pre-populate series and project when creating a novel from a series row

### Changed

- Added `SECURITY.md`, and replaced the out-of-date `docs/development/contributing.md` with a root `CONTRIBUTING.md`
- Series `metadata.json` Hugo export: `genres` is now a JSON array (was always split, now explicitly documented)
- Series rating field removed from create/edit forms — derived automatically from book age ratings
- Grouped view hover buttons use named Tailwind groups (`group/series-row`, `group/project-row`) and `z-[1]` to work correctly above DaisyUI's checkbox overlay

### Removed

- `src/js/components/book-modal.ts` — dead code, superseded by `BookModal.svelte`
- `src/js/components/project-modal.ts` — dead code, superseded by `ProjectsModal.svelte`
- `src/js/components/modal.ts` — dead code, superseded by `ConfirmModal.svelte`
- `src/js/components/theme-selector.ts` — replaced by `ThemeSelector.svelte`
- `src/js/components/` directory and empty subdirectories — no longer needed
- Old `SeriesModal.svelte` (list/delete management UI) — replaced by the unified `SeriesModal.svelte` (renamed from `SeriesEditModal.svelte`)
- "Edit Series" option from settings gear menu — series management now via hover interactions
- "Create Novel" button from projects page toolbar — novels created via hover + on series rows

- Search highlight in ContentModal read mode: clicking a content-search result opens the chapter with all occurrences highlighted in amber, with a prev/next navigation bar in the header
- Edit mode match-count badge shown in the ContentModal header when opened from a content search result
- Diacritic-insensitive search throughout: searching "targoviste" now finds "Târgoviște", "Cu Chulainn" finds "Cú Chulainn", etc. — applies to both the backend content search and the frontend highlighting
- Drag and drop for lore documents - drag document cards onto sidebar folders or "All Documents" to move them
- Drag and drop for lore folders - move folders by dragging onto other folders or "All Documents" (root)
- Confirmation modal when moving lore documents and folders to prevent accidental moves
- Automatic title extraction from H1 headings for new lore documents (matches chapter behavior)
- Hugo export button on Projects page with configuration modal
- Hugo export API endpoint (/api/v1/exports/hugo) for publishing books to static site
- ACT separator pages in generated ePUBs with full-page centered styling
- ISBN, ASIN, and Goodreads ID fields in Book Modal (left column)
- Published Date and "Publish to website" toggle in Book Modal (right column)
- Series cover image upload support in Series Modal
- Cover images included in generated ePUBs

### Changed

- Added `SECURITY.md`, and replaced the out-of-date `docs/development/contributing.md` with a root `CONTRIBUTING.md`
- Planner header hides on downward scroll to maximise content area; reappears on upward scroll
- BookModal reorganized: ID fields (ISBN, ASIN, Goodreads) in left column, publishing fields in right column
- ePUB filename format now uses lowercase slugified title with zero-padded sequence (e.g., "01-book-title.epub")
- ePUB cover image lookup tries multiple paths to find cover files
- Lore folder editing now uses proper two-way bindings for folder names

### Fixed

- Content/title search toggle on mobile in ChaptersTab — search bar now accessible on small screens
- Navigation scrolls to the top of the page when switching between pages (projects ↔ planner), but preserves scroll position when switching tabs within the planner
- Removed deprecated `enableSourcemap` compiler option from `svelte.config.js` (source maps are always generated in current Svelte versions)
- Lore document move to root level now works (API uses `model_fields_set` to detect explicit null for `folder_id`)
- Lore folder creation/editing - clicking save tick now works (fixed two-way prop bindings)
- Hugo export not finding books with SQLite (changed `.is_(True)` to `== True` for boolean filter)
- Lore folder move to root level now works (API uses `model_fields_set` to detect explicit null)
- Svelte class directive parsing error with Tailwind opacity classes (e.g., `bg-primary/10`)

### Previously Added

- DELETE endpoint for books (/api/v1/books/{book_id}) with cover image cleanup
- ESLint configuration at project root with dependencies (eslint, globals, eslint-plugin-html)
- package.json at project root for ESLint dependencies
- Comprehensive test suite for characters CRUD operations (11 tests)
- Comprehensive test suite for series CRUD operations (9 tests)
- Comprehensive test suite for lore documents CRUD operations (10 tests)
- Comprehensive test suite for lore folders CRUD operations (10 tests)
- Tests for chapter and character history endpoints (2 tests)
- Test coverage now at 83.51% (exceeding 80% requirement)
- Code review document (REVIEW.md) with comprehensive analysis
- README.md with setup instructions and project overview
- .env.example file for environment variable configuration
- python-dotenv dependency for environment variable management
- aiofiles dependency (already used but not in dependencies)
- python-multipart dependency for file upload support
- psycopg[binary] dependency for PostgreSQL support
- Pillow dependency for image validation
- CHANGELOG.md to track project changes
- Docker-specific configuration examples in .env.example
- Frontend .env.example for VITE configuration
- Environment variables to compose.yml for API container
- VITE_API_URL configuration for Docker/production environments
- Content length validation for text/markdown fields (chapters, lore, characters)
- Structured logging with request ID tracking for backend debugging
- Request ID middleware that adds X-Request-ID header to all API responses
- Automatic retry logic with exponential backoff for transient API failures (network errors, 5xx errors)
- Global error handlers that show user-friendly notifications for unhandled errors
- ESLint configuration for frontend JavaScript linting with HTML template support
- Prettier configuration for consistent code formatting
- Ruff and Black configuration in pyproject.toml for Python linting and formatting
- npm scripts for linting (lint, lint:fix) and formatting (format, format:check)
- ESLint added to Trunk.io configuration for automatic linting in VSCodium
- VSCode/VSCodium settings for format-on-save and auto-fix on save
- Comprehensive test suite with pytest and pytest-cov for API testing
- Test fixtures and conftest.py for isolated test database (in-memory SQLite)
- VSCodium debug configuration with debugpy for running and debugging tests
- Test coverage requirement set to minimum 80% with HTML coverage reports
- Tests for character finder algorithm (11 tests covering detection, dialogue, aliases)
- Tests for file upload validation (11 tests covering security, size, format, corruption)
- Tests for project CRUD operations (8 tests)
- Tests for chapter CRUD and word count aggregation (10 tests)
- pytest-asyncio, httpx, and debugpy dependencies for testing infrastructure

### Previously Changed

- ESLint now runs from project root instead of frontend directory (fixes trunk linting)
- Database test fixtures now properly dispose of engine to prevent ResourceWarning
- Database configuration now uses environment variables instead of hardcoded values
- DATABASE_URL is now configurable via .env file
- SQLite connections now properly configured with check_same_thread=False
- Database engine includes pool_pre_ping for connection health checks
- CORS origins now configurable via ALLOWED_ORIGINS environment variable
- CORS configuration restricted to specific HTTP methods (GET, POST, PUT, DELETE, PATCH)
- CORS headers restricted to Content-Type and Authorization
- Removed API_HOST and API_PORT from .env (managed by uvicorn command line)
- Improved documentation for Docker and local development configuration
- Frontend MAX_IMAGE_SIZE increased from 5MB to 10MB to match backend
- Fixed Vite proxy target (removed duplicate /api path)
- Backend error handling now uses structured logging instead of print statements
- File deletion errors now properly categorized (PermissionError, FileNotFoundError, OSError)
- API client now retries failed requests up to 3 times with exponential backoff (1s, 2s, 4s)
- Client errors (4xx) are not retried, only server errors (5xx) and network failures
- Character finder magic numbers extracted to CharacterFinderConfig class for easier tuning
- All character detection thresholds and window sizes now configurable via constants

### Previously Fixed

- ESLint configuration errors when running from trunk (module not found issues)
- Missing DELETE endpoint for books that caused test_delete_book to fail (405 error)
- ResourceWarning about unclosed database connections in test suite
- Bug in chapter_history route: incorrect .version attribute (changed to .history_created_at)
- Bug in character_history route: incorrect .version attribute (changed to .history_created_at)
- Database file no longer tracked in git (removed from version control)
- .gitignore updated to exclude .env files and database files
- .gitignore updated to exclude uploads/ directory
- File upload security vulnerabilities addressed with comprehensive validation

### Removed

- Unused landing.js view (landing route redirects directly to projects)

### Security

- CORS configuration tightened for better security
- Database credentials can now be stored outside of code
- Image upload validation: file size (10MB), MIME type, extension, actual content, dimensions (5000x5000px)
- Text content length limits: chapters (10MB), lore (5MB), character descriptions (100KB)
- Proper image validation using Pillow to prevent malicious file uploads
- Better error handling for file operations with specific exception types

## Previous Changes

See git history for changes prior to 2025-11-06.
