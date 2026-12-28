<script lang="ts">
  import { onMount } from "svelte";
  import { SvelteMap } from "svelte/reactivity";
  import type { Character } from "../types";
  import { showNotification } from "../js/utils/notifications.ts";
  import { booksAPI, charactersAPI } from "../js/api/index.ts";
  import ConfirmModal from "./ConfirmModal.svelte";
  import BookLoader from "./BookLoader.svelte";

  const {
    bookId,
    projectId,
    existingCharacterIds,
    onClose,
    onComplete,
    onCreateNewCharacter,
  }: {
    bookId: number;
    projectId: number;
    existingCharacterIds: number[];
    onClose: () => void;
    onComplete: () => Promise<void>;
    onCreateNewCharacter: () => void;
  } = $props();

  let loading = $state(true);
  let saving = $state(false);
  let availableCharacters = $state.raw<Character[]>([]);
  const selectedCharacters = new SvelteMap<number, string>(); // characterId -> role
  let searchQuery = $state("");
  let showCancelConfirm = $state(false);

  const filteredCharacters = $derived(
    availableCharacters.filter((char) =>
      char.name.toLowerCase().includes(searchQuery.toLowerCase())
    )
  );

  onMount(async () => {
    await loadAvailableCharacters();
  });

  async function loadAvailableCharacters() {
    loading = true;
    try {
      // Get all characters for the project
      const allCharacters = await charactersAPI.getByProject(projectId);

      // Filter out characters already in the book
      availableCharacters = allCharacters.filter(
        (char: Character) => !existingCharacterIds.includes(char.id)
      );
    } catch (error) {
      console.error("Failed to load characters:", error);
      showNotification("Failed to load characters", "error");
    } finally {
      loading = false;
    }
  }

  function toggleCharacter(characterId: number) {
    if (selectedCharacters.has(characterId)) {
      selectedCharacters.delete(characterId);
    } else {
      selectedCharacters.set(characterId, "character"); // Default role
    }
  }

  function updateRole(characterId: number, role: string) {
    selectedCharacters.set(characterId, role);
  }

  async function handleAdd() {
    if (selectedCharacters.size === 0) {
      showNotification("Please select at least one character", "warning");
      return;
    }

    saving = true;
    try {
      // Add each selected character to the book
      const promises = Array.from(selectedCharacters.entries()).map(([characterId, role]) =>
        booksAPI.addCharacterToBook(bookId, {
          character_id: characterId,
          role: role || "character",
        })
      );

      await Promise.all(promises);

      showNotification(
        `Added ${selectedCharacters.size} character${selectedCharacters.size > 1 ? "s" : ""} to book`,
        "success"
      );

      await onComplete();
      onClose();
    } catch (error) {
      console.error("Failed to add characters:", error);
      showNotification("Failed to add characters to book", "error");
    } finally {
      saving = false;
    }
  }

  function handleCancel() {
    if (selectedCharacters.size > 0) {
      showCancelConfirm = true;
    } else {
      onClose();
    }
  }

  function confirmCancel() {
    showCancelConfirm = false;
    onClose();
  }

  function handleKeydown(e: KeyboardEvent) {
    if (e.key === "Escape" && !saving) {
      handleCancel();
    }
  }

  function handleCreateNew() {
    onCreateNewCharacter();
  }
</script>

<svelte:window onkeydown={handleKeydown} />

<!-- Modal -->
<dialog class="modal modal-open !p-0">
  <div
    class="modal-box flex flex-col p-0 fixed inset-0 w-full h-full max-w-none rounded-none md:relative md:w-11/12 md:max-w-3xl md:max-h-[90vh] md:h-auto md:rounded-box md:p-6"
  >
    <!-- Header -->
    <div class="flex items-start justify-between mb-4 px-6 pt-6 md:px-0 md:pt-0">
      <div>
        <h3 class="font-bold text-lg">Add Characters to Book</h3>
        <p class="text-sm text-base-content/60 mt-0.5">
          Select characters from this project to add.
        </p>
      </div>
      <button
        class="btn btn-sm btn-circle btn-ghost ml-4 shrink-0"
        onclick={handleCancel}
        disabled={saving}>✕</button
      >
    </div>

    <!-- Search and Create New -->
    <div class="flex gap-2 mb-4 px-6 lg:px-0">
      <input
        type="text"
        bind:value={searchQuery}
        placeholder="Search characters..."
        class="input input-bordered input-sm flex-1"
        disabled={loading || saving}
      />
      <button
        class="btn btn-sm btn-primary gap-2"
        onclick={handleCreateNew}
        disabled={loading || saving}
      >
        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M12 4v16m8-8H4"
          />
        </svg>
        New Character
      </button>
    </div>

    <!-- Characters List -->
    <div class="flex-1 overflow-y-auto mb-4 border-0 lg:border lg:border-base-300 lg:rounded-lg">
      {#if loading}
        <div class="flex items-center justify-center py-8">
          <BookLoader size={64} />
        </div>
      {:else if filteredCharacters.length === 0}
        <div class="text-center py-8 text-base-content/60">
          {#if availableCharacters.length === 0}
            <p>All characters in this project are already added to this book.</p>
            <p class="text-sm mt-2">Create a new character to add more.</p>
          {:else}
            <p>No characters found matching "{searchQuery}"</p>
          {/if}
        </div>
      {:else}
        <div class="divide-y divide-base-300">
          {#each filteredCharacters as character (character.id)}
            {@const isSelected = selectedCharacters.has(character.id)}
            {@const role = selectedCharacters.get(character.id) || "character"}
            <div class="p-3 hover:bg-base-200 transition-colors">
              <div class="flex items-start gap-3">
                <!-- Checkbox -->
                <input
                  type="checkbox"
                  checked={isSelected}
                  onchange={() => toggleCharacter(character.id)}
                  class="checkbox checkbox-sm mt-1"
                  disabled={saving}
                />

                <!-- Character Info -->
                <div class="flex-1 min-w-0">
                  <div class="font-semibold">{character.name}</div>
                  {#if character.aliases?.trim()}
                    <div class="text-xs text-base-content/60">
                      Also known as: {character.aliases}
                    </div>
                  {/if}
                  {#if character.description?.trim()}
                    <div class="text-sm text-base-content/70 mt-1 line-clamp-2">
                      {character.description}
                    </div>
                  {/if}

                  <!-- Role Input (shown when selected) -->
                  {#if isSelected}
                    <div class="mt-2">
                      <select
                        value={role}
                        onchange={(e) => updateRole(character.id, e.currentTarget.value)}
                        class="select select-sm select-bordered w-full max-w-xs"
                        disabled={saving}
                      >
                        <option value="protagonist">Protagonist</option>
                        <option value="antagonist">Antagonist</option>
                        <option value="supporting">Supporting</option>
                        <option value="minor">Minor</option>
                        <option value="character">Character</option>
                      </select>
                    </div>
                  {/if}
                </div>
              </div>
            </div>
          {/each}
        </div>
      {/if}
    </div>

    <!-- Footer -->
    <div class="mt-4 pt-4 border-t border-base-300 px-6 pb-6 lg:px-0 lg:pb-0 shrink-0">
      <div class="flex items-center justify-between gap-2 flex-wrap">
        <!-- Selection summary -->
        <div class="text-xs">
          {#if selectedCharacters.size > 0}
            <span class="badge badge-primary badge-sm">
              {selectedCharacters.size} character{selectedCharacters.size > 1 ? "s" : ""} selected
            </span>
          {:else}
            <span class="text-base-content/40 italic">No characters selected</span>
          {/if}
        </div>
        <div class="flex gap-2">
          <button class="btn btn-ghost btn-sm" onclick={handleCancel} disabled={saving}>
            Cancel
          </button>
          <button
            class="btn btn-primary btn-sm"
            onclick={handleAdd}
            disabled={loading || saving || selectedCharacters.size === 0}
          >
            {#if saving}
              <BookLoader size={20} />
            {/if}
            Add to Book
          </button>
        </div>
      </div>
    </div>
  </div>

  <!-- Backdrop -->
  <form method="dialog" class="modal-backdrop">
    <button onclick={handleCancel}>close</button>
  </form>
</dialog>

<!-- Cancel Confirmation Modal -->
<ConfirmModal
  isOpen={showCancelConfirm}
  title="Discard Selection?"
  message="You have selected characters. Are you sure you want to discard your selection?"
  confirmText="Discard"
  cancelText="Keep Editing"
  confirmClass="btn-error"
  onConfirm={confirmCancel}
  onCancel={() => {
    showCancelConfirm = false;
  }}
/>
