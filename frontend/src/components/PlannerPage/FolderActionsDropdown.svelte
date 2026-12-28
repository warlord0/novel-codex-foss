<script lang="ts">
  const {
    folderId,
    canCreateSubfolder = true,
    onCreateSubfolder,
    onRename,
    onDelete,
  }: {
    folderId: number;
    canCreateSubfolder?: boolean;
    onCreateSubfolder: (folderId: number) => void;
    onRename: (folderId: number) => void;
    onDelete: (folderId: number) => void;
  } = $props();

  function handleCreateSubfolder(e: MouseEvent) {
    e.stopPropagation();
    onCreateSubfolder(folderId);
  }

  function handleRename(e: MouseEvent) {
    e.stopPropagation();
    onRename(folderId);
  }

  function handleDelete(e: MouseEvent) {
    e.stopPropagation();
    onDelete(folderId);
  }
</script>

<div
  class="dropdown dropdown-end shrink-0 opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity"
>
  <button
    tabindex="0"
    class="btn btn-xs btn-ghost p-0 w-5 h-5 min-h-0"
    title="Folder actions"
    onclick={(e) => e.stopPropagation()}
  >
    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path
        stroke-linecap="round"
        stroke-linejoin="round"
        stroke-width="2"
        d="M12 6.75a.75.75 0 110-1.5.75.75 0 010 1.5zM12 12.75a.75.75 0 110-1.5.75.75 0 010 1.5zM12 18.75a.75.75 0 110-1.5.75.75 0 010 1.5z"
      />
    </svg>
  </button>
  <ul
    class="dropdown-content z-[100] menu ms-0 mt-0 p-2 shadow-lg bg-base-100 border border-base-300 text-base-content rounded-box w-40 text-sm"
  >
    {#if canCreateSubfolder}
      <li>
        <button onclick={handleCreateSubfolder}>New Subfolder</button>
      </li>
    {/if}
    <li>
      <button onclick={handleRename}>Rename</button>
    </li>
    <li></li>
    <li>
      <button class="text-error" onclick={handleDelete}>Delete</button>
    </li>
  </ul>
</div>
