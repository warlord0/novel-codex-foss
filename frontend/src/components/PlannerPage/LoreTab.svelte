<script lang="ts">
  import { SvelteSet } from "svelte/reactivity";
  import type { LoreFolder, LoreDocumentSummary } from "../../types";
  import LoreSidebar from "./LoreSidebar.svelte";
  import { stripMarkdown } from "../../utils/formatting.ts";

  let {
    loreFolders,
    selectedFolderId,
    expandedFolders,
    editingFolderId,
    editingFolderName = $bindable(""),
    creatingFolderUnder,
    newFolderName = $bindable(""),
    showLoreSidebar,
    loreDocuments,
    filteredLoreDocuments,
    loreSearchQuery,
    showArchivedLore,
    getFolderName,
    onSelectFolder,
    onClickFolder,
    onCreateFolder,
    onEditFolder,
    onDeleteFolder,
    onSaveNewFolder,
    onCancelNewFolder,
    onSaveEditFolder,
    onCancelEditFolder,
    onMoveFolder,
    onCreateDocument,
    onViewDocument,
    onEditDocument,
    onDeleteDocument,
    onUnarchiveDocument,
    onToggleShowArchived,
    onMoveDocument,
    onUpdateSearchQuery,
    onClearSearch,
    onImportFiles,
    onToggleSidebar,
  }: {
    loreFolders: LoreFolder[];
    selectedFolderId: number | null;
    expandedFolders: Set<number>;
    editingFolderId: number | null;
    editingFolderName?: string;
    creatingFolderUnder: number | null | "none";
    newFolderName?: string;
    showLoreSidebar: boolean;
    loreDocuments: LoreDocumentSummary[];
    filteredLoreDocuments: LoreDocumentSummary[];
    loreSearchQuery: string;
    showArchivedLore: boolean;
    getFolderName: (folderId: number | null) => string | null;
    onSelectFolder: (data: { folderId: number | null }) => void;
    onClickFolder: (data: { folderId: number }) => void;
    onCreateFolder: (data: { parentFolderId: number | null }) => void;
    onEditFolder: (data: { folderId: number }) => void;
    onDeleteFolder: (data: { folderId: number }) => void;
    onSaveNewFolder: () => void;
    onCancelNewFolder: () => void;
    onSaveEditFolder: () => void;
    onCancelEditFolder: () => void;
    onMoveFolder: (data: { folderId: number; newParentId: number | null }) => void;
    onCreateDocument: () => void;
    onViewDocument: (data: { documentId: number }) => void;
    onEditDocument: (data: { documentId: number }) => void;
    onDeleteDocument: (data: { documentId: number }) => void;
    onUnarchiveDocument: (data: { documentId: number }) => void;
    onToggleShowArchived: () => void;
    onMoveDocument: (data: { documentId: number; newFolderId: number | null }) => void;
    onUpdateSearchQuery: (data: { value: string }) => void;
    onClearSearch: () => void;
    onImportFiles: (data: {
      toCreate: Array<{ title: string; content: string }>;
      skipped: string[];
      folderId: number | null;
    }) => void;
    onToggleSidebar: () => void;
  } = $props();

  let isDraggingFiles = $state(false);
  let dragCounter = $state(0);

  function handleSearchInput(e: Event) {
    const target = e.target as HTMLInputElement;
    onUpdateSearchQuery({ value: target.value });
  }

  function handleDocumentDragStart(e: DragEvent, documentId: number) {
    if (!e.dataTransfer) return;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("application/x-lore-document", JSON.stringify({ documentId }));
  }

  function isExternalFileDrag(e: DragEvent): boolean {
    if (!e.dataTransfer) return false;
    const types = Array.from(e.dataTransfer.types);
    return types.includes("Files") && !types.includes("application/x-lore-document");
  }

  function handleFileDragEnter(e: DragEvent) {
    if (!isExternalFileDrag(e)) return;
    dragCounter++;
    isDraggingFiles = true;
  }

  function handleFileDragOver(e: DragEvent) {
    if (!isExternalFileDrag(e)) return;
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
  }

  function handleFileDragLeave(e: DragEvent) {
    if (!isExternalFileDrag(e)) return;
    dragCounter--;
    if (dragCounter <= 0) {
      dragCounter = 0;
      isDraggingFiles = false;
    }
  }

  async function handleFileDrop(e: DragEvent) {
    e.preventDefault();
    dragCounter = 0;
    isDraggingFiles = false;

    if (!e.dataTransfer) return;
    if (Array.from(e.dataTransfer.types).includes("application/x-lore-document")) return;

    const mdFiles = Array.from(e.dataTransfer.files).filter(
      (f) => f.name.endsWith(".md") || f.type === "text/markdown"
    );
    if (mdFiles.length === 0) return;

    const existingTitles = new SvelteSet(
      loreDocuments
        .filter((d) => d.folder_id === selectedFolderId)
        .map((d) => d.title.toLowerCase().trim())
    );

    const toCreate: Array<{ title: string; content: string }> = [];
    const skipped: string[] = [];

    for (const file of mdFiles) {
      const text = await file.text();
      const titleMatch = text.match(/^#\s+(.+?)$/m);
      const title = titleMatch ? titleMatch[1]!.trim() : file.name.replace(/\.md$/, "");

      if (existingTitles.has(title.toLowerCase().trim())) {
        skipped.push(title);
      } else {
        toCreate.push({ title, content: text });
        existingTitles.add(title.toLowerCase().trim());
      }
    }

    if (toCreate.length > 0 || skipped.length > 0) {
      onImportFiles({ toCreate, skipped, folderId: selectedFolderId });
    }
  }
</script>

<div class="flex-1 min-w-0 flex overflow-hidden">
  <!-- Folder Sidebar (Desktop) -->
  <div class="hidden lg:flex h-full">
    <LoreSidebar
      folders={loreFolders}
      {selectedFolderId}
      {expandedFolders}
      {editingFolderId}
      bind:editingFolderName
      {creatingFolderUnder}
      bind:newFolderName
      isMobile={false}
      isVisible={true}
      {onSelectFolder}
      onClick={onClickFolder}
      {onCreateFolder}
      {onEditFolder}
      {onDeleteFolder}
      {onSaveNewFolder}
      {onCancelNewFolder}
      {onSaveEditFolder}
      {onCancelEditFolder}
      {onMoveFolder}
      {onMoveDocument}
    />
  </div>

  <!-- Mobile Sidebar Overlay -->
  {#if showLoreSidebar}
    <div
      class="fixed inset-0 bg-black/50 z-40 lg:hidden"
      onclick={onToggleSidebar}
      onkeydown={(e) => e.key === "Escape" && onToggleSidebar()}
      role="button"
      tabindex="-1"
    ></div>
    <LoreSidebar
      folders={loreFolders}
      {selectedFolderId}
      {expandedFolders}
      {editingFolderId}
      bind:editingFolderName
      {creatingFolderUnder}
      bind:newFolderName
      isMobile={true}
      isVisible={true}
      {onSelectFolder}
      onClick={onClickFolder}
      {onCreateFolder}
      {onEditFolder}
      {onDeleteFolder}
      {onSaveNewFolder}
      {onCancelNewFolder}
      {onSaveEditFolder}
      {onCancelEditFolder}
      {onMoveFolder}
      {onMoveDocument}
      onClose={onToggleSidebar}
    />
  {/if}

  <!-- Main Content Area -->
  <main class="flex-1 min-w-0 flex flex-col overflow-hidden">
    <div class="bg-base-200 border-b border-base-300 px-4 py-2">
      <div class="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
        <!-- Sidebar toggle, New Document -->
        <div class="flex items-center gap-2 shrink-0">
          <button
            class="btn btn-sm btn-ghost btn-square lg:hidden"
            onclick={onToggleSidebar}
            title="Toggle folders"
          >
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25h16.5"
              />
            </svg>
          </button>

          <button class="btn btn-sm btn-primary gap-2" onclick={onCreateDocument}>
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M12 4.5v15m7.5-7.5h-15"
              />
            </svg>
            <span class="hidden sm:inline">New Document</span>
          </button>
        </div>

        <!-- Search and show-archived -->
        <div class="flex items-center gap-2">
          <div class="relative flex-1 sm:flex-none">
            <svg
              class="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 z-10 text-base-content/50 pointer-events-none"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
              />
            </svg>
            <input
              type="text"
              placeholder="Search lore..."
              class="input input-sm input-bordered pl-10 pr-8 w-full sm:w-64"
              value={loreSearchQuery}
              oninput={handleSearchInput}
            />
            {#if loreSearchQuery}
              <button
                class="btn btn-xs btn-ghost btn-circle absolute right-1 top-1/2 -translate-y-1/2"
                onclick={onClearSearch}
                title="Clear search"
              >
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M6 18L18 6M6 6l12 12"
                  />
                </svg>
              </button>
            {/if}
          </div>

          <label class="label cursor-pointer gap-2 shrink-0">
            <span class="label-text text-sm whitespace-nowrap">Show archived</span>
            <input
              type="checkbox"
              class="toggle toggle-sm"
              checked={showArchivedLore}
              onchange={onToggleShowArchived}
            />
          </label>
        </div>
      </div>
    </div>

    <div
      class="flex-1 overflow-y-auto p-2 bg-base-200 relative"
      ondragenter={handleFileDragEnter}
      ondragover={handleFileDragOver}
      ondragleave={handleFileDragLeave}
      ondrop={handleFileDrop}
      role="region"
      aria-label="Lore documents"
    >
      {#if isDraggingFiles}
        <div
          class="absolute inset-0 z-10 flex flex-col items-center justify-center bg-base-100/80 backdrop-blur-xs pointer-events-none"
        >
          <div
            class="border-4 border-dashed border-primary rounded-2xl px-12 py-10 flex flex-col items-center gap-3 bg-base-100 shadow-xl"
          >
            <svg
              class="w-14 h-14 text-primary"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="1.5"
                d="M9 13h6m-3-3v6m5 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
              />
            </svg>
            <p class="text-lg font-semibold text-primary">Drop markdown files to import</p>
            <p class="text-sm text-base-content/60 text-center max-w-xs">
              {selectedFolderId !== null ? "Importing into current folder" : "Importing to root"}
            </p>
          </div>
        </div>
      {/if}
      {#if filteredLoreDocuments.length === 0}
        <div class="text-center py-12">
          <svg
            class="w-16 h-16 mx-auto text-base-content/30 mb-4"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
            />
          </svg>
          <h3 class="text-lg font-semibold mb-2">
            {loreSearchQuery
              ? "No matching documents"
              : selectedFolderId !== null
                ? "No documents in this folder"
                : "No lore documents yet"}
          </h3>
          <p class="text-base-content/70">
            {loreSearchQuery ? "Try adjusting your search" : "Start documenting your world lore"}
          </p>
        </div>
      {:else}
        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {#each filteredLoreDocuments as doc (doc.id)}
            <div
              class="card bg-base-100 border border-base-300 shadow-xs hover:shadow-md card-lift cursor-pointer"
              class:opacity-60={doc.is_archived}
              draggable="true"
              ondragstart={(e) => handleDocumentDragStart(e, doc.id)}
              onclick={() => onViewDocument({ documentId: doc.id })}
              onkeydown={(e) => e.key === "Enter" && onViewDocument({ documentId: doc.id })}
              role="button"
              tabindex="0"
            >
              <div class="card-body p-4">
                <div class="flex items-start justify-between mb-2">
                  <div class="flex-1">
                    <h4 class="font-semibold text-base mb-1">{doc.title}</h4>
                    <div class="flex items-center gap-1 flex-wrap">
                      {#if getFolderName(doc.folder_id)}
                        <div class="badge badge-ghost badge-sm">{getFolderName(doc.folder_id)}</div>
                      {/if}
                      {#if doc.is_archived}
                        <div class="badge badge-warning badge-sm">Archived</div>
                      {/if}
                    </div>
                  </div>
                  <div
                    class="dropdown dropdown-end"
                    onclick={(e) => e.stopPropagation()}
                    onkeydown={(e) => e.stopPropagation()}
                    role="button"
                    tabindex="0"
                  >
                    <button
                      tabindex="0"
                      class="btn btn-xs btn-ghost btn-square"
                      title="Actions"
                      onclick={(e) => e.stopPropagation()}
                    >
                      <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path
                          stroke-linecap="round"
                          stroke-linejoin="round"
                          stroke-width="2"
                          d="M12 6.75a.75.75 0 110-1.5.75.75 0 010 1.5zM12 12.75a.75.75 0 110-1.5.75.75 0 010 1.5zM12 18.75a.75.75 0 110-1.5.75.75 0 010 1.5z"
                        />
                      </svg>
                    </button>
                    <ul
                      class="dropdown-content z-[1] menu p-2 shadow-lg bg-base-200 rounded-box w-40"
                    >
                      <li>
                        <button
                          onclick={(e) => {
                            e.stopPropagation();
                            onViewDocument({ documentId: doc.id });
                          }}>Read</button
                        >
                      </li>
                      <li>
                        <button
                          onclick={(e) => {
                            e.stopPropagation();
                            onEditDocument({ documentId: doc.id });
                          }}>Edit</button
                        >
                      </li>
                      <li></li>
                      {#if doc.is_archived}
                        <li>
                          <button
                            onclick={(e) => {
                              e.stopPropagation();
                              onUnarchiveDocument({ documentId: doc.id });
                            }}>Restore</button
                          >
                        </li>
                      {:else}
                        <li>
                          <button
                            class="text-error"
                            onclick={(e) => {
                              e.stopPropagation();
                              onDeleteDocument({ documentId: doc.id });
                            }}>Archive</button
                          >
                        </li>
                      {/if}
                    </ul>
                  </div>
                </div>
                <p class="text-sm text-base-content/70 line-clamp-4">
                  {doc.content_preview ? stripMarkdown(doc.content_preview) : "No content"}
                </p>
                <button
                  class="btn btn-xs btn-ghost mt-2 self-start"
                  onclick={() => onViewDocument({ documentId: doc.id })}
                >
                  Read more →
                </button>
              </div>
            </div>
          {/each}
        </div>
      {/if}
    </div>
  </main>
</div>
