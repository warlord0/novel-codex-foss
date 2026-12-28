import type { Extension } from "@codemirror/state";
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { EditorView } from "@codemirror/view";
import { tags } from "@lezer/highlight";

// Heroicons outline paths (same set frontend/src/js/utils/icons.ts draws
// from) for the wikilink autocomplete's per-row type icon. CodeMirror
// renders completion icons via a CSS pseudo-element, not a DOM node, so
// these can't be inserted as real <svg> markup the way icons.ts's
// getIcon() does elsewhere -- encoded as a mask-image data URI instead,
// which still keeps them real vector icons (not raster/emoji) and lets
// them inherit `currentColor` so they follow the active daisyUI theme
// like everything else in this file.
const ICON_PATHS = {
  // document-text
  lore: "M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m2.25 0H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z",
  // user
  character:
    "M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z",
  // book-open
  chapter:
    "M12 6.042A8.967 8.967 0 006 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 016 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 016-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0018 18a8.967 8.967 0 00-6 2.292m0-14.25v14.25",
} as const;

function maskIconUrl(pathD: string): string {
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" ` +
    `stroke="black" stroke-width="1.5"><path stroke-linecap="round" stroke-linejoin="round" d="${pathD}"/></svg>`;
  return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
}

/**
 * Editor chrome (background, text, selection, cursor) themed via the same
 * --color-* custom properties daisyUI's [data-theme] blocks define in
 * main.css. Follows every app theme automatically through the CSS cascade —
 * no per-theme config, no reinit on theme switch.
 */
export function buildEditorTheme(): Extension {
  return EditorView.theme({
    "&": {
      height: "100%",
      color: "var(--color-base-content)",
      backgroundColor: "var(--color-base-100)",
    },
    "&.cm-focused": {
      outline: "none",
    },
    ".cm-content": {
      // Matches the padding the read-mode content div carries on the same
      // box as its own overflow-y-auto -- CM6's real scroll box is
      // .cm-scroller, not the Svelte-owned mount div, so padding has to live
      // here (not on the mount div) for the two modes' scrollbars to land in
      // the same place. Values mirror the removed px-4 py-3 lg:px-6 lg:py-4.
      padding: "0.75rem 1rem",
      fontFamily: "inherit",
      fontSize: "1rem",
      caretColor: "var(--color-primary)",
    },
    ".cm-cursor, .cm-dropCursor": {
      borderLeftColor: "var(--color-primary)",
    },
    "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, .cm-content ::selection": {
      backgroundColor: "color-mix(in oklab, var(--color-primary) 30%, transparent)",
    },
    ".cm-scroller": {
      fontFamily: "inherit",
      lineHeight: "1.6",
    },
    "@media (min-width: 1024px)": {
      ".cm-content": {
        padding: "1rem 1.5rem",
      },
    },
  });
}

/**
 * @codemirror/autocomplete's tooltip ships with only bare structural CSS
 * and no colors, same gap buildSearchTheme already covers for
 * @codemirror/search -- unstyled, it'd render with native browser list
 * chrome against a themed editor. Same daisyUI --color-* approach.
 */
export function buildAutocompleteTheme(): Extension {
  return EditorView.theme({
    ".cm-tooltip.cm-tooltip-autocomplete": {
      backgroundColor: "var(--color-base-200)",
      border: "1px solid var(--color-base-300)",
      borderRadius: "0.5rem",
      overflow: "hidden",
    },
    ".cm-tooltip.cm-tooltip-autocomplete > ul": {
      fontFamily: "inherit",
      maxHeight: "16rem",
    },
    ".cm-tooltip.cm-tooltip-autocomplete > ul > li": {
      color: "var(--color-base-content)",
      padding: "0.35rem 0.75rem",
    },
    ".cm-tooltip.cm-tooltip-autocomplete > ul > li[aria-selected]": {
      backgroundColor: "var(--color-primary)",
      color: "var(--color-primary-content)",
    },
    ".cm-completionMatchedText": {
      textDecoration: "none",
      fontWeight: "700",
    },
    ".cm-completionSection": {
      color: "var(--color-base-content)",
      opacity: "0.5",
      fontSize: "0.75rem",
      textTransform: "uppercase",
      letterSpacing: "0.05em",
      padding: "0.35rem 0.75rem 0.1rem",
      borderTop: "1px solid var(--color-base-300)",
    },
    // Wikilink autocomplete's per-row type icon (see
    // wikilink-autocomplete.ts's Completion.type) -- the section header
    // above only shows once per group, so this keeps the type visible on
    // every row once you're scrolled a few items into a long section.
    // Real vector icons (Heroicons, see ICON_PATHS above), not emoji.
    ".cm-completionIcon-lore, .cm-completionIcon-character, .cm-completionIcon-chapter": {
      // The base theme's .cm-completionIcon only gets a height from its
      // ::after glyph content -- since we render via a real mask-image on
      // the element itself (no ::after text), it needs an explicit box or
      // it collapses to zero height and renders invisible.
      width: "1em",
      height: "1em",
      backgroundColor: "currentColor",
      maskRepeat: "no-repeat",
      maskPosition: "center",
      maskSize: "contain",
      WebkitMaskRepeat: "no-repeat",
      WebkitMaskPosition: "center",
      WebkitMaskSize: "contain",
    },
    ".cm-completionIcon-lore": {
      maskImage: maskIconUrl(ICON_PATHS.lore),
      WebkitMaskImage: maskIconUrl(ICON_PATHS.lore),
    },
    ".cm-completionIcon-character": {
      maskImage: maskIconUrl(ICON_PATHS.character),
      WebkitMaskImage: maskIconUrl(ICON_PATHS.character),
    },
    ".cm-completionIcon-chapter": {
      maskImage: maskIconUrl(ICON_PATHS.chapter),
      WebkitMaskImage: maskIconUrl(ICON_PATHS.chapter),
    },
  });
}

/**
 * Markdown live-preview token styling, ported from main.css's TinyMDE
 * .TMStrong/.TMEm/.TMStrikethrough/.TMH1-.TMH6 rules for visual parity.
 * Tag mapping confirmed against @lezer/markdown's own styleTags() (ATXHeading1-6
 * -> tags.heading1-6, Emphasis -> tags.emphasis, StrongEmphasis -> tags.strong,
 * Strikethrough -> tags.strikethrough, and every marker node -- HeaderMark,
 * EmphasisMark, StrikethroughMark -- -> tags.processingInstruction). Markers
 * are dimmed but stay visible, matching TinyMDE's behaviour.
 */
export function buildHighlightStyle(): Extension {
  const highlightStyle = HighlightStyle.define([
    { tag: tags.heading1, fontSize: "1.75em", fontWeight: "800", lineHeight: "1.2" },
    { tag: tags.heading2, fontSize: "1.4em", fontWeight: "700", lineHeight: "1.25" },
    { tag: tags.heading3, fontSize: "1.2em", fontWeight: "700" },
    { tag: [tags.heading4, tags.heading5, tags.heading6], fontSize: "1.05em", fontWeight: "700" },
    { tag: tags.strong, fontWeight: "700" },
    { tag: tags.emphasis, fontStyle: "italic" },
    { tag: tags.strikethrough, textDecoration: "line-through", opacity: "0.7" },
    { tag: tags.processingInstruction, color: "var(--color-base-content)", opacity: "0.4" },
    { tag: tags.link, color: "var(--color-primary)", textDecoration: "underline" },
    { tag: tags.monospace, fontFamily: "var(--font-mono, monospace)" },
  ]);
  return syntaxHighlighting(highlightStyle);
}

/**
 * @codemirror/search's default panel/match styling ships with only bare
 * structural CSS (borders, padding) and no colors -- unstyled, it renders
 * with native browser input/button chrome against a themed editor. Themed
 * the same way as buildEditorTheme, via daisyUI's --color-* custom
 * properties, so it follows live theme switching for free.
 */
export function buildSearchTheme(): Extension {
  return EditorView.theme({
    ".cm-panel.cm-search": {
      backgroundColor: "var(--color-base-200)",
      borderTop: "1px solid var(--color-base-300)",
      padding: "0.5rem",
      fontFamily: "inherit",
    },
    ".cm-panel.cm-search label": {
      display: "inline-flex",
      alignItems: "center",
      gap: "0.25rem",
      color: "var(--color-base-content)",
    },
    ".cm-textfield": {
      backgroundColor: "var(--color-base-100)",
      color: "var(--color-base-content)",
      border: "1px solid var(--color-base-300)",
      borderRadius: "0.375rem",
      padding: "0.25rem 0.5rem",
    },
    ".cm-textfield:focus": {
      outline: "none",
      borderColor: "var(--color-primary)",
    },
    ".cm-button": {
      backgroundImage: "none",
      backgroundColor: "var(--color-primary)",
      color: "var(--color-primary-content)",
      border: "none",
      borderRadius: "0.375rem",
      padding: "0.25rem 0.6rem",
      cursor: "pointer",
    },
    ".cm-button:hover": {
      backgroundColor: "color-mix(in oklab, var(--color-primary) 85%, black)",
    },
    ".cm-searchMatch": {
      backgroundColor: "color-mix(in oklab, var(--color-warning) 40%, transparent)",
    },
    ".cm-searchMatch-selected": {
      backgroundColor: "color-mix(in oklab, var(--color-primary) 45%, transparent)",
    },
  });
}
