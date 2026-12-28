---
title: "Proposal: Continuity checking"
---

**Status:** Proposal — not implemented. Design complete, ready to build.

## Why

A review of the codebase identified that this codebase already has the hardest ingredients for continuity checking — character-to-chapter links, alias-aware detection, and pronoun checking — but nothing composes them into an actual audit. The natural extensions: flag a character mentioned before the chapter they're introduced in, flag two characters whose names/aliases collide, and flag textual typos of a known character's name. Exposed as both a UI report and an MCP tool (`check_continuity`), this pairs with the app's existing write-tool-equipped MCP surface so an AI writing session can run the audit and file findings without leaving the terminal.

## Existing infrastructure this builds on

- **`api/routes/character_finder.py`** (683 lines — a route module despite the name; there is no `api/services/character_finder.py` today) already does alias-aware, weighted, dialogue/attribution-aware character detection. Its core entry point, `find_character_in_text(text, character_name, aliases) -> (mention_count, contexts, presence_score)` (line 560), is built on `build_search_patterns` (line 230 — weighted regex patterns: 1.0 for exact name/alias matches, 0.8 titled, 0.6 reversed order, 0.4 surname+title, 0.35/0.2-0.3 surname/first-name alone) and `extract_name_parts` (line 87 — splits a name into parts, strips honorifics). It's well covered by `api/tests/test_character_finder.py`.
- **`BookCharacter`**/**`ChapterCharacter`** (`api/models/__init__.py:222,243`) link characters to books and chapters, but carry no first-appearance, status, or death field — that data doesn't exist, and isn't needed for this scope (see the derivation method below).
- **`Character.aliases`** is a single comma/semicolon-delimited string column, matched exactly today — no fuzzy tolerance.
- **No fuzzy-matching library exists anywhere in this codebase.** The one adjacent precedent, `api/services/name_registry.py`'s `classify_name`/`find_seen_candidate`, is deliberately _non_-fuzzy — its own docstring records that token-overlap fuzzy matching over a large candidate pool "collapsed a 416-name scan to 0 new, 355 same-forename." That's a real cautionary tale about scope, not an argument against fuzzy matching altogether — it argues for keeping the comparison set small and specific (see Scope below).
- **`resolve_timeline_conflicts`** / **`handle_get_timeline_conflicts`** (`api/graphql_app/resolvers.py:1018-1039`, `mcp-server/novel_codex_mcp/handlers/temporal.py:304-324`) is the exact template to follow: a GraphQL resolver composes small collector functions into one typed result, and a thin MCP handler wraps that query and reshapes camelCase to snake_case.
- The **`find_characters_in_text`** MCP tool (`mcp-server/novel_codex_mcp/handlers/simple.py:355-360`) is currently broken — it POSTs to a REST route, `/character-finder/find`, that doesn't exist (only `GET /character-finder/chapters/{chapter_id}` is registered). Don't model the new tool on this dead code; model it on `get_timeline_conflicts` instead.
- **`TimelinePage.svelte`** already renders a findings/conflicts list (state populated around line 41, rendered from roughly line 622 with error/warning-style filtering) — the UI pattern to reuse for a new continuity panel.

## Scope

- **First-appearance audit** — derived purely from existing data, no new columns needed. For each character, their "introduction chapter" is the earliest `Chapter.sequence` among their `ChapterCharacter` rows in that book. Re-run the existing `find_character_in_text` against every chapter with a lower sequence number; any nonzero mention count is a finding.
- **Alias collision warnings** — for every pair of characters attached to the same book (via `BookCharacter`), tokenize both `name` and `aliases` through the existing `extract_name_parts` and flag any shared token.
- **Name-variant/typo detection** — the one genuinely new piece. Add `rapidfuzz` as a dependency (small, MIT-licensed, pure C-extension — there's no good reason to hand-roll Levenshtein distance). Tokenize each chapter's text and compare tokens only against that **single book's own** character names/aliases — never against the global `name_registry` candidate pool, which is exactly the mistake its own docstring warns about. Threshold: edit distance ≤ 2 for names of 5+ characters; effectively disabled (distance ≤ 1, or skipped entirely) for shorter names, where edit-distance comparisons produce too many false positives to be useful.
- **Explicitly deferred: appearances after death.** This needs either a new death/departure field on `Character` or a convention for representing it via `TimelineEvent`, neither of which exists yet — it's temporal-system Phase 4 territory ("continuity crosschecks: timeline × character data") and is intentionally left for that follow-on rather than folded in here.

## Preparatory step: relocate the character-finder core

`find_character_in_text`, `build_search_patterns`, and `extract_name_parts` currently live in a route module. The new GraphQL resolver needs to call them, and having `resolvers.py` import from `routes/` would run backwards against this codebase's own migration direction (routes being thinned out in favor of GraphQL, visible across the recent Phase 5-16 migration history). Relocate these three functions into a new `api/services/character_finder.py`, with the existing REST route becoming a thin caller of the service module. This should be a zero-behavior-change move — `api/tests/test_character_finder.py` passing unmodified is the proof.

## GraphQL layer

Schema addition (`api/graphql_app/schema.graphql`):

```graphql
type FirstAppearanceFinding {
  characterId: ID!
  characterName: String!
  chapterId: ID!
  chapterTitle: String!
  introductionChapterId: ID!
}

type AliasCollisionFinding {
  characterAId: ID!
  characterBId: ID!
  sharedToken: String!
}

type NameVariantFinding {
  chapterId: ID!
  chapterTitle: String!
  matchedToken: String!
  characterId: ID!
  characterName: String!
  distance: Int!
}

type ContinuityReport {
  firstAppearanceFindings: [FirstAppearanceFinding!]!
  aliasCollisionFindings: [AliasCollisionFinding!]!
  nameVariantFindings: [NameVariantFinding!]!
}
```

**`bookContinuityFindings(bookId: ID!): ContinuityReport!`** — named consistently with the edition-control proposal's `bookEditionDiff` (both are book-scoped queries, from two features shipping around the same time). The resolver composes `_collect_first_appearance_findings`, `_collect_alias_collision_findings`, and `_collect_name_variant_findings`, placed in `resolvers.py` near `resolve_timeline_conflicts` under a clearly labeled section comment.

## MCP tool

`check_continuity` in `mcp-server/novel_codex_mcp/tools.py`, with a schema modeled directly on `get_timeline_conflicts` — a single required `book_id` integer (book-scoped, since the underlying character/chapter links are book-scoped). Handler `handle_check_continuity`, in a new `mcp-server/novel_codex_mcp/handlers/continuity.py` (or folded into the existing `handlers/characters.py`, since it's character-centric) — a thin wrapper that calls the GraphQL query and reshapes the response to snake_case, matching `handle_get_timeline_conflicts` exactly.

## Frontend

A new findings panel, reusing `TimelinePage.svelte`'s conflict-rendering pattern, surfaced on the book/project page — continuity findings are book-scoped, like the data they're drawn from. Svelte 5 runes only (`$props`/`$state`/`$derived`/`$effect`), matching project convention.

## Suggested build order

1. Relocate the character-finder core functions into `api/services/character_finder.py`. Zero behavior change — existing tests must pass unmodified.
2. Add the `rapidfuzz` dependency and implement `_collect_name_variant_findings` as a standalone, independently tested function. This is the highest false-positive risk of the three collectors, so it benefits from threshold tuning in isolation before it's wired into anything else.
3. `_collect_first_appearance_findings` and `_collect_alias_collision_findings`, each as standalone tested functions.
4. `bookContinuityFindings` schema types + resolver composition.
5. `check_continuity` MCP tool + handler.
6. Frontend findings panel.

## Verification

`api/tests/test_character_finder.py` must pass unmodified after the relocation — that's the proof the refactor is safe. New `api/tests/test_continuity.py`: one test per collector with hand-built fixtures (a character introduced in chapter 3 but textually mentioned in chapter 1; two characters sharing an alias; a chapter containing a misspelled variant of a known name), plus one composed-query GraphQL test. A small, explicit true-positive/true-negative matrix for the rapidfuzz threshold — real typos should trigger a finding, short or unrelated words should not — to guard against the same false-positive collapse `name_registry.py`'s docstring warns about.

## Critical files

- `api/routes/character_finder.py` → relocate core matching logic to new `api/services/character_finder.py`
- `api/graphql_app/schema.graphql` / `resolvers.py` — new types and the `bookContinuityFindings` query
- `mcp-server/novel_codex_mcp/tools.py` / new `handlers/continuity.py` — the `check_continuity` tool
- `frontend/src/components/pages/TimelinePage.svelte` — findings-rendering pattern reused for the new panel
- `api/requirements.txt` — new `rapidfuzz` dependency
