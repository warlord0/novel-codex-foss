// API Response Type Definitions

/**
 * Base timestamp fields present in most entities
 */
export interface TimestampFields {
  created_at: string;
  updated_at: string;
}

/**
 * Project entity. Doesn't extend TimestampFields -- the backend's Project
 * model (api/models/__init__.py) has no updated_at column, and no
 * created_by field exists anywhere in the backend at all. Found writing
 * the GraphQL client (archive/graphql-poc-proposal.md "Phase 6:
 * Project + Book"): this type claimed both, which REST's ProjectResponse
 * schema never actually returned either -- no call site read either
 * field, so this was a latent, silent mismatch, not something depended on.
 */
/**
 * Only id/title -- description and created_at are fetched-but-unused by
 * every consumer, and description is never actually passed as
 * create/update input either (every real caller only supplies title;
 * grep-verified), so they're not part of this type or the GraphQL
 * selection that populates it (see projects.ts).
 */
export interface Project {
  id: number;
  title: string;
}

/**
 * Series entity. Doesn't extend TimestampFields -- the backend's Series
 * model (api/models/__init__.py) has no updated_at column, same class of
 * latent mismatch as Project (see that interface's comment). Found the
 * same way, fixed the same way: no call site read series.updated_at.
 */
/**
 * No rating/created_at -- fetched-but-unused by every consumer, and
 * never passed as create/update input either (every real caller in
 * SeriesModal.svelte only sends title/project_id/description/genres;
 * grep-verified), so they're not part of this type or the GraphQL
 * selection that populates it (see series.ts).
 */
export interface Series {
  id: number;
  title: string;
  description: string | null;
  project_id: number;
  cover_image: string | null;
  genres: string | null; // Comma-separated list e.g., "Action, Thriller, Superhero"
}

/**
 * Book entity
 */
export interface Book extends TimestampFields {
  id: number;
  title: string;
  synopsis: string | null;
  dedication: string | null;
  word_count: number | null;
  project_id: number;
  series_id: number | null;
  series_number: number | null;
  series_title?: string | null; // From JOIN query
  cover_image: string | null;
  cover_image_thumbnail: string | null;
  cover_x: number;
  cover_y: number;
  cover_zoom: number;
  isbn: string | null;
  asin: string | null;
  goodreads_id: string | null;
  published_date: string | null;
  publish_to_web: boolean;
  age_rating: string | null; // e.g., "0-2", "3-5", "6-8", "9-12", "13-17", "18+"
  genres: string | null;
}

/**
 * Chapter entity (without full content). Doesn't include act/content_hash
 * -- neither exists anywhere in the backend schema (found migrating
 * chapters.ts to GraphQL, same class of latent mismatch as Project/
 * Series in Phase 6); both were only ever read by the now-removed
 * getChaptersByAct(), itself unused anywhere.
 */
/**
 * No created_at/updated_at -- fetched-but-unused by every consumer, and
 * already excluded from create/update input (grep-verified), so they're
 * not part of this type or the GraphQL selection that populates it (see
 * chapters.ts).
 */
export interface ChapterSummary {
  id: number;
  title: string;
  sequence: number;
  word_count: number | null;
  book_id: number;
  content_preview: string | null;
  history_count: number;
}

/**
 * Chapter entity (with full content). content is nullable -- the
 * backend column allows it, and real code (ChapterEditor.svelte)
 * already defensively falls back with `chapter.content || ""`, which
 * only made sense if this could actually be null/undefined.
 */
export interface Chapter extends ChapterSummary {
  content: string | null;
  summary?: string | null;
}

/**
 * Chapter history record (snapshot of a chapter at a point in time)
 */
/**
 * Only id/title/content/word_count/history_created_at -- chapter_id/
 * book_id/sequence/created_at/updated_at are fetched-but-unused by
 * ChapterHistoryModal.svelte, the only consumer (grep-verified), so
 * they're not part of this type or the GraphQL selection that
 * populates it (see chapter-history.ts).
 */
export interface ChapterHistory {
  id: number;
  title: string;
  content: string;
  word_count: number | null;
  history_created_at: string;
}

/**
 * A published, immutable edition snapshot (docs/architecture/
 * edition-control-proposal.md). label/notes are author-supplied and
 * optional; there's no updated_at -- editions are append-only, no update
 * mutation exists.
 */
export interface Edition {
  id: number;
  edition_number: number;
  label: string | null;
  notes: string | null;
  created_at: string;
}

/** One chapter's word-count change within an EditionDiff. */
export interface EditionChapterChange {
  chapter_id: number;
  title: string;
  word_count_delta: number;
}

/**
 * What's changed in a book's live state since a given edition (or since
 * none, if it's never had one) -- the decision aid shown before
 * publishing a new one. Front matter (title/synopsis/dedication) is
 * deliberately not part of this -- an edition snapshots the manuscript,
 * not marketing copy.
 */
export interface EditionDiff {
  chapters_added: { id: number; title: string }[];
  chapters_removed: EditionChapterChange[];
  chapters_changed: EditionChapterChange[];
  acts_changed: boolean;
  word_count_delta: number;
}

/**
 * Per-book preflight row for the publish export modal -- whether it's safe
 * to republish as-is or needs a bump decision first. latest_edition_number
 * is null for a book that's never had one.
 */
export interface PublishBookStatus {
  book_id: number;
  book_title: string;
  series_title: string;
  latest_edition_number: number | null;
  has_unreleased_changes: boolean;
  chapters_changed_count: number;
}

/**
 * Character entity
 */
/**
 * No created_at/updated_at -- fetched-but-unused by every consumer, and
 * already excluded from create/update input (grep-verified), so they're
 * not part of this type or the GraphQL selection that populates it (see
 * characters.ts).
 */
export interface Character {
  id: number;
  name: string;
  aliases: string | null;
  description: string | null;
  skip_in_character_finder: boolean;
  is_favourite: boolean;
  project_id: number;
  portrait_image: string | null;
  portrait_x: number;
  portrait_y: number;
  portrait_zoom: number;
  // Only populated by getCharacter (the detail view) -- undefined on list
  // results, which don't select these fields (see characters.ts).
  book_appearances?: CharacterBookAppearance[];
  first_appearance?: CharacterFirstAppearance | null;
}

/**
 * A book a character appears in -- just enough to render a linkable title
 * (the character card's book/first-appearance summary).
 * Deliberately no per-book chapter data -- see CharacterFirstAppearance.
 */
export interface CharacterBookAppearance {
  book_id: number;
  book_title: string;
}

/**
 * The character's single earliest appearance across every book they're
 * linked to (derived server-side, not stored). Null if the character has
 * no chapter tags in any book yet.
 */
export interface CharacterFirstAppearance {
  book_id: number;
  book_title: string;
  chapter_id: number;
  chapter_title: string;
  chapter_sequence: number;
}

/**
 * Character with optional role (used in book/chapter context)
 */
export interface CharacterWithRole extends Character {
  role?: string;
}

/**
 * Act entity
 */
/**
 * Doesn't extend TimestampFields -- created_at/updated_at are
 * fetched-but-unused by every consumer (grep-verified), so they're not
 * part of this type or the GraphQL selection that populates it (see
 * acts.ts). book_id/sequence stay -- genuinely needed, but as
 * create-mutation input (real callers pass them when creating an act),
 * not as fields ever read back from a fetched Act.
 */
export interface Act {
  id: number;
  book_id: number;
  title: string;
  sequence: number;
  starts_at_chapter: number | null;
  description: string | null;
}

/**
 * Lore folder entity
 */
/**
 * No created_at/updated_at -- fetched-but-unused by every consumer, and
 * already excluded from create/update input (grep-verified), so they're
 * not part of this type or the GraphQL selection that populates it (see
 * lore-folders.ts).
 */
export interface LoreFolder {
  id: number;
  name: string;
  project_id: number;
  parent_folder_id: number | null;
  position: number | null;
}

/**
 * Lore document entity (without full content)
 */
/**
 * No created_at/updated_at -- fetched-but-unused by every consumer, and
 * already excluded from create/update input (grep-verified), so they're
 * not part of this type or the GraphQL selection that populates it (see
 * lore-documents.ts).
 */
export interface LoreDocumentSummary {
  id: number;
  title: string;
  content_preview: string | null;
  project_id: number;
  folder_id: number | null;
  position: number | null;
  is_archived: boolean;
}

/**
 * Lore document entity (with full content)
 */
export interface LoreDocument extends LoreDocumentSummary {
  content: string;
}

/**
 * Chapter-Character relationship. Only chapter_id/character_id -- id,
 * notes, and created_at are all fetched-but-unused by every consumer
 * (grep-verified), so they're not part of this type or the GraphQL
 * selection that populates it (see chapter-characters.ts).
 */
export interface ChapterCharacter {
  chapter_id: number;
  character_id: number;
}

/**
 * Book-Character relationship (with role). role is nullable -- the
 * backend column allows it (found the same way as ChapterCharacter's
 * fix above); id/notes/created_at were missing entirely despite being
 * part of REST's BookCharacterResponse.
 */
/**
 * Only character_id/role -- id, book_id, notes, and created_at are all
 * fetched-but-unused by every consumer (grep-verified: PlannerPage.svelte
 * only reads character_id/role, and getBookCharacters is already scoped
 * to one book, so book_id is redundant even where present), so they're
 * not part of this type or the GraphQL selection that populates it
 * (see index.ts's booksAPI).
 */
export interface BookCharacterRelationship {
  character_id: number;
  role: string | null;
}

/**
 * Query parameters for list endpoints
 */
export interface ListQueryParams {
  skip?: number;
  limit?: number;
  [key: string]: string | number | boolean | undefined;
}

/**
 * Project-specific query params
 */
export interface ProjectQueryParams extends ListQueryParams {
  project_id?: number;
  include_archived?: boolean;
}

/**
 * Book-specific query params
 */
export interface BookQueryParams extends ListQueryParams {
  book_id?: number;
}

/**
 * Batch chapter-characters response
 */
export interface BatchChapterCharactersResponse {
  [chapterId: number]: ChapterCharacter[];
}

/**
 * Parsed chapter file from drag-drop import
 */
export interface ParsedChapterFile {
  filename: string;
  title: string;
  sequence: number | null;
  content: string;
  contentHash: string;
  wordCount: number;
}

/**
 * Import conflict when a dropped file matches an existing chapter
 */
export interface ImportConflict {
  filename: string;
  title: string;
  sequence: number | null;
  content: string;
  contentHash: string;
  wordCount: number;
  conflictType: "sequence" | "title";
  existingChapterId: number;
  existingChapterTitle: string;
  existingChapterSequence: number;
  identicalContent: boolean;
}

export type ConflictResolution = "overwrite" | "skip" | "create_new";

export interface ResolvedConflict {
  conflict: ImportConflict;
  resolution: ConflictResolution;
}

/**
 * Upload progress callback
 */
export type UploadProgressCallback = (_percentComplete: number) => void;

/**
 * API Error response
 */
export interface APIErrorResponse {
  detail: string | { msg: string; type: string }[];
}

/**
 * A single match from chapter content search
 */
export interface ContentSearchMatch {
  chapter_id: number;
  chapter_title: string;
  chapter_sequence: number;
  book_id: number;
  snippet: string;
  match_text: string;
  position: number;
  paragraph_estimate: number;
  is_truncated_start: boolean;
  is_truncated_end: boolean;
}

/**
 * Response from the chapter content search endpoint
 */
export interface ContentSearchResponse {
  query: string;
  use_regex: boolean;
  return_lines: boolean;
  total_matches: number;
  matches: ContentSearchMatch[];
}

// ── Character import from drag-dropped text/markdown files ───────────────────

/**
 * A single character entry parsed from a dropped file.
 * The `name` comes from the `# Heading` (or the filename if no headings found).
 */
export interface ParsedCharacterEntry {
  name: string;
  description: string;
  sourceFile: string;
}

/**
 * How well a parsed name matches an existing character.
 */
export interface CharacterMatchResult {
  character: Character;
  /** 50–100 confidence score (higher = better) */
  score: number;
  matchType: "exact" | "forename_surname" | "alias" | "surname" | "forename";
}

/** Action chosen for a single imported character entry. */
export type CharacterImportAction = "create" | "update" | "skip";

/**
 * A single resolved decision from the character import review modal.
 */
export interface CharacterImportDecision {
  parsed: ParsedCharacterEntry;
  /** Best auto-detected match (may differ from the user's chosen target). */
  bestMatch: CharacterMatchResult | null;
  action: CharacterImportAction;
  /** For "update" action: the character ID to update. */
  targetCharacterId: number | null;
}
