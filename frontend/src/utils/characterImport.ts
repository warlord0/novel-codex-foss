/**
 * Character import utilities: file parsing and name-matching logic.
 *
 * Supported file format (Markdown or plain text):
 *   # Character Name
 *   Description paragraph(s)...
 *
 *   # Another Character
 *   Their description...
 *
 * A file with no `# ` headings is treated as a single character whose name
 * comes from the filename (without extension).
 */

import type { Character, CharacterMatchResult, ParsedCharacterEntry } from "../types";

// ── Titles stripped before comparing names ──────────────────────────────────

const TITLES = [
  "Dr.",
  "Mr.",
  "Mrs.",
  "Ms.",
  "Miss",
  "Sir",
  "Lord",
  "Lady",
  "Colonel",
  "Captain",
  "Major",
  "General",
  "Professor",
  "Prof.",
  "Rev.",
  "Father",
  "Sister",
  "Brother",
];

// ── Internal helpers ─────────────────────────────────────────────────────────

interface NameTokens {
  forename: string; // normalised to lower-case
  surname: string; // normalised to lower-case
}

/** Strip leading honorifics/titles and return {forename, surname} lower-cased. */
function parseNameTokens(name: string): NameTokens {
  let cleaned = name.trim();

  // "Surname, Forename [Middle]" format
  if (cleaned.includes(",")) {
    const [rawSurname = "", rawForenameStr = ""] = cleaned.split(",").map((p) => p.trim());
    let forenameTokens = rawForenameStr.split(/\s+/).filter((t) => t.length > 0);

    // Strip title if first forename token is one
    if (forenameTokens.length > 1) {
      const candidate = forenameTokens[0]?.toLowerCase().replace(/\.$/, "") ?? "";
      if (TITLES.some((t) => t.toLowerCase().replace(/\.$/, "") === candidate)) {
        forenameTokens = forenameTokens.slice(1);
      }
    }

    return {
      surname: rawSurname.toLowerCase(),
      forename: (forenameTokens[0] ?? "").toLowerCase(),
    };
  }

  // Strip leading title(s)
  for (const title of TITLES) {
    const escaped = title.replace(".", "\\.");
    cleaned = cleaned.replace(new RegExp(`^${escaped}\\s+`, "i"), "");
  }

  const tokens = cleaned
    .trim()
    .split(/\s+/)
    .filter((t) => t.length > 0);

  return {
    forename: (tokens[0] ?? "").toLowerCase(),
    surname: (tokens[tokens.length - 1] ?? "").toLowerCase(),
  };
}

// ── Public: name matching ────────────────────────────────────────────────────

/**
 * Find the best-matching existing character for `parsedName`.
 *
 * Scoring:
 *   100  exact name match (case-insensitive)
 *    90  forename + surname both match (order-independent)
 *    85  alias exact match
 *    60  surname-only match (length > 2)
 *    50  forename-only match (length > 2)
 *
 * Returns `null` when no match scores ≥ 50.
 */
export function findBestMatch(
  parsedName: string,
  existingCharacters: Character[]
): CharacterMatchResult | null {
  const parsedTokens = parseNameTokens(parsedName);
  const parsedLower = parsedName.trim().toLowerCase();

  let best: CharacterMatchResult | null = null;

  for (const char of existingCharacters) {
    const charLower = char.name.toLowerCase();
    const charTokens = parseNameTokens(char.name);

    let score = 0;
    let matchType: CharacterMatchResult["matchType"] = "exact";

    // ── Exact name
    if (charLower === parsedLower) {
      score = 100;
      matchType = "exact";
    }

    // ── Alias exact
    if (score === 0 && char.aliases) {
      const aliases = char.aliases
        .split(/[,;]/)
        .map((a) => a.trim().toLowerCase())
        .filter((a) => a.length > 0);
      if (aliases.includes(parsedLower)) {
        score = 85;
        matchType = "alias";
      }
    }

    // ── Forename + surname (any order)
    if (
      score === 0 &&
      parsedTokens.forename.length > 1 &&
      parsedTokens.surname.length > 1 &&
      parsedTokens.forename !== parsedTokens.surname
    ) {
      const sameOrder =
        parsedTokens.forename === charTokens.forename &&
        parsedTokens.surname === charTokens.surname;
      const reversed =
        parsedTokens.forename === charTokens.surname &&
        parsedTokens.surname === charTokens.forename;
      if (sameOrder || reversed) {
        score = 90;
        matchType = "forename_surname";
      }
    }

    // ── Surname only (meaningful length)
    if (score === 0 && parsedTokens.surname.length > 2) {
      if (
        parsedTokens.surname === charTokens.surname ||
        parsedTokens.surname === charTokens.forename
      ) {
        score = 60;
        matchType = "surname";
      }
    }

    // ── Forename only (meaningful length)
    if (score === 0 && parsedTokens.forename.length > 2) {
      if (
        parsedTokens.forename === charTokens.forename ||
        parsedTokens.forename === charTokens.surname
      ) {
        score = 50;
        matchType = "forename";
      }
    }

    if (score > 0 && (!best || score > best.score)) {
      best = { character: char, score, matchType };
    }
  }

  return best;
}

// ── Public: file parsing ─────────────────────────────────────────────────────

/**
 * Parse a text/markdown file into one or more `ParsedCharacterEntry` objects.
 *
 * Rules:
 *  • Each `# Heading` starts a new character section.
 *  • Everything until the next `# Heading` (or EOF) is the description.
 *  • If there are no `# ` headings the whole file is one character named from
 *    the filename (dashes/underscores → spaces, extension stripped).
 */
export function parseCharacterFile(content: string, filename: string): ParsedCharacterEntry[] {
  const entries: ParsedCharacterEntry[] = [];

  // Split on lines that start with exactly one '#' followed by a space
  // (avoids splitting on ## sub-headings used inside descriptions)
  const parts = content.split(/^(?=#[ \t])/m);

  for (const part of parts) {
    const trimmed = part.trim();
    if (!trimmed) continue;

    if (trimmed.startsWith("#")) {
      const newlineIdx = trimmed.indexOf("\n");
      const nameLine = newlineIdx === -1 ? trimmed : trimmed.slice(0, newlineIdx);
      const name = nameLine.replace(/^#\s*/, "").trim();
      if (!name) continue;

      const description = newlineIdx === -1 ? "" : trimmed.slice(newlineIdx + 1).trim();
      entries.push({ name, description, sourceFile: filename });
    }
  }

  // Fallback: no headings → whole file = description, filename = name
  if (entries.length === 0 && content.trim()) {
    const name = filename
      .replace(/\.(md|txt|markdown)$/i, "")
      .replace(/[-_]+/g, " ")
      .trim();
    if (name) {
      entries.push({ name, description: content.trim(), sourceFile: filename });
    }
  }

  return entries;
}

/**
 * Read and parse a list of File objects.
 * Only processes `.md`, `.txt`, and `.markdown` files (others are silently skipped).
 */
export async function parseDroppedFiles(files: File[]): Promise<ParsedCharacterEntry[]> {
  const allEntries: ParsedCharacterEntry[] = [];

  for (const file of files) {
    if (!/\.(md|txt|markdown)$/i.test(file.name)) continue;
    try {
      const content = await file.text();
      allEntries.push(...parseCharacterFile(content, file.name));
    } catch (err) {
      console.error(`characterImport: failed to read "${file.name}"`, err);
    }
  }

  return allEntries;
}

/** Returns true if a FileList/DataTransferItemList contains any importable text files. */
export function hasTextFiles(dataTransfer: DataTransfer): boolean {
  for (const item of Array.from(dataTransfer.items)) {
    if (
      item.kind === "file" &&
      (item.type === "text/plain" ||
        item.type === "text/markdown" ||
        item.type === "") /* unknown — let the name filter decide */
    ) {
      return true;
    }
  }
  // Fallback: check by file name if types not exposed (Firefox drag quirk)
  for (const file of Array.from(dataTransfer.files)) {
    if (/\.(md|txt|markdown)$/i.test(file.name)) return true;
  }
  return false;
}
