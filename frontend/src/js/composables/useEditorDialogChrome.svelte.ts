import { untrack } from "svelte";
import type { EditorView } from "@codemirror/view";
import { showNotification } from "../utils/notifications.ts";

/**
 * Dialog-lifecycle behavior shared across ContentModal's per-content-type
 * leaf editors (LoreEditor, CharacterEditor, ChapterEditor) -- confirmed
 * byte-identical across all three once there were three real instances to
 * compare, rather than guessed at from one. Covers: Escape/Ctrl+S handling,
 * the Edit button, cancel/discard (including the autosave-rollback path),
 * and the CodeMirror mount/teardown attachment. Content-type-specific save
 * logic (validation, the actual API call) stays injected via hooks.
 */

export interface EditorDialogChromeHooks {
  mode: () => "read" | "edit";
  itemId: () => number | null;
  /** Wrap prop callbacks in a closure at the call site (e.g. `() => onClose()`)
   *  rather than passing the prop directly -- otherwise this only captures
   *  the prop's initial value instead of staying reactive. `onSave`/`onEdit`
   *  are optional at the component's prop level, but the wrapper passed here
   *  should always be a function that safely no-ops (`onSave?.()`). */
  onClose: () => void;
  onSave: () => Promise<void>;
  onEdit: (id: number) => void;
  handleSave: () => void | Promise<void>;
  hasUnsavedChanges: () => boolean;
  confirmCancelRestore: () => Promise<boolean>;
  clearDraft: () => void;
  clearTimers: () => void;
  getEditorView: () => EditorView | null;
  clearEditorView: () => void;
  getFallbackContent: () => string;
  initializeEditor: (container: HTMLDivElement) => void;
}

export function createEditorDialogChrome(hooks: EditorDialogChromeHooks) {
  let showCancelConfirm = $state(false);

  function currentEditorText(): string {
    return hooks.getEditorView()?.state.doc.toString() ?? hooks.getFallbackContent();
  }

  function handleCancel() {
    if (hooks.mode() !== "edit") return;

    if (hooks.hasUnsavedChanges()) {
      showCancelConfirm = true;
      return;
    }
    hooks.clearDraft();
    hooks.onClose();
  }

  async function confirmCancel() {
    showCancelConfirm = false;

    // An autosave may have persisted content the user is now discarding —
    // roll the server back to what was loaded when the editor opened. The
    // autosaved text remains recoverable from history.
    try {
      const restored = await hooks.confirmCancelRestore();
      if (restored) {
        await hooks.onSave();
      }
    } catch (error) {
      console.error("Failed to restore original after autosave:", error);
      showNotification("Could not restore the original version — check history", "error");
    }

    hooks.clearDraft();
    hooks.onClose();
  }

  function handleKeydown(e: KeyboardEvent) {
    if (e.key === "Escape") {
      if (hooks.mode() === "edit") {
        handleCancel();
      } else {
        hooks.onClose();
      }
    }
    if (e.key === "s" && (e.ctrlKey || e.metaKey) && hooks.mode() === "edit") {
      e.preventDefault();
      void hooks.handleSave();
    }
  }

  function handleEditClick() {
    const id = hooks.itemId();
    if (id) {
      hooks.onEdit(id);
    }
  }

  // Attachment for the edit-mode container: CodeMirror owns all DOM inside
  // the node, so Svelte never diffs against it. Runs when the container
  // mounts (mode === "edit" && !loading) and tears the editor down when it
  // leaves. untrack() keeps reactive reads inside init from re-running the
  // attachment.
  function cm6Editor(node: HTMLDivElement) {
    untrack(() => hooks.initializeEditor(node));
    return () => destroyEditor();
  }

  function destroyEditor() {
    hooks.clearTimers();
    hooks.getEditorView()?.destroy();
    hooks.clearEditorView();
  }

  return {
    get showCancelConfirm() {
      return showCancelConfirm;
    },
    set showCancelConfirm(value: boolean) {
      showCancelConfirm = value;
    },
    currentEditorText,
    handleCancel,
    confirmCancel,
    handleKeydown,
    handleEditClick,
    cm6Editor,
  };
}
