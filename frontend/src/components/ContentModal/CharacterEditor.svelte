<script lang="ts">
  import type { EditorView } from "@codemirror/view";
  import {
    getCharacter,
    updateCharacter,
    createCharacter,
    uploadCharacterPortrait,
    deleteCharacterPortrait,
  } from "../../js/api/characters.ts";
  import CONFIG from "../../js/config.ts";
  import { booksAPI } from "../../js/api/index.ts";
  import { getProject } from "../../js/api/projects.ts";
  import { getWikilinkTargets } from "../../js/api/wikilinks.ts";
  import { showNotification } from "../../js/utils/notifications.ts";
  import { renderMarkdownWithWikilinks } from "../../utils/wikilinks.ts";
  import { countOccurrences, termsFor } from "../../utils/search-highlight.ts";
  import { createMarkdownEditor, replaceEditorContent } from "../../js/codemirror/editor.ts";
  import { createAutosaveDraft } from "../../js/composables/useAutosaveDraft.svelte.ts";
  import { createEditorDialogChrome } from "../../js/composables/useEditorDialogChrome.svelte.ts";
  import type {
    CharacterBookAppearance,
    CharacterFirstAppearance,
    WikilinkContentType,
    WikilinkTargets,
  } from "../../types";
  import ConfirmModal from "../ConfirmModal.svelte";
  import ContentModal from "../ContentModal.svelte";
  import SearchHighlightNav from "./SearchHighlightNav.svelte";
  import BookLoader from "../BookLoader.svelte";

  // Second content type to own its whole dialog (see LoreEditor.svelte) --
  // uses the shared autosave composable from day one instead of duplicating
  // it, now that Lore has proven the machinery out.

  const {
    mode,
    itemId = null,
    projectId = undefined,
    bookId = undefined,
    onClose,
    onSave = undefined,
    onEdit = undefined,
    highlightQuery = "",
    highlightTerms = [],
  }: {
    mode: "read" | "edit";
    itemId?: number | null;
    projectId?: number;
    bookId?: number;
    onClose: () => void;
    onSave?: () => Promise<void>;
    onEdit?: (id: number) => void;
    highlightQuery?: string;
    highlightTerms?: string[];
  } = $props();

  let loading = $state(true);
  let saving = $state(false);

  let characterName = $state("");
  let characterAliases = $state("");
  let characterDescription = $state("");
  let skipInCharacterFinder = $state(false);
  let isFavourite = $state(false);
  let characterPortraitImage = $state<string | null>(null);
  let characterPortraitX = $state(50);
  let characterPortraitY = $state(20);
  let characterPortraitZoom = $state(1.0);
  let characterBookAppearances = $state<CharacterBookAppearance[]>([]);
  let characterFirstAppearance = $state<CharacterFirstAppearance | null>(null);
  let portraitUploading = $state(false);
  let portraitPreviewEl = $state<HTMLDivElement>();
  let previewDragCounter = $state(0);

  let panDragging = $state(false);
  let panStartX = $state(0);
  let panStartY = $state(0);
  let panOriginX = $state(50);
  let panOriginY = $state(20);

  const previewDragOver = $derived(previewDragCounter > 0);

  const portraitUrl = $derived(
    characterPortraitImage
      ? `${CONFIG.API_BASE_URL.replace("/api/v1", "")}/${characterPortraitImage}`
      : null
  );

  function onPanMouseDown(e: MouseEvent) {
    if (!portraitUrl) return;
    panDragging = true;
    panStartX = e.clientX;
    panStartY = e.clientY;
    panOriginX = characterPortraitX;
    panOriginY = characterPortraitY;
    e.preventDefault();
  }

  function onPanMouseMove(e: MouseEvent) {
    if (!panDragging || !portraitPreviewEl) return;
    const rect = portraitPreviewEl.getBoundingClientRect();
    const dx = e.clientX - panStartX;
    const dy = e.clientY - panStartY;
    // Dragging right pans left (we pull the image right, revealing left side)
    characterPortraitX = Math.max(0, Math.min(100, panOriginX - (dx / rect.width) * 100));
    characterPortraitY = Math.max(0, Math.min(100, panOriginY - (dy / rect.height) * 100));
  }

  function onPanMouseUp() {
    panDragging = false;
  }

  function onPreviewDragEnter(e: DragEvent) {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault();
    previewDragCounter++;
  }

  function onPreviewDragOver(e: DragEvent) {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
  }

  function onPreviewDragLeave() {
    previewDragCounter = Math.max(0, previewDragCounter - 1);
  }

  async function onPreviewDrop(e: DragEvent) {
    e.preventDefault();
    previewDragCounter = 0;
    if (!itemId) return;
    const file = e.dataTransfer?.files?.[0];
    if (!file || !["image/jpeg", "image/png", "image/webp"].includes(file.type)) return;

    portraitUploading = true;
    try {
      const result = await uploadCharacterPortrait(itemId, file);
      characterPortraitImage = result.portrait_image;
      showNotification("Portrait uploaded", "success");
    } catch {
      showNotification("Failed to upload portrait", "error");
    } finally {
      portraitUploading = false;
    }
  }

  async function handlePortraitDelete() {
    if (!itemId || !characterPortraitImage) return;

    portraitUploading = true;
    try {
      await deleteCharacterPortrait(itemId);
      characterPortraitImage = null;
      showNotification("Portrait removed", "success");
    } catch {
      showNotification("Failed to remove portrait", "error");
    } finally {
      portraitUploading = false;
    }
  }

  let editorView: EditorView | null = null;

  let renderedContent = $state("");
  let wikilinkTargets = $state<WikilinkTargets | null>(null);
  // See LoreEditor.svelte's identical wikilink click-to-nested-modal setup.
  let wikilinkTarget = $state<{ contentType: WikilinkContentType; itemId: number } | null>(null);

  // Books aren't a wikilink target (WikilinkContentType is lore/character/
  // chapter only) -- they get a real page, so this is a full navigation
  // (closes the modal first) rather than the wikilinkTarget modal-stack
  // pattern above. Same window.location.hash convention as ProjectsPage's
  // book-card click handler.
  function goToBook(bookId: number) {
    onClose();
    window.location.hash = `#/book/${bookId}`;
  }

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
    name?: string;
    aliases?: string;
    skipInCharacterFinder?: boolean;
    isFavourite?: boolean;
  }

  function snapshot(): DraftPayload {
    return {
      savedAt: Date.now(),
      content: chrome.currentEditorText(),
      name: characterName,
      aliases: characterAliases,
      skipInCharacterFinder,
      isFavourite,
    };
  }

  function applySnapshot(snap: DraftPayload) {
    characterName = snap.name ?? characterName;
    characterAliases = snap.aliases ?? characterAliases;
    skipInCharacterFinder = snap.skipInCharacterFinder ?? skipInCharacterFinder;
    isFavourite = snap.isFavourite ?? isFavourite;
  }

  const autosave = createAutosaveDraft<DraftPayload>({
    contentType: "character",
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
    hasRequiredFields: () => characterName.trim() !== "",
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
    getFallbackContent: () => characterDescription,
    initializeEditor,
  });

  let contentDiv = $state<HTMLDivElement>();

  let wordCount = $state(0);

  // Project context, shown as a breadcrumb so the modal is never just an
  // orphaned title -- resolved from the loaded character's own project_id, so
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
    return termsFor(highlightQuery, characterDescription, highlightTerms).reduce(
      (total, term) => total + countOccurrences(characterDescription, term),
      0
    );
  });

  async function loadContent() {
    if (!itemId) return;

    loading = true;
    try {
      const character = await getCharacter(itemId);
      characterName = character.name;
      characterAliases = character.aliases || "";
      characterDescription = character.description || "";
      skipInCharacterFinder = character.skip_in_character_finder || false;
      isFavourite = character.is_favourite || false;
      characterPortraitImage = character.portrait_image || null;
      characterPortraitX = character.portrait_x ?? 50;
      characterPortraitY = character.portrait_y ?? 20;
      characterPortraitZoom = character.portrait_zoom ?? 1.0;
      characterBookAppearances = character.book_appearances ?? [];
      characterFirstAppearance = character.first_appearance ?? null;
      void loadProjectBreadcrumb(character.project_id);
      // Fetched for both modes -- read needs it to resolve existing
      // [[...]] links, edit needs it for autocomplete.
      wikilinkTargets = await getWikilinkTargets(character.project_id);

      if (mode === "read") {
        renderedContent = renderMarkdownWithWikilinks(
          character.description || "",
          wikilinkTargets,
          "character"
        );
      }

      if (mode === "edit") {
        autosave.initSnapshot();
      }
    } catch (error) {
      console.error("Failed to load character:", error);
      showNotification("Failed to load character", "error");
      onClose();
    } finally {
      loading = false;
    }
  }

  async function initializeNewCharacter() {
    characterName = "New Character";
    characterAliases = "";
    characterDescription = "";
    skipInCharacterFinder = false;
    isFavourite = false;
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
      initializeNewCharacter();
    }
  });

  function initializeEditor(container: HTMLDivElement) {
    try {
      editorView = createMarkdownEditor({
        parent: container,
        doc: characterDescription,
        wikilinkTargets: wikilinkTargets ?? undefined,
        onChange: (content) => {
          wordCount = content.trim() ? content.trim().split(/\s+/).length : 0;
          autosave.markDirty();
        },
      });
    } catch (error) {
      console.error("Failed to initialize editor:", error);
      showNotification("Failed to initialize editor", "error");
    }
  }

  async function handleSave() {
    if (mode !== "edit") return;

    if (!characterName.trim()) {
      showNotification("Please enter a character name", "warning");
      return;
    }

    saving = true;
    autosave.clearTimers();
    try {
      await persistCurrent();
      showNotification(`Character ${itemId ? "saved" : "created"} successfully`, "success");
      autosave.clearDraft();
      if (onSave) {
        await onSave();
      }
      onClose();
    } catch (error) {
      console.error("Failed to save character:", error);
      showNotification("Failed to save character", "error");
    } finally {
      saving = false;
    }
  }

  /** Persist the current editor content + fields. Shared by manual save,
   *  autosave, and the cancel-restore path. No notifications, no close. */
  async function persistCurrent() {
    const data = {
      name: characterName.trim(),
      aliases: characterAliases.trim() || null,
      description: chrome.currentEditorText(),
      skip_in_character_finder: skipInCharacterFinder,
      is_favourite: isFavourite,
      project_id: projectId!,
      portrait_x: characterPortraitX,
      portrait_y: characterPortraitY,
      portrait_zoom: characterPortraitZoom,
    };

    if (itemId) {
      await updateCharacter(itemId, data);
    } else {
      const newCharacter = await createCharacter(data);
      // Auto-add to current book so it appears immediately
      if (bookId) {
        await booksAPI
          .addCharacterToBook(bookId, { character_id: newCharacter.id, role: "character" })
          .catch(() => {
            // Ignore if relationship already exists
          });
      }
    }
  }
</script>

<svelte:window
  onkeydown={chrome.handleKeydown}
  onmousemove={onPanMouseMove}
  onmouseup={onPanMouseUp}
  onbeforeunload={autosave.handleBeforeUnload}
/>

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
              {characterName}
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
            {#if characterAliases?.trim()}
              <div class="alert mb-4">
                <svg class="w-5 h-5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                  />
                </svg>
                <div>
                  <div class="font-semibold">Also known as:</div>
                  <div class="text-sm">{characterAliases}</div>
                </div>
              </div>
            {/if}

            <div class="flex flex-col gap-3 mb-4 lg:mb-6">
              <!-- Badges -->
              {#if isFavourite || skipInCharacterFinder}
                <div class="flex flex-wrap gap-2">
                  {#if isFavourite}
                    <div class="badge badge-warning gap-1">
                      <svg class="w-3 h-3" fill="currentColor" viewBox="0 0 24 24">
                        <path
                          d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"
                        />
                      </svg>
                      Favourite
                    </div>
                  {/if}
                  {#if skipInCharacterFinder}
                    <div class="badge badge-ghost gap-1">
                      <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path
                          stroke-linecap="round"
                          stroke-linejoin="round"
                          stroke-width="2"
                          d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l3.59 3.59m0 0A9.953 9.953 0 0112 5c4.478 0 8.268 2.943 9.543 7a10.025 10.025 0 01-4.132 5.411m0 0L21 21"
                        />
                      </svg>
                      Hidden from Finder
                    </div>
                  {/if}
                </div>
              {/if}
            </div>

            {#if characterFirstAppearance}
              <!-- Single overall first appearance, not one per book -- see
                   the character card's book/first-appearance summary. -->
              <div class="text-sm text-base-content/70 mb-3">
                First appears in Ch. {characterFirstAppearance.chapter_sequence}
                {#if characterFirstAppearance.chapter_title}: {characterFirstAppearance.chapter_title}{/if}
                of
                <button
                  type="button"
                  class="link link-primary link-hover font-medium"
                  onclick={() => goToBook(characterFirstAppearance!.book_id)}
                >
                  {characterFirstAppearance.book_title}
                </button>
              </div>
            {/if}

            {#if characterBookAppearances.length > 0}
              <!-- Flat title list, deliberately no per-book chapter data -->
              <div class="mb-4 lg:mb-6">
                <div class="text-sm font-semibold text-base-content/70 mb-1">Appears in</div>
                <ul class="flex flex-wrap gap-x-3 gap-y-1 text-sm">
                  {#each characterBookAppearances as appearance (appearance.book_id)}
                    <li>
                      <button
                        type="button"
                        class="link link-primary link-hover"
                        onclick={() => goToBook(appearance.book_id)}
                      >
                        {appearance.book_title}
                      </button>
                    </li>
                  {/each}
                </ul>
              </div>
            {/if}

            {#if renderedContent?.trim()}
              <!-- See LoreEditor.svelte's identical wikilink click-delegation note. -->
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
            <!-- Character name -->
            <div class="flex items-center gap-2 flex-1 min-w-0">
              <input
                type="text"
                bind:value={characterName}
                oninput={autosave.markDirty}
                class="input input-sm input-ghost flex-1 min-w-0 font-semibold text-lg px-2 focus:input-bordered"
                placeholder="Character name"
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

          <!-- Character metadata + portrait side by side -->
          <div class="flex gap-4 items-start">
            <!-- Fields -->
            <div class="flex flex-col gap-2 flex-1 min-w-0">
              <div class="flex items-center gap-2 flex-wrap">
                <label for="character-aliases" class="text-sm font-medium">Aliases:</label>
                <input
                  id="character-aliases"
                  type="text"
                  bind:value={characterAliases}
                  oninput={autosave.markDirty}
                  class="input input-sm input-bordered flex-1 min-w-0"
                  placeholder="Other names (optional)"
                  disabled={loading || saving}
                />
              </div>
              <div class="flex flex-wrap gap-4">
                <label class="label cursor-pointer gap-2">
                  <input
                    type="checkbox"
                    bind:checked={isFavourite}
                    onchange={autosave.markDirty}
                    class="checkbox checkbox-sm"
                    disabled={loading || saving}
                  />
                  <span class="label-text">Favourite</span>
                </label>
                <label class="label cursor-pointer gap-2">
                  <input
                    type="checkbox"
                    bind:checked={skipInCharacterFinder}
                    onchange={autosave.markDirty}
                    class="checkbox checkbox-sm"
                    disabled={loading || saving}
                  />
                  <span class="label-text">Hide from Finder</span>
                </label>
              </div>
            </div>

            <!-- Portrait image — stacked layout -->
            <div class="portrait-section">
              <!-- Preview: pan by dragging, drop to upload/replace -->
              <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
              <div
                bind:this={portraitPreviewEl}
                class={[
                  "portrait-preview rounded-sm border overflow-hidden bg-base-200 relative",
                  {
                    "border-base-300": !previewDragOver,
                    "border-primary": previewDragOver,
                    "ring-2": previewDragOver,
                    "ring-primary": previewDragOver,
                    "cursor-grab": !!portraitUrl && !panDragging && !previewDragOver,
                    "cursor-grabbing": panDragging,
                    "cursor-copy": previewDragOver,
                  },
                ]}
                onmousedown={onPanMouseDown}
                ondragenter={onPreviewDragEnter}
                ondragover={onPreviewDragOver}
                ondragleave={onPreviewDragLeave}
                ondrop={onPreviewDrop}
                role="img"
                aria-label="Character portrait"
              >
                {#if portraitUrl}
                  <img
                    src={portraitUrl}
                    alt="Portrait preview"
                    class="portrait-preview-img"
                    style="object-position: {characterPortraitX}% {characterPortraitY}%; transform: scale({characterPortraitZoom}); transform-origin: {characterPortraitX}% {characterPortraitY}%;"
                    draggable="false"
                  />
                {:else}
                  <!-- Empty drop zone -->
                  <div
                    class="w-full h-full flex flex-col items-center justify-center gap-2 text-base-content/40 select-none p-3"
                  >
                    <svg class="w-8 h-8" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path
                        stroke-linecap="round"
                        stroke-linejoin="round"
                        stroke-width="1.5"
                        d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12"
                      />
                    </svg>
                    <span class="text-xs text-center leading-tight"
                      >Drop image<br />to set portrait</span
                    >
                  </div>
                {/if}

                <!-- Remove button — top-right corner -->
                {#if characterPortraitImage && !portraitUploading}
                  <button
                    class="absolute top-1 right-1 btn btn-circle btn-xs bg-base-100/80 hover:bg-error hover:text-error-content border-0 shadow-sm"
                    onclick={(e) => {
                      e.stopPropagation();
                      handlePortraitDelete();
                    }}
                    title="Remove portrait"
                  >
                    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path
                        stroke-linecap="round"
                        stroke-linejoin="round"
                        stroke-width="2.5"
                        d="M6 18L18 6M6 6l12 12"
                      />
                    </svg>
                  </button>
                {/if}

                <!-- Drop overlay -->
                {#if previewDragOver}
                  <div
                    class="absolute inset-0 bg-primary/20 flex items-center justify-center pointer-events-none"
                  >
                    <span
                      class="text-xs font-medium text-primary bg-base-100/90 rounded-sm px-2 py-1"
                    >
                      {characterPortraitImage ? "Drop to replace" : "Drop to set portrait"}
                    </span>
                  </div>
                {/if}

                <!-- Upload spinner -->
                {#if portraitUploading}
                  <div class="absolute inset-0 bg-base-100/60 flex items-center justify-center">
                    <BookLoader size={40} />
                  </div>
                {/if}

                <!-- Hint strip at bottom -->
                {#if portraitUrl && !previewDragOver && !panDragging}
                  <div
                    class="absolute bottom-0 left-0 right-0 flex justify-center pb-1 pointer-events-none"
                  >
                    <span class="text-[9px] text-white/60 bg-black/25 rounded-sm px-1.5 py-0.5"
                      >drag to reposition</span
                    >
                  </div>
                {/if}
              </div>

              <!-- Zoom slider (only when portrait exists) -->
              {#if characterPortraitImage}
                <div class="flex items-center gap-2 text-xs text-base-content/60 mt-2">
                  <svg
                    class="w-3.5 h-3.5 shrink-0"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0zM10 7v3m0 0v3m0-3h3m-3 0H7"
                    />
                  </svg>
                  <input
                    type="range"
                    min="1"
                    max="3"
                    step="0.05"
                    bind:value={characterPortraitZoom}
                    class="range range-xs flex-1"
                  />
                  <span class="tabular-nums w-8 text-right"
                    >{characterPortraitZoom.toFixed(1)}×</span
                  >
                </div>
              {/if}

              {#if !itemId}
                <p class="text-xs text-base-content/50 mt-2">
                  Save the character first to add a portrait.
                </p>
              {/if}
            </div>
            <!-- end portrait-section -->
          </div>
          <!-- end character metadata + portrait wrapper -->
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

<style>
  .portrait-section {
    width: 200px;
    flex-shrink: 0;
  }

  .portrait-preview {
    width: 100%;
    aspect-ratio: 3 / 4;
    position: relative;
  }

  .portrait-preview-img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
    user-select: none;
    -webkit-user-drag: none;
  }
</style>
