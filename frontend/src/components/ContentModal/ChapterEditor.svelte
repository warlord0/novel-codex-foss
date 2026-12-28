<script lang="ts">
  import type { EditorView } from "@codemirror/view";
  import type { ChapterTemporalMarker } from "../../types";
  import { getChapter, updateChapter, createChapter } from "../../js/api/chapters.ts";
  import { getBook } from "../../js/api/books.ts";
  import { editionsAPI } from "../../js/api/editions.ts";
  import { getProject } from "../../js/api/projects.ts";
  import { getTimelineConflicts } from "../../js/api/timeline.ts";
  import { getChapterTemporalMarker } from "../../js/api/temporal-markers.ts";
  import TimespanEditorModal from "../TimespanEditorModal.svelte";
  import { showNotification } from "../../js/utils/notifications.ts";
  import { formatTimelineDay } from "../../utils/formatting.ts";
  import { renderMarkdown } from "../../utils/markdown-render.ts";
  import { countOccurrences, termsFor } from "../../utils/search-highlight.ts";
  import { createMarkdownEditor, replaceEditorContent } from "../../js/codemirror/editor.ts";
  import { createAutosaveDraft } from "../../js/composables/useAutosaveDraft.svelte.ts";
  import { createEditorDialogChrome } from "../../js/composables/useEditorDialogChrome.svelte.ts";
  import ConfirmModal from "../ConfirmModal.svelte";
  import SearchHighlightNav from "./SearchHighlightNav.svelte";
  import BookLoader from "../BookLoader.svelte";

  // Third and final content type to own its whole dialog (see LoreEditor.svelte,
  // CharacterEditor.svelte) -- the last one still on TinyMDE before this
  // migration. AI drafting/revise-selection was dropped rather than ported
  // (didn't see real use, may be redesigned fresh against CM6 later).

  const {
    mode,
    itemId = null,
    bookId = undefined,
    nextChapterNumber = 1,
    onClose,
    onSave = undefined,
    onEdit = undefined,
    highlightQuery = "",
    highlightTerms = [],
  }: {
    mode: "read" | "edit";
    itemId?: number | null;
    bookId?: number;
    nextChapterNumber?: number;
    onClose: () => void;
    onSave?: () => Promise<void>;
    onEdit?: (id: number) => void;
    highlightQuery?: string;
    highlightTerms?: string[];
  } = $props();

  let loading = $state(true);
  let saving = $state(false);

  let chapterTitle = $state("");
  let chapterSequence = $state(1);
  let chapterContent = $state("");
  let chapterSummary = $state("");

  let editorView: EditorView | null = null;

  let renderedContent = $state("");

  interface DraftPayload {
    savedAt: number;
    content: string;
    title?: string;
    sequence?: number;
    summary?: string;
  }

  function snapshot(): DraftPayload {
    return {
      savedAt: Date.now(),
      content: chrome.currentEditorText(),
      title: chapterTitle,
      sequence: chapterSequence,
      summary: chapterSummary,
    };
  }

  function applySnapshot(snap: DraftPayload) {
    chapterTitle = snap.title ?? chapterTitle;
    chapterSequence = snap.sequence ?? chapterSequence;
    chapterSummary = snap.summary ?? chapterSummary;
  }

  const autosave = createAutosaveDraft<DraftPayload>({
    contentType: "chapter",
    idPart: () => itemId ?? `new-${bookId ?? 0}`,
    hasItemId: () => itemId !== null,
    mode: () => mode,
    loading: () => loading,
    saving: () => saving,
    editorReady: () => editorView !== null,
    snapshot,
    applySnapshot,
    replaceEditorContent: (text) => {
      if (editorView) replaceEditorContent(editorView, text);
    },
    hasRequiredFields: () => chapterTitle.trim() !== "",
    persistCurrent: () => persistCurrent(),
  });

  const chrome = createEditorDialogChrome({
    mode: () => mode,
    itemId: () => itemId,
    onClose: () => onClose(),
    onSave: () => onSave?.() ?? Promise.resolve(),
    onEdit: (id) => onEdit?.(id),
    handleSave: () => handleSave(),
    hasUnsavedChanges: () => autosave.hasUnsavedChanges(),
    confirmCancelRestore: () => autosave.confirmCancelRestore(),
    clearDraft: () => autosave.clearDraft(),
    clearTimers: () => autosave.clearTimers(),
    getEditorView: () => editorView,
    clearEditorView: () => {
      editorView = null;
    },
    getFallbackContent: () => chapterContent,
    initializeEditor,
  });

  let contentDiv = $state<HTMLDivElement>();

  let wordCount = $state(0);

  // Project/book context, shown as a breadcrumb so the modal is never just
  // an orphaned title -- resolved from the loaded chapter's own book_id, so
  // it works regardless of how the modal was opened (search, planner, …).
  let breadcrumb = $state<{ project: string; book?: string } | null>(null);

  // Timeline placement for the currently-open chapter, so the author can see
  // and set where a chapter sits in the story timeline without leaving the
  // editor — reuses the same TimespanEditorModal and conflict scan the
  // standalone Timeline page already uses.
  let chapterBookId = $state<number | null>(null);
  let chapterProjectId = $state<number | null>(null);
  let chapterMarker = $state<ChapterTemporalMarker | null>(null);
  let loadingMarker = $state(false);
  let showTimespanModal = $state(false);
  let showDraftWarningConfirm = $state(false);

  async function loadChapterBreadcrumb(forBookId: number) {
    breadcrumb = null;
    chapterBookId = forBookId;
    chapterProjectId = null;
    chapterMarker = null;
    try {
      const book = await getBook(forBookId);
      const project = await getProject(book.project_id);
      breadcrumb = { project: project.title, book: book.title };
      chapterProjectId = project.id;
      void loadChapterMarker();
    } catch {
      breadcrumb = null;
    }
  }

  async function loadChapterMarker() {
    if (!itemId) return;
    loadingMarker = true;
    try {
      chapterMarker = await getChapterTemporalMarker(itemId);
    } catch {
      chapterMarker = null;
    } finally {
      loadingMarker = false;
    }
  }

  async function handleTimespanSaved() {
    showTimespanModal = false;
    if (!chapterProjectId) return;
    await loadChapterMarker();
    try {
      const conflicts = await getTimelineConflicts(chapterProjectId);
      const errorCount = conflicts.errors.length;
      const warningCount = conflicts.warnings.length;
      if (errorCount > 0) {
        showNotification(
          `Timeline saved — ${errorCount} conflict${errorCount === 1 ? "" : "s"} found. Check the Timeline page for details.`,
          "warning"
        );
      } else if (warningCount > 0) {
        showNotification(
          `Timeline saved — ${warningCount} warning${warningCount === 1 ? "" : "s"} (e.g. large gaps). Check the Timeline page for details.`,
          "info"
        );
      } else {
        showNotification("Timeline saved — no conflicts.", "success");
      }
    } catch {
      // Non-fatal: the marker itself saved fine even if the conflict scan failed
    }
  }

  const editModeMatchCount = $derived.by(() => {
    if (mode !== "edit" || !highlightQuery) return 0;
    return termsFor(highlightQuery, chapterContent, highlightTerms).reduce(
      (total, term) => total + countOccurrences(chapterContent, term),
      0
    );
  });

  async function loadContent() {
    if (!itemId) return;

    loading = true;
    try {
      const chapter = await getChapter(itemId);
      chapterTitle = chapter.title;
      chapterSequence = chapter.sequence;
      chapterContent = chapter.content || "";
      chapterSummary = chapter.summary || "";
      void loadChapterBreadcrumb(chapter.book_id);

      if (mode === "read") {
        renderedContent = renderMarkdown(chapter.content || "");
      }

      if (mode === "edit") {
        autosave.initSnapshot();
      }
    } catch (error) {
      console.error("Failed to load chapter:", error);
      showNotification("Failed to load chapter", "error");
      onClose();
    } finally {
      loading = false;
    }
  }

  // Intentional effect: async API load keyed on itemId/mode. The modal is
  // mounted fresh per open, so this runs once on mount and again only if the
  // parent switches mode (read → edit) on the same item.
  $effect(() => {
    if (itemId !== null) {
      loadContent();
    } else if (mode === "edit") {
      loading = false;
      chapterTitle = "New Chapter";
      chapterSequence = nextChapterNumber;
      chapterContent = "";
      chapterSummary = "";
      if (bookId) void loadChapterBreadcrumb(bookId);
      autosave.initSnapshot();
    }
  });

  function initializeEditor(container: HTMLDivElement) {
    try {
      editorView = createMarkdownEditor({
        parent: container,
        doc: chapterContent,
        onChange: (content) => {
          wordCount = content.trim() ? content.trim().split(/\s+/).length : 0;
          autosave.markDirty();

          // Extract markdown H1 heading as the title if still "New Chapter"
          if (chapterTitle === "New Chapter") {
            const h1Match = content.match(/^#\s+(.+)$/m);
            if (h1Match && h1Match[1]?.trim()) {
              chapterTitle = h1Match[1].trim();
            }
          }
        },
      });
    } catch (error) {
      console.error("Failed to initialize editor:", error);
      showNotification("Failed to initialize editor", "error");
    }
  }

  async function handleSave() {
    if (mode !== "edit") return;

    if (!chapterTitle.trim()) {
      showNotification("Please enter a chapter title", "warning");
      return;
    }

    // One-time warning at the draft transition: if this book is currently
    // clean (matches its latest published edition exactly), saving is what
    // starts a draft ahead of the next one. Checked fresh here rather than
    // cached, so it stays correct even if the book was published from
    // another tab/session since the editor opened. Autosave deliberately
    // isn't gated by this -- it's silent background plumbing, not an
    // editorial checkpoint, and an unprompted confirm dialog mid-keystroke
    // would be a worse experience than the draft transition going
    // unannounced until the next manual save.
    if (chapterBookId !== null) {
      try {
        const isClean = !(await editionsAPI.hasUnreleasedChanges(chapterBookId));
        if (isClean) {
          showDraftWarningConfirm = true;
          return;
        }
      } catch {
        // Non-fatal -- don't let a failed check block saving.
      }
    }

    await doSave();
  }

  function confirmDraftWarningAndSave() {
    showDraftWarningConfirm = false;
    void doSave();
  }

  async function doSave() {
    saving = true;
    autosave.clearTimers();
    try {
      await persistCurrent();
      showNotification(`Chapter ${itemId ? "saved" : "created"} successfully`, "success");
      autosave.clearDraft();
      if (onSave) {
        await onSave();
      }
      onClose();
    } catch (error) {
      console.error("Failed to save chapter:", error);
      showNotification("Failed to save chapter", "error");
    } finally {
      saving = false;
    }
  }

  /** Persist the current editor content + fields. Shared by manual save,
   *  autosave, and the cancel-restore path. No notifications, no close. */
  async function persistCurrent() {
    const content = chrome.currentEditorText();
    const wordCountForSave = content.trim() ? content.trim().split(/\s+/).length : 0;

    const data = {
      title: chapterTitle.trim(),
      sequence: chapterSequence,
      content,
      word_count: wordCountForSave,
      summary: chapterSummary.trim() || null,
      book_id: bookId!,
    };

    if (itemId) {
      await updateChapter(itemId, data);
    } else {
      await createChapter(data);
    }
  }
</script>

<svelte:window onkeydown={chrome.handleKeydown} onbeforeunload={autosave.handleBeforeUnload} />

<!-- Modal -->
<dialog class="modal modal-open" style="padding: 0;">
  <div
    class="modal-box flex flex-col p-0 fixed inset-0 w-full h-full min-h-screen max-w-none rounded-none md:relative md:inset-auto md:w-11/12 md:max-w-6xl md:h-[95vh] md:min-h-0 md:rounded-box"
    style="margin: 0;"
  >
    {#if mode === "read"}
      <!-- READ MODE -->
      <!-- Header -->
      <div
        class="bg-base-200 border-b border-base-300 px-6 py-4 flex items-center justify-between sticky top-0 z-10"
      >
        <div class="flex-1 min-w-0">
          {#if breadcrumb}
            <div class="flex items-center gap-1 text-xs text-base-content/50 truncate mb-0.5">
              <span class="truncate">{breadcrumb.project}</span>
              {#if breadcrumb.book}
                <span>›</span>
                <span class="truncate">{breadcrumb.book}</span>
              {/if}
            </div>
          {/if}
          {#if loading}
            <div class="skeleton h-6 w-48"></div>
          {:else}
            <div class="flex items-center gap-2 min-w-0">
              <h3 class="font-bold text-lg truncate">
                Chapter {chapterSequence}: {chapterTitle}
              </h3>
              {#if itemId}
                <button
                  type="button"
                  class="badge badge-sm shrink-0 {chapterMarker
                    ? 'badge-outline'
                    : 'badge-warning badge-outline'}"
                  onclick={() => (showTimespanModal = true)}
                  title={chapterMarker?.calculated_start_day != null
                    ? `Day ${chapterMarker.calculated_start_day} — click to edit this chapter's place in the story timeline`
                    : "Set this chapter's place in the story timeline"}
                >
                  {#if loadingMarker}
                    …
                  {:else if chapterMarker?.calculated_start_day != null}
                    {formatTimelineDay(chapterMarker.calculated_start_day)}
                  {:else}
                    Not on timeline
                  {/if}
                </button>
              {/if}
            </div>
          {/if}
        </div>
        <div class="flex items-center gap-2">
          {#if onEdit && itemId}
            <button class="btn btn-sm btn-ghost gap-2" onclick={chrome.handleEditClick}>
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931zm0 0L19.5 7.125M18 14v4.75A2.25 2.25 0 0115.75 21H5.25A2.25 2.25 0 013 18.75V8.25A2.25 2.25 0 015.25 6H10"
                />
              </svg>
              Edit
            </button>
          {/if}
          <button class="btn btn-sm btn-circle btn-ghost" onclick={onClose}>✕</button>
        </div>
      </div>

      <SearchHighlightNav
        {contentDiv}
        query={highlightQuery}
        terms={highlightTerms}
        {loading}
        {renderedContent}
      />

      <!-- Content -->
      <div class="flex-1 overflow-y-auto px-4 py-3 lg:px-6 lg:py-4">
        {#if loading}
          <div class="flex items-center justify-center h-full">
            <BookLoader size={64} />
          </div>
        {:else}
          <div class="max-w-6xl mx-auto">
            <!-- Chapter summary -->
            {#if chapterSummary?.trim()}
              <div class="alert alert-info mb-4">
                <svg class="w-5 h-5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                  />
                </svg>
                <div>
                  <div class="font-semibold">Summary</div>
                  <div class="text-sm">{chapterSummary}</div>
                </div>
              </div>
            {/if}

            <!-- Main content -->
            {#if renderedContent?.trim()}
              <div class="prose max-w-none" bind:this={contentDiv}>
                <!-- renderedContent is DOMPurify-sanitized in markdown-render.ts -->
                {@html renderedContent}
              </div>
            {:else}
              <div class="text-center text-base-content/60 py-8">
                <p class="italic">No content available</p>
              </div>
            {/if}
          </div>
        {/if}
      </div>
    {:else}
      <!-- EDIT MODE -->
      <!-- Header -->
      <div class="bg-base-200 border-b border-base-300 px-6 py-4">
        <div class="flex flex-col gap-3">
          {#if breadcrumb}
            <div class="flex items-center gap-1 text-xs text-base-content/50 truncate -mb-1">
              <span class="truncate">{breadcrumb.project}</span>
              {#if breadcrumb.book}
                <span>›</span>
                <span class="truncate">{breadcrumb.book}</span>
              {/if}
            </div>
          {/if}
          <div class="flex flex-col lg:flex-row lg:items-center gap-3">
            <!-- Chapter title and sequence -->
            <div class="flex items-center gap-2 flex-1 min-w-0">
              <input
                type="text"
                bind:value={chapterTitle}
                oninput={autosave.markDirty}
                class="input input-sm input-ghost flex-1 min-w-0 font-semibold text-lg px-2 focus:input-bordered"
                placeholder="Chapter title"
                disabled={loading || saving}
              />
              <input
                type="number"
                bind:value={chapterSequence}
                oninput={autosave.markDirty}
                min="1"
                class="input input-sm input-bordered w-20"
                placeholder="#"
                disabled={loading || saving}
              />
            </div>

            <!-- Actions -->
            <div class="flex items-center justify-between lg:justify-end gap-2 shrink-0">
              <span class="text-sm text-base-content/60">{wordCount} words</span>
              {#if itemId}
                <button
                  type="button"
                  class="badge badge-sm {chapterMarker
                    ? 'badge-outline'
                    : 'badge-warning badge-outline'}"
                  onclick={() => (showTimespanModal = true)}
                  title={chapterMarker?.calculated_start_day != null
                    ? `Day ${chapterMarker.calculated_start_day} — click to edit this chapter's place in the story timeline`
                    : "Set this chapter's place in the story timeline"}
                >
                  {#if loadingMarker}
                    …
                  {:else if chapterMarker?.calculated_start_day != null}
                    {formatTimelineDay(chapterMarker.calculated_start_day)}
                  {:else}
                    Not on timeline
                  {/if}
                </button>
              {/if}
              {#if autosave.autosaveState !== "idle"}
                <span
                  class={[
                    "text-xs",
                    {
                      "text-base-content/40": autosave.autosaveState !== "error",
                      "text-error": autosave.autosaveState === "error",
                    },
                  ]}
                >
                  {#if autosave.autosaveState === "saving"}
                    Saving…
                  {:else if autosave.autosaveState === "saved"}
                    Saved
                  {:else if autosave.autosaveState === "error"}
                    Autosave failed
                  {:else}
                    Unsaved changes
                  {/if}
                </span>
              {/if}
              {#if highlightQuery && editModeMatchCount > 0}
                <span class="badge badge-warning badge-sm">
                  {editModeMatchCount} match{editModeMatchCount !== 1 ? "es" : ""}
                </span>
              {/if}
              <div class="flex items-center gap-2">
                <button
                  class="btn btn-sm btn-ghost"
                  onclick={chrome.handleCancel}
                  disabled={saving}
                >
                  Cancel
                </button>
                <button
                  class="btn btn-sm btn-primary gap-2"
                  onclick={handleSave}
                  disabled={loading || saving}
                >
                  {#if saving}
                    <BookLoader size={20} />
                  {:else}
                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path
                        stroke-linecap="round"
                        stroke-linejoin="round"
                        stroke-width="2"
                        d="M5 13l4 4L19 7"
                      />
                    </svg>
                  {/if}
                  <span class="hidden sm:inline">Save</span>
                </button>
              </div>
            </div>
          </div>

          <!-- Chapter summary -->
          <div class="flex items-center gap-2">
            <label for="chapter-summary" class="text-sm font-medium">Summary:</label>
            <input
              id="chapter-summary"
              type="text"
              bind:value={chapterSummary}
              oninput={autosave.markDirty}
              class="input input-sm input-bordered flex-1"
              placeholder="Brief chapter summary (optional)"
              disabled={loading || saving}
            />
          </div>
        </div>
      </div>

      <!-- Draft recovery banner -->
      {#if autosave.recoveredDraft}
        <div class="bg-info/10 border-b border-base-300 px-6 py-2 flex items-center gap-3 text-sm">
          <svg class="w-4 h-4 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"
            />
          </svg>
          <span>
            Recovered an unsaved draft from {new Date(
              autosave.recoveredDraft.savedAt
            ).toLocaleString()}.
          </span>
          <div class="ml-auto flex items-center gap-2">
            <button class="btn btn-xs btn-primary" onclick={autosave.restoreDraft}
              >Restore draft</button
            >
            <button class="btn btn-xs btn-ghost" onclick={autosave.dismissDraft}>Discard</button>
          </div>
        </div>
      {/if}

      <!-- Editor Container -->
      <div class="flex-1 overflow-hidden bg-base-100">
        {#if loading}
          <div class="flex items-center justify-center h-full">
            <BookLoader size={64} />
          </div>
        {:else}
          <div {@attach chrome.cm6Editor} class="w-full h-full"></div>
        {/if}
      </div>
    {/if}
  </div>

  <!-- Backdrop -->
  <form method="dialog" class="modal-backdrop">
    <button onclick={onClose}>close</button>
  </form>
</dialog>

<!-- Cancel Confirmation Modal -->
<ConfirmModal
  isOpen={chrome.showCancelConfirm}
  title="Discard Changes?"
  message="Discard your changes? The content will be restored to how it was when you opened the editor."
  confirmText="Discard"
  cancelText="Keep Editing"
  confirmClass="btn-error"
  onConfirm={chrome.confirmCancel}
  onCancel={() => {
    chrome.showCancelConfirm = false;
  }}
/>

<!-- Draft Warning Modal -->
<ConfirmModal
  isOpen={showDraftWarningConfirm}
  title="Start a New Draft?"
  message="This hasn't changed since the last published edition. Saving will start a draft ahead of the next edition -- you can publish it later from Manage Editions. Continue?"
  confirmText="Save"
  cancelText="Keep Editing"
  confirmClass="btn-primary"
  onConfirm={confirmDraftWarningAndSave}
  onCancel={() => {
    showDraftWarningConfirm = false;
  }}
/>

{#if showTimespanModal && chapterProjectId && chapterBookId && itemId}
  <TimespanEditorModal
    isOpen={true}
    projectId={chapterProjectId}
    chapterId={itemId}
    bookId={chapterBookId}
    chapterLabel={`Ch ${chapterSequence} — ${chapterTitle}`}
    marker={chapterMarker}
    onSaved={handleTimespanSaved}
    onClose={() => (showTimespanModal = false)}
  />
{/if}
