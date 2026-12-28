/**
 * Autosave + draft-recovery state machine shared across ContentModal's
 * per-content-type leaf editors (LoreEditor, CharacterEditor, ...).
 *
 * Three layers, generalized from LoreEditor.svelte's original inline
 * implementation: a localStorage draft mirror (crash/refresh recovery), a
 * debounced server autosave for existing items (durability + history
 * snapshots via the DB trigger), and a beforeunload guard. Cancel/Discard
 * rolls the server back to the content loaded at open if an autosave has
 * persisted in the meantime.
 *
 * Snapshot shape and persistence are injected via hooks -- this module
 * doesn't know what fields a lore document vs a character has, or which
 * editor library backs the content field.
 */

const AUTOSAVE_IDLE_MS = 30_000;
const DRAFT_IDLE_MS = 2_000;

export type AutosaveState = "idle" | "pending" | "saving" | "saved" | "error";

export interface AutosaveDraftHooks<TSnap extends { savedAt: number; content: string }> {
  /** Draft key namespace, e.g. "lore" / "character". */
  contentType: string;
  /** Identifies this item within the namespace -- itemId, or a per-new-item key. */
  idPart: () => number | string;
  /** True once the item has a server id (autosave is skipped for brand-new items). */
  hasItemId: () => boolean;
  mode: () => "read" | "edit";
  loading: () => boolean;
  saving: () => boolean;
  editorReady: () => boolean;
  snapshot: () => TSnap;
  applySnapshot: (snap: TSnap) => void;
  replaceEditorContent: (content: string) => void;
  hasRequiredFields: () => boolean;
  persistCurrent: () => Promise<void>;
}

export function createAutosaveDraft<TSnap extends { savedAt: number; content: string }>(
  hooks: AutosaveDraftHooks<TSnap>
) {
  let autosaveState = $state<AutosaveState>("idle");
  let recoveredDraft = $state<TSnap | null>(null);

  let autosaveTimer: ReturnType<typeof setTimeout> | null = null;
  let draftTimer: ReturnType<typeof setTimeout> | null = null;
  // Signature of what the server currently holds (or the defaults, for new items)
  let lastPersistedSignature = "";
  // True once an autosave has written content the user may still discard
  let serverDivergedFromOriginal = false;
  let originalSnapshot: TSnap | null = null;

  function signatureOf(snap: TSnap): string {
    const { savedAt: _savedAt, ...rest } = snap;
    return JSON.stringify(rest);
  }

  function draftKey(): string {
    return `novel-codex-draft:${hooks.contentType}:${hooks.idPart()}`;
  }

  // localStorage can be full or unavailable; the mirror is best-effort
  function writeDraft() {
    if (hooks.mode() !== "edit" || hooks.loading()) return;
    const snap = hooks.snapshot();
    if (signatureOf(snap) === lastPersistedSignature) return;
    try {
      localStorage.setItem(draftKey(), JSON.stringify(snap));
    } catch {
      /* best-effort */
    }
  }

  function clearDraft() {
    try {
      localStorage.removeItem(draftKey());
    } catch {
      /* best-effort */
    }
  }

  function checkForDraft() {
    if (hooks.mode() !== "edit") return;
    let raw: string | null = null;
    try {
      raw = localStorage.getItem(draftKey());
    } catch {
      return;
    }
    if (!raw) return;
    try {
      const draft = JSON.parse(raw) as TSnap;
      if (signatureOf(draft) !== lastPersistedSignature) {
        recoveredDraft = draft;
      } else {
        clearDraft();
      }
    } catch {
      clearDraft();
    }
  }

  function restoreDraft() {
    const draft = recoveredDraft;
    if (!draft) return;
    hooks.applySnapshot(draft);
    hooks.replaceEditorContent(draft.content);
    recoveredDraft = null;
    markDirty();
  }

  function dismissDraft() {
    clearDraft();
    recoveredDraft = null;
  }

  function clearTimers() {
    if (autosaveTimer) {
      clearTimeout(autosaveTimer);
      autosaveTimer = null;
    }
    if (draftTimer) {
      clearTimeout(draftTimer);
      draftTimer = null;
    }
  }

  function markDirty() {
    if (hooks.mode() !== "edit" || hooks.loading()) return;
    if (autosaveState !== "saving") autosaveState = "pending";
    if (draftTimer) clearTimeout(draftTimer);
    draftTimer = setTimeout(writeDraft, DRAFT_IDLE_MS);
    if (autosaveTimer) clearTimeout(autosaveTimer);
    autosaveTimer = setTimeout(() => void doAutosave(), AUTOSAVE_IDLE_MS);
  }

  async function doAutosave() {
    if (hooks.mode() !== "edit" || hooks.loading() || hooks.saving() || !hooks.editorReady())
      return;
    // New items are protected by the draft mirror until the first manual save
    if (!hooks.hasItemId()) return;
    if (!hooks.hasRequiredFields()) return;

    const snap = hooks.snapshot();
    const sig = signatureOf(snap);
    if (sig === lastPersistedSignature) {
      if (autosaveState === "pending") autosaveState = "idle";
      return;
    }

    autosaveState = "saving";
    try {
      await hooks.persistCurrent();
      lastPersistedSignature = sig;
      serverDivergedFromOriginal = true;
      clearDraft();
      // Edits may have arrived while the request was in flight
      autosaveState =
        signatureOf(hooks.snapshot()) === lastPersistedSignature ? "saved" : "pending";
    } catch (error) {
      console.error("Autosave failed:", error);
      autosaveState = "error";
    }
  }

  function handleBeforeUnload(e: BeforeUnloadEvent) {
    if (hooks.mode() !== "edit" || hooks.loading()) return;
    // Flush the mirror synchronously so a refresh/crash is recoverable
    writeDraft();
    if (signatureOf(hooks.snapshot()) !== lastPersistedSignature) {
      e.preventDefault();
    }
  }

  /** Call once content is loaded (or new-item defaults are set) to establish
   *  the baseline signature autosave/cancel compare against, and check for
   *  a recoverable draft. */
  function initSnapshot() {
    originalSnapshot = hooks.snapshot();
    lastPersistedSignature = signatureOf(originalSnapshot);
    checkForDraft();
  }

  function hasUnsavedChanges(): boolean {
    return originalSnapshot
      ? signatureOf(hooks.snapshot()) !== signatureOf(originalSnapshot) ||
          serverDivergedFromOriginal
      : false;
  }

  /** Cancel/Discard path: if an autosave already persisted content past what
   *  was loaded at open, roll the server back to the original and reset the
   *  editor to match. Returns whether a restore actually happened, so the
   *  caller knows whether it needs to refresh (onSave). */
  async function confirmCancelRestore(): Promise<boolean> {
    clearTimers();
    if (
      serverDivergedFromOriginal &&
      hooks.hasItemId() &&
      originalSnapshot &&
      hooks.editorReady()
    ) {
      hooks.applySnapshot(originalSnapshot);
      hooks.replaceEditorContent(originalSnapshot.content);
      await hooks.persistCurrent();
      clearTimers();
      return true;
    }
    return false;
  }

  return {
    get autosaveState() {
      return autosaveState;
    },
    get recoveredDraft() {
      return recoveredDraft;
    },
    markDirty,
    writeDraft,
    checkForDraft,
    restoreDraft,
    dismissDraft,
    clearDraft,
    doAutosave,
    handleBeforeUnload,
    initSnapshot,
    hasUnsavedChanges,
    confirmCancelRestore,
    clearTimers,
  };
}
