<script lang="ts">
  import type { LoreFolder } from "../../types";
  import FolderEditInput from "./FolderEditInput.svelte";
  import FolderItem from "./FolderItem.svelte";

  let {
    folders,
    selectedFolderId,
    expandedFolders,
    editingFolderId,
    editingFolderName = $bindable(""),
    creatingFolderUnder,
    newFolderName = $bindable(""),
    isMobile = false,
    isVisible = true,
    onSelectFolder,
    onCreateFolder,
    onEditFolder,
    onDeleteFolder,
    onSaveNewFolder,
    onCancelNewFolder,
    onSaveEditFolder,
    onCancelEditFolder,
    onClick,
    onClose,
    onMoveFolder,
    onMoveDocument,
  }: {
    folders: LoreFolder[];
    selectedFolderId: number | null;
    expandedFolders: Set<number>;
    editingFolderId: number | null;
    editingFolderName?: string;
    creatingFolderUnder: number | null | "none";
    newFolderName?: string;
    isMobile?: boolean;
    isVisible?: boolean;
    onSelectFolder: (data: { folderId: number | null }) => void;
    onCreateFolder: (data: { parentFolderId: number | null }) => void;
    onEditFolder: (data: { folderId: number }) => void;
    onDeleteFolder: (data: { folderId: number }) => void;
    onSaveNewFolder: () => void;
    onCancelNewFolder: () => void;
    onSaveEditFolder: () => void;
    onCancelEditFolder: () => void;
    onClick: (data: { folderId: number }) => void;
    onClose?: () => void;
    onMoveFolder: (data: { folderId: number; newParentId: number | null }) => void;
    onMoveDocument: (data: { documentId: number; newFolderId: number | null }) => void;
  } = $props();

  let isRootDragOver = $state(false);

  const rootFolders = $derived(
    folders
      .filter((f) => f.parent_folder_id === null)
      .sort((a, b) => (a.position || 0) - (b.position || 0))
  );

  function handleRootDragOver(e: DragEvent) {
    if (
      !e.dataTransfer?.types.includes("application/x-lore-folder") &&
      !e.dataTransfer?.types.includes("application/x-lore-document")
    )
      return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    isRootDragOver = true;
  }

  function handleRootDragLeave() {
    isRootDragOver = false;
  }

  function handleRootDrop(e: DragEvent) {
    isRootDragOver = false;
    if (!e.dataTransfer) return;

    const docData = e.dataTransfer.getData("application/x-lore-document");
    if (docData) {
      e.preventDefault();
      try {
        const { documentId } = JSON.parse(docData) as { documentId: number };
        onMoveDocument({ documentId, newFolderId: null });
      } catch {
        // Invalid data
      }
      return;
    }

    const data = e.dataTransfer.getData("application/x-lore-folder");
    if (!data) return;
    e.preventDefault();

    try {
      const { folderId } = JSON.parse(data) as { folderId: number };
      const folder = folders.find((f) => f.id === folderId);
      if (folder?.parent_folder_id === null) return;
      onMoveFolder({ folderId, newParentId: null });
    } catch {
      // Invalid data
    }
  }
</script>

<aside
  class={[
    "bg-base-200 border-r border-base-300 w-64 shrink-0 overflow-y-auto",
    {
      hidden: isMobile && !isVisible,
      "h-full": !isMobile,
      fixed: isMobile,
      "inset-y-0": isMobile,
      "left-0": isMobile,
      "z-50": isMobile,
    },
  ]}
>
  <div class="p-4">
    <div class="flex items-center justify-between mb-4">
      <h3 class="font-semibold">Folders</h3>
      <div class="flex items-center gap-1">
        <button
          class="btn btn-xs btn-ghost btn-square"
          onclick={() => onCreateFolder({ parentFolderId: null })}
          title="New folder"
        >
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M12 4.5v15m7.5-7.5h-15"
            />
          </svg>
        </button>
        {#if isMobile}
          <button class="btn btn-xs btn-ghost btn-square" onclick={() => onClose?.()} title="Close">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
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
    </div>

    <ul class="menu w-full flex-nowrap p-0">
      <li>
        <button
          class={[
            isRootDragOver && "ring-2 ring-primary bg-primary/10",
            { "menu-active": selectedFolderId === null && !isRootDragOver },
          ]}
          onclick={() => onSelectFolder({ folderId: null })}
          ondragover={handleRootDragOver}
          ondragleave={handleRootDragLeave}
          ondrop={handleRootDrop}
        >
          All Documents
        </button>
      </li>

      {#if creatingFolderUnder === null}
        <li>
          <FolderEditInput
            bind:value={newFolderName}
            onSave={onSaveNewFolder}
            onCancel={onCancelNewFolder}
          />
        </li>
      {/if}

      {#each rootFolders as folder (folder.id)}
        <FolderItem
          {folder}
          allFolders={folders}
          level={0}
          maxLevel={3}
          {selectedFolderId}
          {expandedFolders}
          {editingFolderId}
          bind:editingFolderName
          {creatingFolderUnder}
          bind:newFolderName
          {onClick}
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
      {/each}
    </ul>
  </div>
</aside>
