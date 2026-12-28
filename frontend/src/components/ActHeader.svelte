<script lang="ts">
  import type { Act } from "../types";
  import ConfirmModal from "./ConfirmModal.svelte";
  import BookLoader from "./BookLoader.svelte";

  const {
    act,
    actNumber,
    onUpdate,
    onDelete,
    onCreate = undefined,
  }: {
    act: Act;
    actNumber: number;
    onUpdate: (
      actId: number,
      updates: { title?: string; description?: string | null; starts_at_chapter?: number }
    ) => Promise<void>;
    onDelete: (actId: number) => Promise<void>;
    onCreate?: () => Promise<void>;
  } = $props();

  let editing = $state(false);
  // Populated by startEditing()/cancelEditing() so they always reflect the current act
  let editedTitle = $state("");
  let editedDescription = $state("");
  let editedStartsAt = $state(1);
  let titleInputElement = $state<HTMLInputElement>();
  let saving = $state(false);
  let showCancelConfirm = $state(false);

  function startEditing() {
    editing = true;
    editedTitle = act.title;
    editedDescription = act.description || "";
    editedStartsAt = act.starts_at_chapter || 1;
    // Focus title input after DOM updates
    setTimeout(() => {
      if (titleInputElement) {
        titleInputElement.focus();
        titleInputElement.select();
      }
    }, 0);
  }

  function handleCancelClick() {
    // Check if there are unsaved changes
    const hasChanges =
      editedTitle.trim() !== act.title ||
      editedDescription.trim() !== (act.description || "") ||
      Number(editedStartsAt) !== act.starts_at_chapter;

    if (hasChanges) {
      showCancelConfirm = true;
    } else {
      cancelEditing();
    }
  }

  function cancelEditing() {
    editing = false;
    editedTitle = act.title;
    editedDescription = act.description || "";
    editedStartsAt = act.starts_at_chapter || 1;
    showCancelConfirm = false;
  }

  async function save() {
    const trimmedTitle = editedTitle.trim();
    const trimmedDescription = editedDescription.trim();

    if (!trimmedTitle) {
      cancelEditing();
      return;
    }

    const newStartsAt = Number(editedStartsAt);
    if (!newStartsAt || newStartsAt < 1) {
      cancelEditing();
      return;
    }

    // Check if anything changed
    const descriptionChanged = trimmedDescription !== (act.description || "");
    if (
      trimmedTitle === act.title &&
      !descriptionChanged &&
      newStartsAt === act.starts_at_chapter
    ) {
      editing = false;
      return;
    }

    saving = true;
    try {
      const updates: { title?: string; description?: string | null; starts_at_chapter?: number } =
        {};

      if (trimmedTitle !== act.title) {
        updates.title = trimmedTitle;
      }

      if (descriptionChanged) {
        updates.description = trimmedDescription || null;
      }

      if (newStartsAt !== act.starts_at_chapter) {
        updates.starts_at_chapter = newStartsAt;
      }

      await onUpdate(act.id, updates);
      editing = false;
    } catch (error) {
      console.error("Failed to update act:", error);
    } finally {
      saving = false;
    }
  }

  function handleKeydown(e: KeyboardEvent) {
    if (e.key === "Enter") {
      e.preventDefault();
      save();
    } else if (e.key === "Escape") {
      e.preventDefault();
      cancelEditing();
    }
  }

  async function handleDelete() {
    await onDelete(act.id);
  }
</script>

<div class="flex items-center gap-3 mb-4 group">
  {#if editing}
    <div class="flex flex-col gap-2">
      <div class="flex items-center gap-2">
        <label for="act-title" class="text-sm font-medium w-20">Title:</label>
        <input
          id="act-title"
          bind:this={titleInputElement}
          bind:value={editedTitle}
          onkeydown={handleKeydown}
          class="input input-sm input-bordered bg-base-100"
          style="width: 300px;"
          disabled={saving}
          placeholder="Act title"
        />
      </div>
      <div class="flex items-center gap-2">
        <label for="act-subtitle" class="text-sm font-medium w-20">Subtitle:</label>
        <input
          id="act-subtitle"
          bind:value={editedDescription}
          onkeydown={handleKeydown}
          class="input input-sm input-bordered bg-base-100"
          style="width: 300px;"
          disabled={saving}
          placeholder="Optional subtitle for ePUB export"
        />
      </div>
      <div class="flex items-center gap-2">
        <label for="act-starts-at" class="text-sm font-medium w-20">Starts at:</label>
        <input
          id="act-starts-at"
          bind:value={editedStartsAt}
          onkeydown={handleKeydown}
          type="number"
          min="1"
          class="input input-sm input-bordered bg-base-100 w-24"
          disabled={saving}
          placeholder="Chapter #"
        />
        <div class="flex gap-2 ml-4">
          <button class="btn btn-sm btn-ghost" onclick={handleCancelClick} disabled={saving}>
            Cancel
          </button>
          <button class="btn btn-sm btn-primary" onclick={save} disabled={saving}>
            {#if saving}
              <BookLoader size={20} />
            {:else}
              Save
            {/if}
          </button>
        </div>
      </div>
      <span class="text-xs text-base-content/60"> Press Enter to save, Esc to cancel </span>
    </div>
  {:else if act.id === 0}
    <!-- Ghost act - placeholder that triggers act creation -->
    <button
      onclick={onCreate}
      class="flex items-center gap-2 text-xl font-bold text-base-content/50 hover:text-primary transition-colors cursor-pointer"
      title="Click to create your first act"
    >
      <span>Act {actNumber}: {act.title}</span>
      <span class="badge badge-sm badge-ghost">Click to create act</span>
      <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path
          stroke-linecap="round"
          stroke-linejoin="round"
          stroke-width="2"
          d="M12 4.5v15m7.5-7.5h-15"
        />
      </svg>
    </button>
  {:else}
    <!-- Real act -->
    <button
      type="button"
      class="text-xl font-bold cursor-pointer hover:text-primary text-left"
      onclick={startEditing}
    >
      Act {actNumber}: {act.title}
    </button>
    {#if act.starts_at_chapter}
      <span class="badge badge-sm badge-ghost hidden md:block">
        Starts at Chapter {act.starts_at_chapter}
      </span>
    {/if}

    <!-- Action Buttons (visible on hover) -->
    <div class="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
      <button class="btn btn-xs btn-ghost btn-circle" onclick={startEditing} title="Edit act">
        <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931zm0 0L19.5 7.125M18 14v4.75A2.25 2.25 0 0115.75 21H5.25A2.25 2.25 0 013 18.75V8.25A2.25 2.25 0 015.25 6H10"
          />
        </svg>
      </button>
      <button
        class="btn btn-xs btn-ghost btn-circle text-error"
        onclick={handleDelete}
        title="Delete act"
      >
        <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
          />
        </svg>
      </button>
    </div>
  {/if}
</div>

<!-- Cancel Confirmation Modal -->
<ConfirmModal
  isOpen={showCancelConfirm}
  title="Discard Changes?"
  message="You have unsaved changes. Are you sure you want to discard them?"
  confirmText="Discard"
  cancelText="Keep Editing"
  confirmClass="btn-error"
  onConfirm={cancelEditing}
  onCancel={() => {
    showCancelConfirm = false;
  }}
/>
