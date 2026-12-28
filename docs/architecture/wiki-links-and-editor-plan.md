---
title: "Proposal: Wiki-style links, the CodeMirror question, and ContentModal decomposition"
---

**Status:** Complete. Both prerequisites (CodeMirror migration, `ContentModal.svelte` decomposition into `ChapterEditor.svelte`/`CharacterEditor.svelte`/`LoreEditor.svelte`) shipped first; wiki-links themselves (backend query, render-time resolution + click-to-navigate, CodeMirror autocomplete) shipped in four bite-sized commits on `feat/wikilinks`. See "Implementation (complete)" below for what actually landed and the real bugs live-data verification caught before they shipped.

## Why

Came up while scoping the wiki-links TODO item. Sizing that feature honestly surfaced two other decisions that aren't really separable from it: which editor library backs authoring (TinyMDE at the time), and whether `ContentModal.svelte` — the file any editor work has to land in — should be split up first. All three were documented together because the CodeMirror question changed the cost of wiki-links, and the ContentModal question changed the cost of the CodeMirror migration.

## Wiki-style links (finalized design)

Scope, per the original TODO item and confirmed in scoping discussion: links can be authored in lore document content and character descriptions only. Chapters can never contain a wikilink (source), but can be a wikilink target. **Render-only v1** — parse `[[...]]` at render time, resolve by lookup, no storage, no sync-on-save, no backlinks/hover-preview yet (both deferred, see below). This confirms the "render-only" fork this doc originally raised, over a stored link graph.

Two findings from scoping made naive `[[Title]]` → single-match resolution unsafe, and shaped everything below:

- **No uniqueness constraints anywhere**: `Character.name`, `LoreDocument.title`, and `Chapter.title` are all plain `nullable=False` columns with no `unique=True`/`UniqueConstraint`. Two lore docs, or a lore doc and a character, can legally share a title in the same project today. Ambiguity is a designed-for-permitted case, not an edge case.
- **No unified lookup endpoint**: confirmed still true — only per-type search exists (`searchChaptersByTitle`, a plain `characters(projectId)` list with no search field, `searchLore`). A new combined query is needed either way.

### Link syntax — two tiers

- **Free-typed** (covers all existing content, and anyone who prefers typing over autocomplete): bare `[[Title]]`, optionally prefixed `[[lore:Title]]` / `[[character:Name]]` / `[[chapter:Title]]`. Resolved by live title lookup at render time.
- **Autocomplete-inserted**: always fully specified, `[[type:id|Display Text]]` — e.g. `[[lore:42|Anti-Dave Ordnance Doctrine]]`. Resolved by direct type+id lookup — immune to title renames and to ambiguity, since it was disambiguated once at insertion time. Rendered output only ever shows the display text; the id is invisible except in raw markdown source.

### Resolution algorithm for free-typed links (no id given)

1. If a `type:` prefix is present, search only that type for an exact (case-insensitive, trimmed) title/name match within the project.
2. If no prefix, search the _same type as the document the link lives in_ first — a link inside a lore doc prefers a lore-doc match, inside a character description prefers a character match. This is what makes every existing hand-typed lore-to-lore link in the wild (e.g. `[[Dave's real weakness, real world physics]]` in the "Anti-Dave Ordnance Doctrine" lore doc) keep working with zero edits once this ships.
3. If no same-type match, fall back to searching the other two types (fixed order: lore → character → chapter).
4. Zero matches → render as a visually distinct **broken link** (non-clickable, e.g. dashed/muted). More than one exact match at the resolved type → render as a visually distinct **ambiguous link** (also non-clickable — v1 doesn't attempt a disambiguation picker; the fix is switching to autocomplete or adding a `type:` prefix, which the ambiguous styling should visually nudge toward).

### On IDs, and the UUID question raised while scoping this

Considered giving every entity a UUID (for a separate, future cross-database/caching need) and having autocomplete-inserted links carry that instead of the integer id. Decided against coupling the two: a bare UUID inline in raw markdown is uglier than an int, and the `id|Display Text` convention already means the _rendered_ output never shows the id either way, so UUID buys nothing wikilinks specifically need — its actual value (surviving cross-database copy/reimport) isn't something this app does today. Using the integer id now, but treating it as an **opaque string token everywhere in the link syntax/parser/resolver** (never assumed to be a small sequential int beyond the actual DB lookup), means a future UUID migration only changes what the resolver looks up by — not the link syntax, and not this feature's scope.

### Pieces

- **Backend**: one new GraphQL query, e.g. `wikilinkTargets(projectId: ID!): WikilinkTargets!`, returning `{id, title}` for lore docs, `{id, name}` for characters, `{id, title, bookId}` for chapters — the unified lookup that's never existed. **Deliberately unbounded, no `limit`/`skip`** — same reasoning as `loreDocuments`'s nullable-no-default `limit`: a defaulted/paginated cap here would silently break resolution and autocomplete past the page size, the exact bug class the original pagination-truncation issue and the 371-marker over-fetch bug both were. Powers both rendering and authoring from one fetch.
- **Parsing**: preprocess `[[...]]` spans into intermediate markup _before_ `renderMarkdown()` (`frontend/src/utils/markdown-render.ts`, `marked.parse()` → `DOMPurify.sanitize()`), so `marked` itself never needs to understand the syntax. New shared util, e.g. `frontend/src/utils/wikilinks.ts` (`parseWikilinks`, `resolveWikilink`, `renderMarkdownWithWikilinks`). DOMPurify's `ALLOWED_ATTR` needs whatever `data-*` attributes carry the resolved target through sanitization.
- **Resolution**: implemented client-side against the fetched `WikilinkTargets` index (algorithm above) — not a second network round trip per link.
- **Navigation**: `LoreEditor.svelte`/`CharacterEditor.svelte` add an event-delegated click handler on their rendered-prose container, reading `data-content-type`/`data-item-id` off resolved links and opening `ContentModal` — the exact `{contentType, itemId, mode: "read"}` shape `SearchPalette.svelte`'s `openItem()` already uses. No new navigation primitive; `ContentModal` already supports being opened for any item from anywhere.
- **Authoring**: CodeMirror 6 is in place now, so the autocomplete stretch-goal is no longer gated. New `@codemirror/autocomplete` dependency, new `frontend/src/js/codemirror/wikilink-autocomplete.ts` — trigger on `[[`, type-sectioned dropdown (Lore / Characters / Chapters) filtered client-side against the same pre-loaded index (not live-per-keystroke against the backend), inserts `type:id|Display Text]]` on selection. `createMarkdownEditor()` gets a new optional `wikilinkIndex` option; only the lore and character editor instances pass it, never the chapter one.

### Explicitly deferred past v1

- Backlinks / "Referenced in: N lore docs, M chapters" panel.
- Hover preview reusing `CharacterPopover` on link hover.
- A stored link table / sync-on-save / broken-link detection across the whole project.
- Any UUID migration (see above — not blocking, not in scope).
- A disambiguation picker UI for ambiguous free-typed links.

## Implementation (complete)

Landed in four bite-sized commits on `feat/wikilinks`, each independently verified before the next started:

1. **Backend**: `wikilinkTargets(projectId: ID!): WikilinkTargets!` in `schema.graphql`/`resolvers.py` — plain dict-returning resolver (same non-ORM-backed pattern `NameAvailabilityCheck`/the timeline computed views already established, no new `ObjectType` binding needed), deliberately unbounded. `api/tests/test_graphql_wikilinks.py` covers empty/populated projects, project-scoping, chapter-scoping via the `Book` join, and 150 rows of each type to confirm nothing truncates.
2. **Frontend parsing/resolution/rendering**: `frontend/src/utils/wikilinks.ts` (`parseWikilinks`, `resolveWikilink`, `renderMarkdownWithWikilinks`), `frontend/src/js/api/wikilinks.ts` (`getWikilinkTargets`), `frontend/src/types/wikilinks.types.ts`.
3. **Wired into the editors**: `LoreEditor.svelte`/`CharacterEditor.svelte` fetch the target index alongside their content and render with `renderMarkdownWithWikilinks`; a clicked resolved link opens a nested read-only `ContentModal` (event-delegated click handler, no new navigation primitive — `ContentModal` is simply imported into the two editors it's already the parent of, and Svelte/Vite resolve the circular reference fine since it's only ever instantiated inside a conditional block). `ChapterEditor.svelte` untouched.
4. **Autocomplete**: new `@codemirror/autocomplete` dependency, `frontend/src/js/codemirror/wikilink-autocomplete.ts` — triggers on `[[`, filters client-side against the same pre-loaded index (not live-per-keystroke), type-sectioned dropdown, inserts the fully-specified `[[type:id|Display Text]]` form. `createMarkdownEditor()` gained an optional `wikilinkTargets` param; both editors now fetch the index for edit mode too (previously read-mode-only), including for brand-new unsaved documents, awaited before the editor mounts so autocomplete is never silently unavailable on first open. New `buildAutocompleteTheme()` in `theme.ts`, following `buildSearchTheme()`'s exact daisyUI `--color-*` pattern, since the extension ships with no colors of its own.

### Two real bugs caught by dry-running against every live `[[...]]` link in the database, not synthetic data

Before wiring autocomplete, the resolution algorithm was run against every actual `[[...]]` occurrence across every project in the real (dev) database — 29 links total, all in project 1. This surfaced two genuine bugs the design hadn't anticipated:

- **Wrapped markdown lines**: a hand-typed link can span a line break in the source (`[[Dave's real\nweakness, real world physics]]`), leaving a literal newline in the parsed title that a plain `.trim()` doesn't remove. Fixed by collapsing all whitespace runs to a single space before comparing _and_ before display (`normalizeTitle()` in `wikilinks.ts`).
- **Character name order**: characters are stored `"Surname, Forename"` in this app (same convention `services/name_registry.py`'s `surname_and_forename_tokens` already parses), but a hand-typed link naturally reads `"Forename Surname"` — confirmed against a real character, `"Mitchell, Sarah"`, linked as `[[Sarah Mitchell]]`. Added a deterministic (not fuzzy) name-order-swap check for characters specifically (`characterNameVariants()`) — either the stored form or the swapped form has to match exactly, no scoring/edit-distance involved.

After both fixes: **28 of 29** real links resolve correctly with zero content edits. The one remaining case is a genuine content-data issue, not a code bug: a lore doc titled with a Unicode non-breaking hyphen (U+2011) in "Anti‑Materiel," where the link text uses a plain hyphen — visually identical, different character. Deliberately left unresolved rather than papered over with confusable-character folding, which would have been real scope creep (Unicode confusables are a much bigger topic than this feature, and folding them risks false-positive matches in the other direction).

### Verified

Backend: `pytest` 284 passed (279 + 5 new). Frontend: `svelte-check` 0 errors, `eslint` clean across every changed file and the whole `src` tree (no new warnings introduced anywhere outside the changed files). Live-verified against the real dev database throughout, not just type-checked — see the dry-run findings above.

## TinyMDE vs. CodeMirror (done — kept for the record)

Checked TinyMDE's actual API (`frontend/src/tiny-markdown-editor.d.ts`): `getContent`/`setContent`/`getSelection`/`setSelection`/`paste`/a `change` event. No decorations, no marks, no autocomplete hooks, no diagnostics API. It also fully re-renders its own DOM on every keystroke, so hand-injecting overlays on top of it doesn't survive.

This mattered for two separate features, not just one:

- **Wiki-link authoring**: `@codemirror/autocomplete` is built for exactly "trigger on `[[`, show filtered title matches, insert on selection" — the standard wiki-link UX (Obsidian, Roam). Without it, wiki-links on TinyMDE would have been the render-only version above with no assist: type blind, find out if it resolved after saving.
- **LanguageTool inline checking** (separate earlier discussion, `frontend`/LanguageTool spelling-halo work): `@codemirror/lint` is built for inline diagnostics — squiggly underlines, hover tooltips, click-to-fix. Same gap on TinyMDE.

Both features wanted the same underlying decoration/diagnostic infrastructure. That was the actual argument for CodeMirror: not "wiki-links needs it" in isolation, but "two features want it, so the migration pays for itself once instead of never."

**The cost was real and wasn't undersold.** The integration _shape_ didn't change — CodeMirror is framework-agnostic/imperative like TinyMDE, mounts to a DOM node the same way. What was actually expensive:

- Porting TinyMDE's live-preview formatting (bold/italic/heading styling while typing — see `.TMStrong`/`.TMEm`/`.TMH1`–`.TMH6` handling in `main.css`) onto `@codemirror/lang-markdown`.
- `ContentModal.svelte`'s AI "revise selection" feature depended on TinyMDE's row/col selection coordinates (`rowColToOffset`, `handleReviseSelectionClick`) — needed re-deriving against CodeMirror's own selection/position API. (Moot now — AI drafting/revise-selection was dropped, not ported, during the migration; see `TODO.md`'s Editor section.)

### Theming

Confirmed this rides the app's existing theme mechanism rather than needing a parallel one. Theme switching is `document.documentElement.dataset.theme = theme` (`ThemeSelector.svelte`) — a single `data-theme` attribute on `<html>`; daisyUI's `[data-theme="..."]` blocks in `main.css` redefine the same `--color-*` custom property names per theme (light/dark/dim/nord/tokyonight/norddark/claude). No JS re-render happens anywhere on a theme change — the browser's cascade re-resolves every `var(--color-*)` reference on the page.

CodeMirror's two theming APIs both accept literal CSS values, so they accept `var(--color-*)` references the same way:

- `EditorView.theme({...})` for editor chrome (background, gutter, selection, cursor).
- `HighlightStyle`/`syntaxHighlighting` (from `@codemirror/language`) for markdown token colors (headings, emphasis, links, code spans).
- Later, `@codemirror/lint`'s diagnostic styling (`var(--color-error)` for underlines/gutter marks) follows the same pattern, so a future LanguageTool inline-checking feature inherits theming for free too.

One small custom theme module references the existing variables — not a prebuilt CM6 theme package, which would hardcode its own palette instead of following the active daisyUI theme.

## ContentModal.svelte decomposition (done — kept for the record)

Original state: ~1975 lines, 507 symbols, a repo-tracked churn hotspot (99.6th percentile). Handled three content types (chapter/character/lore) across two modes (read/edit), plus autosave + localStorage draft recovery, AI drafting (streaming generation, revise-selection), portrait upload/pan/zoom/crop, chapter timespan/temporal-marker integration, and find-in-content search highlighting — at least six largely independent concerns in one file. The `{#if contentType === "chapter"}` / `{:else if contentType === "character"}` / `{:else if contentType === "lore"}` branching was consistent through both script and template, which was the good news: the three content types barely interacted, so they were cleanly separable.

Shipped as proposed: a thin `ContentModal` shell owns shared chrome (dialog, breadcrumb, close, save/cancel, autosave/draft-recovery) and renders one of `ChapterEditor.svelte` / `CharacterEditor.svelte` / `LoreEditor.svelte` based on `contentType`. Portrait cropping is character's own concern; chapter timespan integration is chapter's own concern (AI drafting was dropped during the migration rather than ported — see above); the shell doesn't need to know either exists. This is exactly the smaller-blast-radius touch point wiki-links now lands on.

## Recommended sequencing

1. ~~Migrate to CodeMirror and decompose `ContentModal.svelte` by content type in the same pass~~ — **done**.
2. ~~Build wiki-links (render-only + autocomplete, per the finalized design above)~~ — **done**.
3. Optional, later: LanguageTool inline checking, riding the same `@codemirror/lint` infrastructure.
4. Optional, later: stored link graph + backlinks UI for wiki-links, if actually wanted.

## Open questions / follow-ups

- ~~Cross-type title lookup for wiki-link resolution: new backend endpoint, or resolve client-side against already-loaded lists?~~ **Resolved**: new `wikilinkTargets` GraphQL query, resolved client-side against the fetched index (see above).
- ~~How to handle ambiguous/duplicate titles when resolving a `[[Title]]` link?~~ **Resolved**: same-type-first fallback for free-typed links, `type:`-prefix or autocomplete-inserted `id` to disambiguate explicitly; genuinely ambiguous free-typed links render as a distinct non-clickable state rather than guessing.
- Backlinks/graph view, hover preview — still explicitly out of scope, deferred past v1.
