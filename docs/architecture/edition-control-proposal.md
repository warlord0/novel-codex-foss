---
title: "Proposal: Published edition/version control"
---

**Status:** Complete. All 11 bites shipped on `feat/edition-control`: append-only edition tables, the chapter-delete history snapshot, `createEdition`/`editions`/`bookEditionDiff`, the additive `epub_generator.py` refactor + content-resolution helper + per-edition REST export, `Book.hasUnreleasedChanges`/`hugoExportStatus`, `export_to_hugo` resolving through each book's latest edition, `EditionsPanel.svelte`, the `ChapterEditor.svelte` save-time draft warning, and the `HugoExportModal.svelte` per-book bump preflight.

**Amendment (2026-08-15):** the original design (Decision 2 below) froze `Book.synopsis`/`dedication` into each edition and counted a front-matter change toward "needs a new edition." Real use immediately surfaced why that was wrong: fixing a synopsis typo on a published book flagged it as needing a bump despite the prose never changing — and worse, re-exporting a past edition after the fix kept showing the _old_, wrong synopsis, since it was frozen at `createEdition` time. Front matter is now never frozen at all: `synopsis_snapshot`/`dedication_snapshot`/`title_snapshot` columns were dropped (since folded into the baseline migration), `EditionDiff.frontMatterChanged` was removed, and every export (live or a specific past edition) always reads `Book.title`/`synopsis`/`dedication` live. An edition snapshots the manuscript (chapters/acts); it never snapshots marketing copy. The rest of this doc is left as originally written, for the history of how the design got here — read Decision 2 with this amendment in mind.

## Why

The author revises books over time and currently has no record of what a past published edition actually looked like. Today's workaround is hand-typing "Second Edition" into `Book.synopsis` — which doesn't record _which chapters_ changed, doesn't let you tell what a reader's bug report against "the second edition" actually looked like, and doesn't let you re-export that edition once the manuscript has moved on to a fourth.

The ask, in the author's own words: understand what changed since a previous edition (to judge whether a bump is warranted), make a published edition "virtually immutable," and be able to export e.g. the second edition even while the book is on its fourth — reusing the chapter history that already exists rather than duplicating content wholesale.

**Refined during design review:** EPUBs are the publish-facing artifact — they go to the Hugo site and to Amazon KDP — so they're the format that needs edition awareness. The plain Markdown zip export is a working/backup format only and never needs it. The intended authoring workflow is offline-first: chapters are drafted in markdown files, then pushed into the codex (via the MCP write tools/skills, e.g. `/write-chapter`) only after the author has already vetted them by hand. That push — or an online edit made directly in the app's editor — is what puts a book "ahead of" its last published edition. Hugo export is where that gets resolved: it should notice, per book, whether anything has changed since the last release and, if so, ask interactively whether to bump before publishing; if nothing changed, it republishes the existing edition as-is. A book that's ahead of its last release should still be exportable as a standalone EPUB — clearly labeled as a preview of the _next_, not-yet-released edition (useful for beta readers).

## Existing infrastructure this builds on

- **`ChapterHistory`** (`api/models/__init__.py:384-398`) is populated by a SQLite trigger, `store_chapter_history` (`api/alembic/versions/e5a1c0b7d3f2_baseline_schema.py`, `AFTER UPDATE ON chapters`), which inserts the chapter's OLD content immediately before an UPDATE overwrites it — but **only when `content` actually changed** (a title- or sequence-only edit does not produce a history row). Rows are append-only and ordered by `history_created_at`.
- **`generate_epub_from_book(db, book, cover_image_dir=None)`** (`api/utils/epub_generator.py:419`) is the manuscript assembler used by both the per-book EPUB export and, indirectly, the Hugo export. It queries `Chapter`/`Act` itself by `book_id` (lines 440-441); every downstream helper (`_add_chapter_to_epub`, `_add_act_separator_to_epub`, `_create_title_page`, `_set_metadata`) only reads a small, fixed set of attributes off whatever object it's handed — no further DB access happens inside them. That's what makes the refactor below low-risk.
- Per-book export routes live in `api/routes/books.py` (`export-epub` at line 179, `export-markdown` at line 208) as **plain REST**, deliberately not migrated to GraphQL during the recent full REST→GraphQL migration — binary streaming and blob download don't map cleanly onto a GraphQL response (see `archive/graphql-poc-proposal.md`, which documents exports as one of the intentionally REST-permanent surfaces). New edition-export endpoints should follow the same convention.
- **`resolve_delete_chapter`** (`api/graphql_app/resolvers.py:1557-1569`) currently just deletes and commits — there is no history snapshot on delete today, only on update. This is a real gap that has to close before an edition can honestly claim to be immutable (see Decision 1).
- **`resolve_timeline_conflicts`** (`api/graphql_app/resolvers.py:1018-1039`) is the resolver-shape template to follow: a handful of small collector functions composed into one typed result.
- No naming collision: "edition," "version," "release," and "immutable" appear nowhere in the app code today. (The `Tag`/`TagBook`/`TagChapter`/`TagCharacter`/`TagSeries` SQLAlchemy models still exist in `api/models/__init__.py`, but the feature itself was fully deleted — routes, schemas, and frontend — in commit `c096666`. These models are now orphaned dead code with zero live callers anywhere; unrelated to this feature, worth a separate cleanup pass, not touched here.)
- **`export_to_hugo(db, output_dir, cover_image_dir=None)`** (`api/utils/hugo_exporter.py:202`) is a single batch job: it queries every `Book` with `publish_to_web == True` and a non-null `series_id`, groups by series, and for each book calls `_export_book` → `_export_book_epub` → `generate_epub_from_book(db, book, cover_image_dir)` — i.e. it always uses **live** content today, with no per-book decision point. `HugoExportModal.svelte` is a single "Export" button that fires this whole batch in one call and reports aggregate stats (`books_exported`, `errors`) — there's no per-book interactivity in the UI today. Both need to change for the release workflow below.

## Proposed scope

**Data model** — one new Alembic migration adding three tables:

- **`editions`** — `id, book_id FK→books.id (cascade), edition_number int, label str?, notes text?, synopsis_snapshot text?, dedication_snapshot text?, title_snapshot str?, created_at`. Unique constraint on `(book_id, edition_number)`. `created_at` doubles as the "as-of" anchor timestamp used for content resolution below.
- **`edition_chapters`** — `id, edition_id FK (cascade), chapter_id int (no FK — same convention `ChapterHistory` already uses, since the live chapter may later be deleted), sequence int, title str, word_count int?`. Indexed on both `edition_id` and `chapter_id`.
- **`edition_acts`** — `id, edition_id FK (cascade), sequence int, title str?, description text?, starts_at_chapter int`.

These tables are a **frozen manifest, not a content copy** — `edition_chapters` deliberately has no `content` column. This is the "means of reference" the ask calls for: chapter body text is resolved dynamically at export time rather than duplicated at bump time.

**Content resolution rule.** To get chapter C's content as it stood when edition E was created: query `chapter_history` for the earliest row where `chapter_id = C AND history_created_at >= E.created_at` (ordered `history_created_at ASC, id ASC`, limit 1). If one exists, its `content` is exactly what was live at E's creation instant — the trigger snapshots the OLD content immediately before each overwrite, and history rows are never modified in place, so the first post-E snapshot necessarily captures whatever was continuously live from E until that edit. If no such row exists, the chapter hasn't been touched since E, so its current live `content` **is** the answer. This resolves the whole feature without duplicating a single word of prose.

Two things have to hold for this to be correct, and both are handled explicitly rather than assumed:

1. **History rows must never be pruned.** No such job exists in the codebase today, so this is true by absence rather than by guarantee. Document it as a load-bearing invariant directly in the `Edition`/`EditionChapter` model docstrings, so that if a retention job is ever proposed later, its author is forced to notice and first check `edition_chapters.chapter_id` before deleting anything. Don't build a defensive pruning guard now for a job that doesn't exist — that would be solving a problem that isn't there yet.
2. **Deleting a chapter must snapshot it first.** Otherwise a chapter that's referenced by an edition's manifest, deleted, and was never re-edited after that edition was created has no history row and no live row — its content is genuinely gone. See Decision 1.

### Decision 1 — chapter delete snapshots unconditionally, in application code

Change `resolve_delete_chapter` (`api/graphql_app/resolvers.py:1557`): before `db.delete(chapter_obj)`, if `chapter_obj.content is not None`, insert a `ChapterHistory` row copying the same columns the existing trigger copies (`chapter_id, sequence, book_id, title, content, word_count`).

This is unconditional — not gated on "is this chapter referenced by some edition" — because checking first costs a query for no real benefit: an unconditional snapshot is cheap, and it has the independent side benefit of making chapter deletion itself non-destructive, editions aside. It's application code rather than a new SQL trigger because chapter deletion in this codebase only ever happens through this one GraphQL mutation (REST chapter deletion was retired in the migration) — there's no multi-entry-point reason to push the logic into the DB layer the way the update trigger needed to.

### Decision 2 — front matter is snapshotted, title is not

`Book.synopsis` and `Book.dedication` get copied into the edition row at creation time, since they're legitimate content that changes between editions and `Book` has no history mechanism of its own — duplicating two small text fields is far cheaper than inventing a whole new history table and trigger just for `Book`. `title_snapshot` stays in the schema for consistency with the pattern, but the exporter never uses it by default — exports always render under the book's _current_, live title. A book that gets retitled while an old edition is re-exported under the old name is a rare enough edge case that it isn't worth a toggle in v1.

### Decision 3 — EPUB-only, and Markdown zip export is never edition-aware

Confirmed directly by the author: Markdown zip export is a working/backup format, not a publish destination, and should never need edition control — it stays exactly as it is today (always live content), permanently, not just deferred. EPUB is the only format that needs edition awareness, because it's what actually reaches readers, via two destinations: the Hugo site and Amazon KDP. Both are covered below (Hugo export becomes edition-aware; the plain per-book EPUB export remains available as a "current draft" preview, which is also what a KDP upload of unreleased work would use).

### Decision 4 — editions are append-only, no edit/delete mutation

No `updateEdition` or `deleteEdition` mutation in v1. If a mistake is made, the fix is a direct database action, not a general-purpose edit API — this keeps "virtually immutable" an honest property of the system rather than just a convention nobody violates yet.

## Release workflow: draft vs. released, without a mutable status field

The author's framing was that pushing a chapter to the codex (or editing one in-app) should "break" the book's edition into a draft stage, which then gets released when published to Hugo. The important design choice here: **"draft" is never written to the database as a status — it's a derived state**, computed by comparing live content against the latest `Edition`. This keeps `editions`/`edition_chapters`/`edition_acts` fully append-only (Decision 4 is untouched), and it falls out almost for free from the content-resolution rule above:

- **Released** — the book's live chapters/acts/front-matter are identical to what the latest `Edition`'s manifest resolves to. This is the state immediately after `createEdition` runs, and it stays true until something changes.
- **Draft (ahead of the last release)** — anything has changed since the latest `Edition` was created: a chapter edited, added, removed, reordered, or an act restructured. No explicit transition needs to happen for this — it's simply true the moment any of those changes lands, because it's evaluated by comparison, not by a flag someone forgot to flip.
- **No release yet** — the book has never had an `Edition` created. Treated the same as "draft," just with nothing to diff against (everything counts as new).

**As built:** `Book.hasUnreleasedChanges: Boolean!` (a new computed GraphQL field, no new column) does _not_ use a separate, cheaper check — it reuses `bookEditionDiff`'s own collectors directly (`_collect_chapter_diff`/`_acts_changed`, plus a direct front-matter comparison) and just asks whether any bucket is non-empty. The original plan was a two-tier design — a fast `updated_at`-based existence check for badges/warnings, falling back to the full diff only on demand — but a correct version of the "cheap" check turned out to need essentially the same queries anyway (added/removed chapters can't be detected from `updated_at` alone; a synopsis-only edit with no chapter changes needs its own comparison regardless). Building a second, subtly different code path to save a few small queries isn't worth the risk of the two checks disagreeing, at this app's scale (a personal library, not a high-traffic service) — see `_book_change_summary` in `resolvers.py`.

### Triggering the warning on save (online editing)

**As built:** `ContentModal.svelte` is a thin dispatcher onto `ChapterEditor`/`CharacterEditor`/`LoreEditor.svelte` (see `docs/architecture/wiki-links-and-editor-plan.md`'s decomposition), so the gate lives in `ChapterEditor.svelte`'s `handleSave` — the manual Save button (and its keyboard-shortcut equivalent, which calls the same function). Immediately before saving, it queries `editionsAPI.hasUnreleasedChanges(bookId)` fresh (not cached, so a book published from another tab/session while the editor was open is still handled correctly). If the book is currently clean, shows an interactive confirm — "This hasn't changed since the last published edition. Saving will start a draft ahead of the next edition — continue?" — before persisting. If it's already mid-draft, save proceeds silently.

**Autosave is deliberately not gated.** The editor's existing debounced autosave is silent background plumbing (protects against data loss, not an editorial checkpoint), and popping an unprompted confirm dialog mid-keystroke would be a worse experience than the draft transition going unannounced until the next manual save. In practice this means a chapter edited only via autosave (Save never explicitly clicked) won't trigger the warning — an accepted, narrow scope gap, not a design the diff/immutability guarantees depend on either way.

### The offline-markdown → codex push path gets no gate

Chapters authored offline and pushed into the codex via the MCP write tools (`/write-chapter` and friends) go through the same `updateChapter` mutation as an in-app edit, so they have exactly the same effect on `hasUnreleasedChanges` — no separate mechanism needed. But per the author's own description of the workflow, that push happens _after_ the author has already hand-vetted the content offline, so it's already a deliberate, approved action — it doesn't need a second interactive confirmation the way a casual in-app edit does, and MCP tool calls have no interactive UI to show one in anyway. As an optional, non-blocking nicety, `/write-chapter`'s final report could mention that the book is now ahead of its last release — left as a follow-up, not required for v1.

### Hugo export becomes edition-aware and interactive

This is the actual "release" moment. `export_to_hugo` changes to resolve every book through its **latest `Edition`** (via `resolve_edition_chapters_and_acts`) instead of live content — Hugo/KDP should only ever see released, immutable snapshots, never a half-finished draft. Concretely:

1. New query, **`hugoExportStatus: [HugoBookStatus!]!`**, scoped to exactly the books `export_to_hugo` would pick up (`publish_to_web == True`, non-null `series_id`). Per book: `{ bookId, bookTitle, seriesTitle, latestEditionNumber (nullable), hasUnreleasedChanges, chaptersChangedCount }` — this is the batched, purpose-built version of "run `hasUnreleasedChanges` (and, for books that need it, `bookEditionDiff`) across every eligible book at once," avoiding an N+1 round trip from the frontend.
2. `HugoExportModal.svelte` calls this on open and replaces today's single blind "Export" button with a per-book list: books with no changes show "Edition N — up to date, will export as-is"; books with changes show a summary and a per-book choice, **bump to Edition N+1** or **skip this book this run**; books with no edition yet must bump (there's nothing else to export) or be excluded from this run.
3. On "Proceed," the frontend fires `createEdition` for every book the author chose to bump, then calls the (now edition-aware) Hugo export. Declining a bump is not destructive — it just means that book republishes its existing latest edition unchanged (a no-op for that book, not an error), except for a book with zero editions, which is skipped entirely (nothing exists yet to export).
4. `_export_book`/`_export_book_epub` in `hugo_exporter.py` change to look up each book's latest `Edition`, call `resolve_edition_chapters_and_acts`, and pass the result plus `synopsis_override`/`dedication_override` into `generate_epub_from_book` — the same call shape the new REST export endpoint uses (see below). A book with no edition at all is skipped with a clear stats message rather than erroring.

### The plain per-book EPUB export stays exactly as it is — that's the draft preview

`GET /books/{book_id}/export-epub` needs **no backend change**: it already always exports live content, which is precisely the definition of "a preview of the next, unreleased edition." The only change needed is a UI label update — the button should read something like "Export Draft EPUB (unreleased)" rather than a generic "Export EPUB," so it's clearly distinct from exporting a specific past release (the new per-edition endpoint below) or the latest release (which is just: export the top row in the `EditionsPanel`'s list, no new endpoint needed for that either).

## Export-generator refactor (`api/utils/epub_generator.py`)

Additive and backward-compatible — every downstream helper only reads a fixed attribute set off whatever object it's handed, so the refactor is small:

1. Add two small dataclasses, `ResolvedChapter(sequence, title, content)` and `ResolvedAct(sequence, title, description, starts_at_chapter)`, matching exactly the attributes `_add_chapter_to_epub`/`_add_act_separator_to_epub` already read. No changes needed inside those functions — Python's duck typing means a dataclass with the right attribute names works exactly like the ORM object did.
2. Extract the two inline queries currently at lines 440-441 into `_resolve_live_chapters_and_acts(db, book)`.
3. Change `generate_epub_from_book`'s signature to:

   ```python
   def generate_epub_from_book(
       db: Session,
       book: Book,
       cover_image_dir: Path | None = None,
       chapters: list[Chapter] | list[ResolvedChapter] | None = None,
       acts: list[Act] | list[ResolvedAct] | None = None,
       synopsis_override: str | None = None,
       dedication_override: str | None = None,
   ) -> io.BytesIO:
   ```

   When `chapters`/`acts` are `None` — true for both existing callers, unchanged — fall back to `_resolve_live_chapters_and_acts`. `synopsis_override`/`dedication_override`, when set, feed `_create_title_page`/`_create_dedication_page`/`_set_metadata` in place of the live `book.synopsis`/`book.dedication`.

4. New module `api/utils/edition_resolver.py` — kept separate from `epub_generator.py` because it needs imports (`Edition`, `EditionChapter`, `EditionAct`, `ChapterHistory`) the generator otherwise has no reason to carry:

   ```python
   def resolve_edition_chapters_and_acts(
       db: Session, edition: Edition
   ) -> tuple[list[ResolvedChapter], list[ResolvedAct]]:
   ```

   Implements the content-resolution rule above per `EditionChapter` row. Act rows need no resolution — they're pure structure, already fully frozen in `EditionAct`.

The acceptance bar for this refactor: `api/tests/test_epub_generator.py`'s existing behavior must not change at all on the default (no override) path.

## GraphQL layer

Schema additions (`api/graphql_app/schema.graphql`), following the existing `ChapterHistory` type convention:

```graphql
type Edition {
  id: ID!
  bookId: ID!
  editionNumber: Int!
  label: String
  notes: String
  createdAt: DateTime!
}

type EditionChapterChange {
  chapterId: ID!
  title: String!
  wordCountDelta: Int!
}

type EditionDiff {
  chaptersAdded: [Chapter!]!
  chaptersRemoved: [EditionChapterChange!]!
  chaptersChanged: [EditionChapterChange!]!
  actsChanged: Boolean!
  frontMatterChanged: Boolean!
  wordCountDelta: Int!
}

type HugoBookStatus {
  bookId: ID!
  bookTitle: String!
  seriesTitle: String!
  latestEditionNumber: Int
  hasUnreleasedChanges: Boolean!
  chaptersChangedCount: Int!
}
```

Also add one computed field to the existing `Book` type: `hasUnreleasedChanges: Boolean!` — **not a new column**, resolved on the fly (see the "cheap existence check" above) by comparing the book's latest `Chapter`/`Act` `updated_at`/existence against its latest `Edition.created_at`; `true` if there is no edition at all.

- **`editions(bookId: ID!): [Edition!]!`** — ordered `edition_number DESC`, a flat resolver in the style of `resolve_chapter_history`.
- **`bookEditionDiff(bookId: ID!, sinceEditionId: ID): EditionDiff!`** — if `sinceEditionId` is omitted, diff against the most recent edition (or treat "no editions yet" as everything being new). The resolver composes `_collect_chapter_additions_removals`, `_collect_chapter_content_changes` (using the edition-resolver helper), `_collect_act_changes`, and `_collect_front_matter_changes` — the same collector-composition shape `resolve_timeline_conflicts` already uses. This is presented to the author as a decision aid before publishing — there is deliberately no automatic threshold-based bump; the author always decides when a change is significant enough.
- **`hugoExportStatus: [HugoBookStatus!]!`** — the batched preflight query for `HugoExportModal.svelte`, scoped to the same book selection `export_to_hugo` already uses (`publish_to_web == True`, non-null `series_id`). Composes the cheap check per book, and only computes `chaptersChangedCount` (a lighter derivative of the full diff) for books where the cheap check is `true`.
- **`createEdition(bookId: ID!, editionNumber: Int, label: String, notes: String): Edition!`** — auto-increments `editionNumber` when omitted (max existing + 1, or 1 for the first edition); rejects an explicit collision with a clear GraphQL error, following the existing `_not_found`-style validation pattern rather than surfacing a raw `IntegrityError`. Snapshots `Book.synopsis`/`dedication`/`title` and writes the `EditionChapter`/`EditionAct` manifest rows from the current live `Chapter`/`Act` query, all in one transaction. This is the **only** mutation that ever writes to `editions`/`edition_chapters`/`edition_acts` — there is no update or delete counterpart, so once a row exists it never changes.

## REST export endpoint

`GET /books/{book_id}/editions/{edition_id}/export-epub`, added to `api/routes/books.py` alongside the existing export routes (404 if the edition doesn't exist or belongs to a different book). Looks up the edition, calls `resolve_edition_chapters_and_acts`, then:

```python
generate_epub_from_book(
    db,
    book,
    cover_image_dir=...,
    chapters=resolved_chapters,
    acts=resolved_acts,
    synopsis_override=edition.synopsis_snapshot,
    dedication_override=edition.dedication_snapshot,
)
```

Same `StreamingResponse`/filename-sanitizing pattern as the existing routes, with `-edition-N` appended to the filename.

## Frontend

- `frontend/src/js/api/books.ts` — a thin `fetch()` helper for the new export URL, mirroring the existing pattern around lines 257-306.
- New GraphQL client calls for `editions`/`bookEditionDiff`/`createEdition`/`hugoExportStatus`/`Book.hasUnreleasedChanges`, following whatever pattern `chapter-history.ts` already uses for `chapterHistory`.
- **As built:** a new `EditionsPanel.svelte` component, opened from `PlannerPage.svelte`'s existing "Export" dropdown (a new "Manage Editions" item) rather than from `BookModal.svelte` — `BookModal` turned out to be a pure metadata edit form with no persistent per-book workspace, while `PlannerPage` is already where the export-epub/markdown actions and other per-book modals (`ChapterHistoryModal`) live, so it's the more natural home. Shows the `bookEditionDiff` summary (added/removed/changed chapter counts, acts/front-matter-changed flags, net word count) before confirming a "Publish New Edition" action, and lists past editions with a per-edition "Export EPUB" button. Renders the diff as a structured summary list rather than reusing `ChapterHistoryModal.svelte`'s line-level `diffLines` rendering — `bookEditionDiff` already returns discrete added/removed/changed buckets server-side, so there's no raw text to line-diff. The existing plain "Export EPUB" button (unchanged endpoint) is left as-is; per-edition export lives in the new panel instead of needing a relabel.
- `ContentModal`'s save handler gains the one-time interactive warning described above, gated on `Book.hasUnreleasedChanges` being `false` at save time.
- **As built:** `HugoExportModal.svelte` calls `hugoExportStatus` in an `$effect` keyed on `isOpen` (the component is mounted once by `ProjectsPage.svelte` and toggled via the prop, never remounted, so `onMount` wouldn't refire per open) and renders a per-book list above the existing output-directory form: up-to-date books show a badge, changed books show a chapter-count summary plus a `bump`/`skip` toggle (defaulting to `bump`). "Export" fires `createEdition` for every book still set to `bump`, then calls the unchanged `exportToHugo` REST endpoint. No special-casing needed for "exclude a never-published book" vs. "skip a book with an existing edition" — both are simply "don't call `createEdition`," and Bite 8's backend already does the right thing either way (skip entirely, or re-export the existing edition unchanged).
- Svelte 5 runes only (`$props`/`$state`/`$derived`/`$effect`), matching this project's convention throughout.

## Suggested build order

1. Migration + models (`editions`, `edition_chapters`, `edition_acts`) — no behavior change yet. Test: unique constraint, cascade-on-book-delete.
2. `resolve_delete_chapter` unconditional pre-delete snapshot. Ships independently — it closes a real data-loss gap on its own merits, before anything edition-specific exists. Test: deleting a chapter now leaves a `ChapterHistory` row.
3. `createEdition` mutation + `editions` query. Test: manifest rows match live state at creation time; duplicate `edition_number` is rejected.
4. Epub generator refactor (dataclasses, extracted helper, new optional parameters). Must produce zero behavior change on the existing `test_epub_generator.py` suite.
5. `resolve_edition_chapters_and_acts` + the REST export endpoint. The highest-risk correctness piece — needs explicit test coverage for: edited-after-edition (resolves historical content), never-edited-since (falls back to live content), deleted-after-edit-with-history, and deleted-never-edited (both of the last two should resolve correctly via step 2's snapshot).
6. `bookEditionDiff` query + resolver.
7. `Book.hasUnreleasedChanges` computed field + `hugoExportStatus` query.
8. Backend: `_export_book`/`_export_book_epub` in `hugo_exporter.py` refactored to resolve through each book's latest edition; skip-with-message for books with none.
9. Frontend: `EditionsPanel.svelte`, the publish flow, the diff display, the relabeled draft-export button.
10. Frontend: `ContentModal` save-time warning.
11. Frontend: `HugoExportModal.svelte` per-book preflight/bump UI.

## Verification

Extend `api/tests/test_epub_generator.py` (currently 20 lines) for the new optional parameters, asserting zero behavior change on the default path. New `api/tests/test_editions.py` covering `createEdition` (happy path and duplicate-number rejection), `bookEditionDiff` across no-prior-edition / unchanged / added / removed / edited-chapter / front-matter-only-change cases, `hasUnreleasedChanges` across the same cases, and the content-resolution function directly (edited-after / not-edited-since / deleted-after-edit / deleted-never-edited). Extend whatever existing test covers `resolve_delete_chapter` to assert the new pre-delete snapshot. New REST test for the edition export endpoint, alongside the existing export-epub test. New test for the refactored `export_to_hugo`: a book with no edition is skipped with a message, not an error; a book with an edition exports that edition's content even when live content has since diverged.

## Open questions / follow-ups

- Whether a retitled book should ever export an old edition under its old title — deferred per Decision 2; `title_snapshot` is captured but unused, so this is a small follow-up if it turns out to matter in practice.
- If a `chapter_history` retention/pruning job is ever proposed, it must consult `edition_chapters.chapter_id` before deleting any row for that chapter — flagged in the model docstrings, not enforced in code, since no such job exists yet.
- Whether `/write-chapter` (and the other authoring skills) should mention in their final report that a push left the book ahead of its last release — a small, optional courtesy, not required for v1.
- The orphaned `Tag`/`TagBook`/`TagChapter`/`TagCharacter`/`TagSeries` SQLAlchemy models (dead since commit `c096666` deleted the rest of the feature) are unrelated to this work but worth a separate cleanup pass.

## Critical files

- `api/models/__init__.py` — new `Edition`/`EditionChapter`/`EditionAct` models
- `api/alembic/versions/` — new migration for the three tables
- `api/graphql_app/schema.graphql` / `resolvers.py` — new types, queries (`editions`, `bookEditionDiff`, `hugoExportStatus`, `Book.hasUnreleasedChanges`), and the `createEdition` mutation
- `api/utils/epub_generator.py` — additive refactor (dataclasses, optional parameters)
- `api/utils/edition_resolver.py` — new, content-resolution logic
- `api/utils/hugo_exporter.py` — `_export_book`/`_export_book_epub` resolve through the latest edition instead of live content
- `api/routes/books.py` — new edition-export REST route, and the delete-snapshot change in `resolve_delete_chapter` (`api/graphql_app/resolvers.py`)
- `frontend/src/components/EditionsPanel.svelte` (new), `ChapterHistoryModal.svelte` (diff pattern reused), `HugoExportModal.svelte` (preflight/bump UI), `ContentModal` (save-time warning)
