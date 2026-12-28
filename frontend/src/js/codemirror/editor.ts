import { EditorState } from "@codemirror/state";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { markdown } from "@codemirror/lang-markdown";
import { search, searchKeymap } from "@codemirror/search";
import { EditorView, keymap } from "@codemirror/view";
import { GFM } from "@lezer/markdown";
import {
  buildAutocompleteTheme,
  buildEditorTheme,
  buildHighlightStyle,
  buildSearchTheme,
} from "./theme";
import { wikilinkAutocomplete } from "./wikilink-autocomplete";
import type { WikilinkTargets } from "../../types";

export interface CreateMarkdownEditorOptions {
  parent: HTMLElement;
  doc: string;
  onChange: (content: string) => void;
  /** Enables [[ ]] autocomplete -- only passed by LoreEditor/CharacterEditor,
   *  never ChapterEditor (chapters are never a wikilink source). */
  wikilinkTargets?: WikilinkTargets;
}

/**
 * Minimal markdown editor setup -- deliberately not the `codemirror`
 * meta-package's basicSetup, which bundles line numbers/fold gutter/bracket
 * matching that don't suit prose. GFM adds strikethrough parsing, which base
 * @codemirror/lang-markdown doesn't include but the TinyMDE editor it
 * replaces supported.
 */
export function createMarkdownEditor({
  parent,
  doc,
  onChange,
  wikilinkTargets,
}: CreateMarkdownEditorOptions): EditorView {
  const state = EditorState.create({
    doc,
    extensions: [
      history(),
      search(),
      keymap.of([...defaultKeymap, ...historyKeymap, ...searchKeymap]),
      markdown({ extensions: [GFM] }),
      EditorView.lineWrapping,
      buildEditorTheme(),
      buildHighlightStyle(),
      buildSearchTheme(),
      buildAutocompleteTheme(),
      ...(wikilinkTargets ? [wikilinkAutocomplete(wikilinkTargets)] : []),
      EditorView.contentAttributes.of({ spellcheck: "true" }),
      EditorView.updateListener.of((update) => {
        if (update.docChanged) {
          onChange(update.state.doc.toString());
        }
      }),
    ],
  });

  return new EditorView({ state, parent });
}

/** Replaces the entire document -- used for draft recovery and discarding
 *  unsaved changes back to the last-saved snapshot (TinyMDE's setContent()
 *  equivalent; CM6 has no single-call replace, so this dispatches a
 *  full-document change transaction instead). */
export function replaceEditorContent(view: EditorView, text: string): void {
  view.dispatch({
    changes: { from: 0, to: view.state.doc.length, insert: text },
  });
}
