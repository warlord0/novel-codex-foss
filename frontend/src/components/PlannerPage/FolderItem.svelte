<script lang="ts">
  import type { LoreFolder } from "../../types";
  import FolderItem from "./FolderItem.svelte";
  import FolderEditInput from "./FolderEditInput.svelte";
  import FolderActionsDropdown from "./FolderActionsDropdown.svelte";

  let {
    folder,
    allFolders,
    level = 0,
    maxLevel = 3,
    selectedFolderId,
    expandedFolders,
    editingFolderId,
    editingFolderName = $bindable(""),
    creatingFolderUnder,
    newFolderName = $bindable(""),
    onClick,
    onCreateFolder,
    onEditFolder,
    onDeleteFolder,
    onSaveNewFolder,
    onCancelNewFolder,
    onSaveEditFolder,
    onCancelEditFolder,
    onMoveFolder,
    onMoveDocument,
  }: {
    folder: LoreFolder;
    allFolders: LoreFolder[];
    level?: number;
    maxLevel?: number;
    selectedFolderId: number | null;
    expandedFolders: Set<number>;
    editingFolderId: number | null;
    editingFolderName?: string;
    creatingFolderUnder: number | null | "none";
    newFolderName?: string;
    onClick: (data: { folderId: number }) => void;
    onCreateFolder: (data: { parentFolderId: number }) => void;
    onEditFolder: (data: { folderId: number }) => void;
    onDeleteFolder: (data: { folderId: number }) => void;
    onSaveNewFolder: () => void;
    onCancelNewFolder: () => void;
    onSaveEditFolder: () => void;
    onCancelEditFolder: () => void;
    onMoveFolder: (data: { folderId: number; newParentId: number | null }) => void;
    onMoveDocument: (data: { documentId: number; newFolderId: number | null }) => void;
  } = $props();

  let isDragOver = $state(false);

  const childFolders = $derived(
    allFolders
      .filter((f) => f.parent_folder_id === folder.id)
      .sort((a, b) => (a.position || 0) - (b.position || 0))
  );

  const hasChildren = $derived(childFolders.length > 0);
  const isExpanded = $derived(expandedFolders.has(folder.id));
  const isEditing = $derived(editingFolderId === folder.id);
  const isCreatingChild = $derived(creatingFolderUnder === folder.id);
  const isSelected = $derived(selectedFolderId === folder.id);
  const canCreateSubfolder = $derived(level < maxLevel);

  function isDescendantOf(potentialDescendantId: number, ancestorId: number): boolean {
    let currentId: number | null = potentialDescendantId;
    while (currentId !== null) {
      const currentFolder = allFolders.find((f) => f.id === currentId);
      if (!currentFolder) return false;
      if (currentFolder.parent_folder_id === ancestorId) return true;
      currentId = currentFolder.parent_folder_id;
    }
    return false;
  }

  function handleDragStart(e: DragEvent) {
    if (!e.dataTransfer) return;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("application/x-lore-folder", JSON.stringify({ folderId: folder.id }));
  }

  function handleDragOver(e: DragEvent) {
    if (!e.dataTransfer) return;
    if (
      !e.dataTransfer.types.includes("application/x-lore-folder") &&
      !e.dataTransfer.types.includes("application/x-lore-document")
    )
      return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    isDragOver = true;
  }

  function handleDragLeave() {
    isDragOver = false;
  }

  function handleDrop(e: DragEvent) {
    isDragOver = false;
    if (!e.dataTransfer) return;

    const docData = e.dataTransfer.getData("application/x-lore-document");
    if (docData) {
      e.preventDefault();
      try {
        const { documentId } = JSON.parse(docData) as { documentId: number };
        onMoveDocument({ documentId, newFolderId: folder.id });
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
      if (folderId === folder.id) return;
      if (isDescendantOf(folder.id, folderId)) return;
      if (level >= maxLevel) return;
      onMoveFolder({ folderId, newParentId: folder.id });
    } catch {
      // Invalid data
    }
  }

  function handleDragEnd() {
    isDragOver = false;
  }
</script>

<li class="min-w-0">
  {#if isEditing}
    <!-- Laid over the invisible row, so nothing around it moves -->
    <FolderEditInput
      class="absolute inset-x-0 top-0 z-10"
      bind:value={editingFolderName}
      onSave={onSaveEditFolder}
      onCancel={onCancelEditFolder}
    />
  {/if}
  <!-- overflow-visible: daisyUI clips <details>, which would cut off the actions dropdown -->
  <details class="overflow-visible" open={isExpanded}>
    <!-- Open state belongs to expandedFolders, so the native toggle is cancelled -->
    <summary
      class={[
        "group grid-cols-[minmax(0,1fr)_auto_auto]",
        isEditing && "invisible",
        !hasChildren && !isCreatingChild && "after:hidden",
        isSelected && "menu-active",
        isDragOver && "ring-2 ring-primary bg-primary/10",
      ]}
      onclick={(e) => {
        e.preventDefault();
        onClick({ folderId: folder.id });
      }}
      draggable="true"
      ondragstart={handleDragStart}
      ondragover={handleDragOver}
      ondragleave={handleDragLeave}
      ondrop={handleDrop}
      ondragend={handleDragEnd}
    >
      <span class="truncate">{folder.name}</span>
      <FolderActionsDropdown
        folderId={folder.id}
        {canCreateSubfolder}
        onCreateSubfolder={() => onCreateFolder({ parentFolderId: folder.id })}
        onRename={() => onEditFolder({ folderId: folder.id })}
        onDelete={() => onDeleteFolder({ folderId: folder.id })}
      />
    </summary>

    {#if level < maxLevel && (hasChildren || isCreatingChild)}
      <ul>
        {#if isCreatingChild}
          <li>
            <FolderEditInput
              bind:value={newFolderName}
              onSave={onSaveNewFolder}
              onCancel={onCancelNewFolder}
            />
          </li>
        {/if}

        {#each childFolders as childFolder (childFolder.id)}
          <FolderItem
            folder={childFolder}
            {allFolders}
            level={level + 1}
            {maxLevel}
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
    {/if}
  </details>
</li>
