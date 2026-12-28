// src/utils/wikilinks.ts - Wiki-style [[...]] link parsing, resolution,
// and rendering (see docs/architecture/wiki-links-and-editor-plan.md).
//
// Two link forms:
//   - Free-typed: [[Title]] / [[lore:Title]] / [[character:Name]] /
//     [[chapter:Title]] -- resolved by live title lookup at render time.
//   - Autocomplete-inserted: [[type:id|Display Text]] -- resolved by
//     direct id lookup, immune to renames and ambiguity since it was
//     disambiguated once at insertion time. The id is treated as an
//     opaque string everywhere below (never assumed to be a small
//     sequential int beyond the actual lookup) so a future UUID
//     migration only changes what targets carry, not this parsing/
//     resolution logic.
//
// Not handled: [[...]] inside fenced code blocks or inline code spans --
// this is a plain string substitution before marked() ever sees the
// content, same as the rest of this app's markdown pipeline. A known,
// deliberate v1 limitation, not an oversight.

import DOMPurify from "dompurify";
import { marked } from "marked";
import type {
  ResolvedWikilink,
  WikilinkContentType,
  WikilinkSourceType,
  WikilinkTargets,
} from "../types";

const WIKILINK_PATTERN = /\[\[([^\]]+)\]\]/g;
const TYPE_PREFIX_PATTERN = /^(lore|character|chapter):(.+)$/i;
const ID_DISPLAY_PATTERN = /^(\d+)\|(.+)$/;

interface ParsedWikilink {
  /** Explicit type prefix, or null for a bare [[Title]] link. */
  type: WikilinkContentType | null;
  /** Explicit id (autocomplete-inserted form), or null if resolution
   * needs a title search. */
  id: number | null;
  /** The title/name to search for (bare or prefixed form), or the
   * display text (fully-specified form). */
  title: string;
}

/**
 * Parse every [[...]] span's inner text out of a document's markdown.
 * Exposed as its own step (rather than folded into rendering) so other
 * callers -- e.g. a future backlinks pass -- can enumerate links without
 * needing a resolved target index.
 */
export function parseWikilinks(markdown: string): ParsedWikilink[] {
  return Array.from(markdown.matchAll(WIKILINK_PATTERN), (match) => parseInner(match[1]!));
}

function parseInner(inner: string): ParsedWikilink {
  const prefixMatch = TYPE_PREFIX_PATTERN.exec(inner);
  if (!prefixMatch) {
    return { type: null, id: null, title: inner };
  }
  const type = prefixMatch[1]!.toLowerCase() as WikilinkContentType;
  const rest = prefixMatch[2]!;
  const idMatch = ID_DISPLAY_PATTERN.exec(rest);
  if (idMatch) {
    return { type, id: Number(idMatch[1]!), title: idMatch[2]! };
  }
  return { type, id: null, title: rest };
}

// Hand-typed [[...]] links can span a wrapped markdown line -- the inner
// text then contains a literal newline that's purely cosmetic (the author
// never intended it as part of the title). Collapsing all whitespace runs
// to a single space before comparing (and before display) is what makes
// e.g. [[Dave's real\nweakness, real world physics]] still match a target
// titled "Dave's real weakness, real world physics" on one line.
function normalizeTitle(text: string): string {
  return text.replace(/\s+/g, " ").trim();
}

function targetExists(targets: WikilinkTargets, type: WikilinkContentType, id: number): boolean {
  if (type === "lore") return targets.lore_documents.some((d) => d.id === id);
  if (type === "character") return targets.characters.some((c) => c.id === id);
  return targets.chapters.some((c) => c.id === id);
}

// Character names in this app are stored "Surname, Forename" (see
// services/name_registry.py's own surname_and_forename_tokens for the
// same convention), but a hand-typed [[...]] link reads naturally as
// "Forename Surname" -- confirmed against real data, not hypothetical:
// [[Sarah Mitchell]] against a character stored as "Mitchell, Sarah"
// would otherwise render broken despite obviously referring to the same
// person. Deterministic reordering, not fuzzy matching -- either the
// stored form or the swapped form has to match exactly.
function characterNameVariants(name: string): string[] {
  const commaMatch = /^([^,]+),\s*(.+)$/.exec(name);
  return commaMatch ? [name, `${commaMatch[2]} ${commaMatch[1]}`] : [name];
}

function findExactMatches(
  targets: WikilinkTargets,
  type: WikilinkContentType,
  title: string
): number[] {
  const normalized = normalizeTitle(title).toLowerCase();
  if (type === "lore") {
    return targets.lore_documents
      .filter((d) => normalizeTitle(d.title).toLowerCase() === normalized)
      .map((d) => d.id);
  }
  if (type === "character") {
    return targets.characters
      .filter((c) =>
        characterNameVariants(c.name).some(
          (variant) => normalizeTitle(variant).toLowerCase() === normalized
        )
      )
      .map((c) => c.id);
  }
  return targets.chapters
    .filter((c) => normalizeTitle(c.title).toLowerCase() === normalized)
    .map((c) => c.id);
}

function matchesToResult(
  type: WikilinkContentType,
  matches: number[],
  displayText: string
): ResolvedWikilink {
  if (matches.length === 0) return { status: "broken", displayText };
  if (matches.length > 1) return { status: "ambiguous", displayText };
  return { status: "resolved", contentType: type, itemId: matches[0]!, displayText };
}

/**
 * Resolve one parsed [[...]] span against the project's target index.
 *
 * Free-typed links with no type prefix search the *source* document's own
 * type first (a link inside a lore doc prefers a lore-doc match) before
 * falling back to the other two -- this is what keeps every existing
 * hand-typed lore-to-lore link in the wild working with zero edits.
 */
export function resolveWikilink(
  parsed: ParsedWikilink,
  targets: WikilinkTargets,
  sourceType: WikilinkSourceType
): ResolvedWikilink {
  const displayText = normalizeTitle(parsed.title);

  if (parsed.type && parsed.id !== null) {
    return targetExists(targets, parsed.type, parsed.id)
      ? { status: "resolved", contentType: parsed.type, itemId: parsed.id, displayText }
      : { status: "broken", displayText };
  }

  if (parsed.type) {
    return matchesToResult(
      parsed.type,
      findExactMatches(targets, parsed.type, parsed.title),
      displayText
    );
  }

  const searchOrder: WikilinkContentType[] =
    sourceType === "lore" ? ["lore", "character", "chapter"] : ["character", "lore", "chapter"];
  for (const type of searchOrder) {
    const matches = findExactMatches(targets, type, parsed.title);
    if (matches.length > 0) {
      return matchesToResult(type, matches, displayText);
    }
  }
  return { status: "broken", displayText };
}

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function wikilinkHtml(resolved: ResolvedWikilink): string {
  const escaped = escapeHtml(resolved.displayText);
  if (resolved.status === "resolved") {
    return (
      `<a href="#" class="wikilink" data-wikilink data-content-type="${resolved.contentType}" ` +
      `data-item-id="${resolved.itemId}">${escaped}</a>`
    );
  }
  const stateClass = resolved.status === "broken" ? "wikilink-broken" : "wikilink-ambiguous";
  const title =
    resolved.status === "broken"
      ? "No matching lore document, character, or chapter found"
      : "Multiple matches -- add a type prefix (e.g. lore:) or use autocomplete to disambiguate";
  return `<span class="wikilink ${stateClass}" title="${title}">${escaped}</span>`;
}

// data-* attributes DOMPurify would otherwise strip -- the click handler
// wired up in LoreEditor.svelte/CharacterEditor.svelte reads these off
// the rendered DOM.
const WIKILINK_ALLOWED_ATTR = ["data-wikilink", "data-content-type", "data-item-id"];

/**
 * renderMarkdown, but with [[...]] spans substituted for real links before
 * marked ever sees the content -- marked already passes inline HTML
 * through untouched (see markdown-render.ts), so this just needs to
 * inject valid HTML and let DOMPurify sanitize the whole result as usual.
 * ChapterEditor.svelte must never call this -- chapters stay plain
 * renderMarkdown, wikilinks are lore/character only.
 */
export function renderMarkdownWithWikilinks(
  markdown: string,
  targets: WikilinkTargets,
  sourceType: WikilinkSourceType
): string {
  const withLinks = markdown.replace(WIKILINK_PATTERN, (_raw, inner: string) =>
    wikilinkHtml(resolveWikilink(parseInner(inner), targets, sourceType))
  );
  return DOMPurify.sanitize(marked.parse(withLinks) as string, {
    ADD_ATTR: WIKILINK_ALLOWED_ATTR,
  });
}
