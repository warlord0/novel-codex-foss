<script lang="ts">
  import type { EditorView } from "@codemirror/view";
  import type { LoreFolder, WikilinkContentType, WikilinkTargets } from "../../types";
  import {
    getLoreDocument,
    updateLoreDocument,
    createLoreDocument,
  } from "../../js/api/lore-documents.ts";
  import { getProject } from "../../js/api/projects.ts";
  import { getWikilinkTargets } from "../../js/api/wikilinks.ts";
  import { showNotification } from "../../js/utils/notifications.ts";
  import { renderMarkdownWithWikilinks } from "../../utils/wikilinks.ts";
  import { countOccurrences, termsFor } from "../../utils/search-highlight.ts";
  import { createMarkdownEditor, replaceEditorContent } from "../../js/codemirror/editor.ts";
  import { createAutosaveDraft } from "../../js/composables/useAutosaveDraft.svelte.ts";
  import { createEditorDialogChrome } from "../../js/composables/useEditorDialogChrome.svelte.ts";
  import ConfirmModal from "../ConfirmModal.svelte";
  import ContentModal from "../ContentModal.svelte";
  import SearchHighlightNav from "./SearchHighlightNav.svelte";
  import BookLoader from "../BookLoader.svelte";
  import { countWords } from "../../utils/formatting.ts";

  // Pilot migration off ContentModal.svelte: this is the first content type
  // (chapter/character/lore) to own its whole dialog rather than being one
  // branch of a shared monolith, and the first to use CodeMirror 6 instead
  // of TinyMDE. See docs/architecture/wiki-links-and-editor-plan.md.

  const {
    mode,
    itemId = null,
    projectId = undefined,
    folderId = null,
    loreFolders = [],
    onClose,
    onSave = undefined,
    onEdit = undefined,
    highlightQuery = "",
    highlightTerms = [],
  }: {
    mode: "read" | "edit";
    itemId?: number | null;
    projectId?: number;
    folderId?: number | null;
    loreFolders?: LoreFolder[];
    onClose: () => void;
    onSave?: () => Promise<void>;
    onEdit?: (id: number) => void;
    highlightQuery?: string;
    highlightTerms?: string[];
  } = $props();

  let loading = $state(true);
  let saving = $state(false);

  let loreTitle = $state("");
  let loreContent = $state("");
  // Set from `folderId` when creating a new document (effect below) or from
  // the loaded document in loadContent() -- never read before one of those runs
  let selectedLoreFolderId = $state<number | null>(null);

  let editorView: EditorView | null = null;

  let renderedContent = $state("");
  let wikilinkTargets = $state<WikilinkTargets | null>(null);
  // A clicked [[...]] link opens a nested read-only ContentModal rather
  // than navigating away from this one -- LoreEditor/CharacterEditor are
  // the only two content types wikilinks can appear in, so this is the
  // one place that ever needs to render another ContentModal from inside
  // itself. No onEdit passed through: peeking via a link is read-only.
  let wikilinkTarget = $state<{ contentType: WikilinkContentType; itemId: number } | null>(null);

  function handleContentClick(event: MouseEvent) {
    const link = (event.target as HTMLElement).closest("[data-wikilink]");
    if (!link) return;
    event.preventDefault();
    const contentType = link.getAttribute("data-content-type") as WikilinkContentType | null;
    const itemIdAttr = link.getAttribute("data-item-id");
    if (!contentType || !itemIdAttr) return;
    wikilinkTarget = { contentType, itemId: Number(itemIdAttr) };
  }

  interface DraftPayload {
    savedAt: number;
    content: string;
    title?: string;
    folderId?: number | null;
  }

  function snapshot(): DraftPayload {
    return {
      savedAt: Date.now(),
      content: chrome.currentEditorText(),
      title: loreTitle,
      folderId: selectedLoreFolderId,
    };
  }

  function applySnapshot(snap: DraftPayload) {
    loreTitle = snap.title ?? loreTitle;
    selectedLoreFolderId = snap.folderId !== undefined ? snap.folderId : selectedLoreFolderId;
  }

  const autosave = createAutosaveDraft<DraftPayload>({
    contentType: "lore",
    idPart: () => itemId ?? `new-${projectId ?? 0}`,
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
    hasRequiredFields: () => loreTitle.trim() !== "",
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
    getFallbackContent: () => loreContent,
    initializeEditor,
  });

  let contentDiv = $state<HTMLDivElement>();

  let wordCount = $state(0);

  // Project context, shown as a breadcrumb so the modal is never just an
  // orphaned title -- resolved from the loaded document's own project_id, so
  // it works regardless of how the modal was opened (search, planner, …).
  let breadcrumb = $state<{ project: string } | null>(null);

  async function loadProjectBreadcrumb(forProjectId: number) {
    breadcrumb = null;
    try {
      const project = await getProject(forProjectId);
      breadcrumb = { project: project.title };
    } catch {
      breadcrumb = null;
    }
  }

  const editModeMatchCount = $derived.by(() => {
    if (mode !== "edit" || !highlightQuery) return 0;
    return termsFor(highlightQuery, loreContent, highlightTerms).reduce(
      (total, term) => total + countOccurrences(loreContent, term),
      0
    );
  });

  async function loadContent() {
    if (!itemId) return;

    loading = true;
    try {
      const loreDoc = await getLoreDocument(itemId);
      loreTitle = loreDoc.title;
      loreContent = loreDoc.content || "";
      selectedLoreFolderId = loreDoc.folder_id || null;
      void loadProjectBreadcrumb(loreDoc.project_id);
      // Fetched for both modes -- read needs it to resolve existing
      // [[...]] links, edit needs it for autocomplete.
      wikilinkTargets = await getWikilinkTargets(loreDoc.project_id);

      if (mode === "read") {
        renderedContent = renderMarkdownWithWikilinks(
          loreDoc.content || "",
          wikilinkTargets,
          "lore"
        );
      }

      if (mode === "edit") {
        autosave.initSnapshot();
      }
    } catch (error) {
      console.error("Failed to load lore document:", error);
      showNotification("Failed to load lore document", "error");
      onClose();
    } finally {
      loading = false;
    }
  }

  async function initializeNewDocument() {
    loreTitle = "New Lore Document";
    loreContent = "";
    selectedLoreFolderId = folderId;
    if (projectId) {
      void loadProjectBreadcrumb(projectId);
      wikilinkTargets = await getWikilinkTargets(projectId);
    }
    autosave.initSnapshot();
    loading = false;
  }

  // Intentional effect: async API load keyed on itemId/mode. The modal is
  // mounted fresh per open, so this runs once on mount and again only if the
  // parent switches mode (read → edit) on the same item.
  $effect(() => {
    if (itemId !== null) {
      loadContent();
    } else if (mode === "edit") {
      loading = true;
      initializeNewDocument();
    }
  });

  function initializeEditor(container: HTMLDivElement) {
    try {
      wordCount = countWords(loreContent);
      editorView = createMarkdownEditor({
        parent: container,
        doc: loreContent,
        wikilinkTargets: wikilinkTargets ?? undefined,
        onChange: (content) => {
          wordCount = countWords(content);
          autosave.markDirty();

          // Extract markdown H1 heading as the title if still "New Lore Document"
          if (loreTitle === "New Lore Document") {
            const h1Match = content.match(/^#\s+(.+)$/m);
            if (h1Match && h1Match[1]?.trim()) {
              loreTitle = h1Match[1].trim();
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

    if (!loreTitle.trim()) {
      showNotification("Please enter a lore document title", "warning");
      return;
    }

    saving = true;
    autosave.clearTimers();
    try {
      await persistCurrent();
      showNotification(`Lore document ${itemId ? "saved" : "created"} successfully`, "success");
      autosave.clearDraft();
      if (onSave) {
        await onSave();
      }
      onClose();
    } catch (error) {
      console.error("Failed to save lore document:", error);
      showNotification("Failed to save lore document", "error");
    } finally {
      saving = false;
    }
  }

  /** Persist the current editor content + fields. Shared by manual save,
   *  autosave, and the cancel-restore path. No notifications, no close. */
  async function persistCurrent() {
    const data = {
      title: loreTitle.trim(),
      content: chrome.currentEditorText(),
      project_id: projectId!,
      folder_id: selectedLoreFolderId,
    };

    if (itemId) {
      await updateLoreDocument(itemId, data);
    } else {
      await createLoreDocument(data);
    }
  }

  // Build hierarchical folder list with indentation
  function buildFolderOptions(
    folders: LoreFolder[]
  ): Array<{ id: number | null; label: string; depth: number }> {
    const options: Array<{ id: number | null; label: string; depth: number }> = [
      { id: null, label: "Root (No folder)", depth: 0 },
    ];

    function addFolderAndChildren(parentId: number | null, depth: number) {
      const children = folders
        .filter((f) => f.parent_folder_id === parentId)
        .sort((a, b) => (a.position || 0) - (b.position || 0));

      for (const folder of children) {
        options.push({
          id: folder.id,
          label: folder.name,
          depth: depth,
        });
        addFolderAndChildren(folder.id, depth + 1);
      }
    }

    addFolderAndChildren(null, 0);
    return options;
  }

  const folderOptions = $derived(buildFolderOptions(loreFolders));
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
            </div>
          {/if}
          {#if loading}
            <div class="skeleton h-6 w-48"></div>
          {:else}
            <h3 class="font-bold text-lg truncate">
              {loreTitle}
            </h3>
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
            {#if renderedContent?.trim()}
              <!-- Click delegation for wikilinks -- the actual interactive
                   elements are the real <a> tags renderMarkdownWithWikilinks
                   injects; they're already keyboard/focus accessible on
                   their own, this div just catches bubbled clicks. -->
              <!-- svelte-ignore a11y_click_events_have_key_events -->
              <!-- svelte-ignore a11y_no_static_element_interactions -->
              <div class="prose max-w-none" bind:this={contentDiv} onclick={handleContentClick}>
                <!-- renderedContent is DOMPurify-sanitized in wikilinks.ts/markdown-render.ts -->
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
            </div>
          {/if}
          <div class="flex flex-col lg:flex-row lg:items-center gap-3">
            <!-- Lore document title -->
            <div class="flex items-center gap-2 flex-1 min-w-0">
              <input
                type="text"
                bind:value={loreTitle}
                oninput={autosave.markDirty}
                class="input input-sm input-ghost flex-1 min-w-0 font-semibold text-lg px-2"
                placeholder="Lore document title"
                disabled={loading || saving}
              />
            </div>

            <!-- Actions -->
            <div class="flex items-center justify-between lg:justify-end gap-2 shrink-0">
              <span class="text-sm text-base-content/60">{wordCount} words</span>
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

          <!-- Lore metadata -->
          <div class="flex items-center gap-2">
            <label for="lore-folder" class="text-sm font-medium">Folder:</label>
            <select
              id="lore-folder"
              bind:value={selectedLoreFolderId}
              onchange={autosave.markDirty}
              class="select select-sm flex-1 max-w-xs"
              disabled={loading || saving}
            >
              {#each folderOptions as option (option.id)}
                <option value={option.id}>
                  {" ".repeat(option.depth * 4)}{option.label}
                </option>
              {/each}
            </select>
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

{#if wikilinkTarget}
  <ContentModal
    mode="read"
    contentType={wikilinkTarget.contentType}
    itemId={wikilinkTarget.itemId}
    onClose={() => {
      wikilinkTarget = null;
    }}
  />
{/if}
