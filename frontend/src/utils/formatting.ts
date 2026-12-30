/**
 * Shared formatting utilities for Svelte components
 */

/**
 * Format word count in a human-readable way
 * @param count - Number of words
 * @returns Formatted string (e.g., "1.5k words" or "500 words")
 */
export function formatWordCount(count: number): string {
  if (count >= 1000) {
    return `${(count / 1000).toFixed(1)}k words`;
  }
  return `${count} words`;
}

/**
 * Get contrasting text color (black or white) for a given background color
 * Uses relative luminance to determine readability
 * @param hexColor - Hex color string (with or without #)
 * @returns '#000000' for light backgrounds, '#ffffff' for dark backgrounds
 */
const DAYS_PER_YEAR = 365;
const DAYS_PER_MONTH = 30;
const DAYS_PER_WEEK = 7;
// Within this many days of an exact year multiple, "Year N" reads cleaner
// than the equivalent (possibly double-digit) month count.
const YEAR_SNAP_TOLERANCE_DAYS = 3 * DAYS_PER_WEEK;

/**
 * Format a story-timeline day offset for compact display, stepping up to
 * weeks/months/years as the magnitude grows so large offsets (e.g. day
 * -27024) don't render as an unreadable raw number. Months are uncapped
 * ("Month 47" is valid output) — display only jumps to "Year N" when the
 * value sits close to a whole-year anniversary, not at a fixed day count.
 * @param day - Signed day offset from the series anchor (day 0)
 * @returns e.g. "Day 5", "Week -3", "Month 13", "Year -74"
 */
export function formatTimelineDay(day: number): string {
  const abs = Math.abs(day);
  const sign = day < 0 ? -1 : 1;
  if (abs < DAYS_PER_WEEK) return `Day ${day}`;
  if (abs < DAYS_PER_MONTH) return `Week ${sign * Math.round(abs / DAYS_PER_WEEK)}`;

  const nearestYear = Math.round(abs / DAYS_PER_YEAR);
  const yearDrift = Math.abs(abs - nearestYear * DAYS_PER_YEAR);
  if (nearestYear >= 1 && yearDrift <= YEAR_SNAP_TOLERANCE_DAYS) {
    return `Year ${sign * nearestYear}`;
  }
  return `Month ${sign * Math.round(abs / DAYS_PER_MONTH)}`;
}

/**
 * Strip markdown formatting characters from text
 */
export function stripMarkdown(text: string | null | undefined): string {
  if (!text) return "";

  return (
    text
      // Remove entire heading lines (# Prologue -> removed completely)
      .replaceAll(/^#{1,6}\s+.+$/gm, "")
      // Remove code blocks (```code```)
      .replaceAll(/```[\s\S]*?```/g, "")
      // Remove horizontal rules (--- or ***)
      .replaceAll(/^(-{3,}|\*{3,}|_{3,})$/gm, "")
      // Remove images (![alt](url))
      .replaceAll(/!\[([^\]]*)\]\([^)]+\)/g, "$1")
      // Remove links but keep text ([text](url))
      .replaceAll(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      // Remove bold (**text** or __text__)
      .replaceAll(/(\*\*|__)(.*?)\1/g, "$2")
      // Remove italic (*text* or _text_)
      .replaceAll(/[*,_](.*?)\1/g, "$1")
      // Remove strikethrough (~~text~~)
      .replaceAll(/~~(.*?)~~/g, "$1")
      // Remove inline code (`code`)
      .replaceAll(/`([^`]+)`/g, "$1")
      // Remove blockquotes (> text)
      .replaceAll(/^>\s+/gm, "")
      // Remove list markers (- * + or 1. 2. 3.)
      .replaceAll(/^\s*[-*+]\s+/gm, "")
      .replaceAll(/^\s*\d+\.\s+/gm, "")
      // Clean up extra whitespace and empty lines
      .replaceAll(/\n{3,}/g, "\n\n")
      .split("\n")
      .map((line) => line.trim())
      .filter((line) => line.length > 0)
      .join(" ")
      .trim()
  );
}

/** Whitespace-separated word count, as shown by the editors and saved with a chapter. */
export function countWords(text: string): number {
  const trimmed = text.trim();
  return trimmed ? trimmed.split(/\s+/).length : 0;
}
