// src/types/wikilinks.types.ts - Wiki-style [[...]] link types (see
// docs/architecture/wiki-links-and-editor-plan.md). Links can be authored
// in lore documents and character descriptions only (WikilinkSourceType) --
// chapters can be a link target (WikilinkContentType includes "chapter")
// but never a source.

/** Matches ContentModal's own contentType prop naming -- a resolved
 * wikilink opens exactly the same way a SearchPalette result does. */
export type WikilinkContentType = "lore" | "character" | "chapter";

/** Only lore documents and character descriptions can contain [[...]]. */
export type WikilinkSourceType = "lore" | "character";

export interface WikilinkTargetLoreDocument {
  id: number;
  title: string;
}

export interface WikilinkTargetCharacter {
  id: number;
  name: string;
}

export interface WikilinkTargetChapter {
  id: number;
  title: string;
  book_id: number;
}

/** The unified id/title lookup index for a project -- fetched once,
 * reused for both render-time resolution and editor autocomplete. */
export interface WikilinkTargets {
  lore_documents: WikilinkTargetLoreDocument[];
  characters: WikilinkTargetCharacter[];
  chapters: WikilinkTargetChapter[];
}

export type ResolvedWikilink =
  | { status: "resolved"; contentType: WikilinkContentType; itemId: number; displayText: string }
  | { status: "broken"; displayText: string }
  | { status: "ambiguous"; displayText: string };
