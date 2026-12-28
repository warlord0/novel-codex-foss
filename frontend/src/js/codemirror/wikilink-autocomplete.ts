import type { Completion, CompletionContext, CompletionResult } from "@codemirror/autocomplete";
import type { Extension } from "@codemirror/state";
import { autocompletion } from "@codemirror/autocomplete";
import type { WikilinkContentType, WikilinkTargets } from "../../types";

// Triggers on "[[", filters client-side against the same pre-loaded
// WikilinkTargets index rendering/resolution already use (not a
// live-per-keystroke backend call -- project-scoped counts are small
// enough this is instant either way, and this matches
// CharacterFinderModal's client-side-filter precedent over
// SearchPalette's live-hybrid-search one). Inserts the fully-specified
// [[type:id|Display Text]] form on selection -- immune to renames and
// ambiguity since the type+id is fixed at insertion time (see
// docs/architecture/wiki-links-and-editor-plan.md).

const TRIGGER_PATTERN = /\[\[[^\]]*/;
const MAX_OPTIONS = 50;

interface TargetSource {
  type: WikilinkContentType;
  section: string;
  label: (item: { title?: string; name?: string }) => string;
  items: { id: number; title?: string; name?: string }[];
}

function buildOptions(targets: WikilinkTargets, query: string, suffix: string): Completion[] {
  const normalizedQuery = query.trim().toLowerCase();
  const sources: TargetSource[] = [
    {
      type: "lore",
      section: "Lore",
      label: (item) => item.title!,
      items: targets.lore_documents,
    },
    {
      type: "character",
      section: "Characters",
      label: (item) => item.name!,
      items: targets.characters,
    },
    {
      type: "chapter",
      section: "Chapters",
      label: (item) => item.title!,
      items: targets.chapters,
    },
  ];

  const options: Completion[] = [];
  for (const source of sources) {
    for (const item of source.items) {
      const label = source.label(item);
      if (normalizedQuery && !label.toLowerCase().includes(normalizedQuery)) continue;
      options.push({
        label,
        // Section groups by type (header shown once per group), but that
        // header scrolls out of view once you're a few rows into a long
        // section -- `type` also drives a per-row icon (see
        // buildAutocompleteTheme's .cm-completionIcon-* rules) so the type
        // stays visible on every row, not just at the top of its group.
        type: source.type,
        section: source.section,
        apply: `${source.type}:${item.id}|${label}${suffix}`,
      });
    }
  }
  options.sort((a, b) => a.label.localeCompare(b.label));
  return options.slice(0, MAX_OPTIONS);
}

function wikilinkCompletionSource(targets: WikilinkTargets) {
  return (context: CompletionContext): CompletionResult | null => {
    const match = context.matchBefore(TRIGGER_PATTERN);
    if (!match) return null;

    const query = match.text.slice(2);
    const alreadyClosed = context.state.sliceDoc(match.to, match.to + 2) === "]]";
    const options = buildOptions(targets, query, alreadyClosed ? "" : "]]");
    if (options.length === 0) return null;

    return { from: match.from + 2, options, filter: false };
  };
}

/**
 * Wikilink autocomplete extension for createMarkdownEditor -- only passed
 * for lore/character editor instances, never the chapter one (chapters
 * are never a wikilink source).
 */
export function wikilinkAutocomplete(targets: WikilinkTargets): Extension {
  return autocompletion({ override: [wikilinkCompletionSource(targets)] });
}
