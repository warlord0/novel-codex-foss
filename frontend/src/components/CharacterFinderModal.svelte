<script lang="ts">
  import { onMount } from "svelte";
  import { SvelteSet } from "svelte/reactivity";
  import { apiClient } from "../js/api/client.ts";
  import { chapterCharactersAPI } from "../js/api/chapter-characters.ts";
  import { booksAPI } from "../js/api/index.ts";
  import { showNotification } from "../js/utils/notifications.ts";
  import type { Character } from "../types/index.ts";
  import BookLoader from "./BookLoader.svelte";

  const {
    chapterId = null,
    bookId,
    existingBookCharacterIds = [],
    bookCharacters = [],
    onClose,
    onComplete = undefined,
  }: {
    chapterId?: number | null;
    bookId: number;
    existingBookCharacterIds?: number[];
    bookCharacters?: Character[];
    onClose: () => void;
    onComplete?: (addedCharacterIds: number[]) => Promise<void>;
  } = $props();

  interface CharacterMatch {
    character_id: number;
    character_name: string;
    mention_count: number;
    is_featured: boolean;
    already_associated: boolean;
    contexts: string[];
  }

  interface CharacterFinderResponse {
    chapter_title: string;
    matches: CharacterMatch[];
  }

  let loading = $state(true);
  let chapterTitle = $state("");
  let newMatches = $state.raw<CharacterMatch[]>([]);
  let alreadyAssociated = $state.raw<CharacterMatch[]>([]);
  const selectedCharacterIds = new SvelteSet<number>();
  let adding = $state(false);
  let manualSearchQuery = $state("");

  const foundCharacterIds = $derived(
    new Set([
      ...newMatches.map((m) => m.character_id),
      ...alreadyAssociated.map((m) => m.character_id),
    ])
  );

  const manualPool = $derived(bookCharacters.filter((c) => !foundCharacterIds.has(c.id)));

  const filteredManualPool = $derived(
    manualSearchQuery.trim()
      ? manualPool.filter(
          (c) =>
            c.name.toLowerCase().includes(manualSearchQuery.toLowerCase()) ||
            (c.aliases ?? "").toLowerCase().includes(manualSearchQuery.toLowerCase())
        )
      : manualPool
  );

  $effect(() => {
    if (chapterId) {
      loadCharacters();
    }
  });

  onMount(() => {
    // Close any open dropdowns when modal opens
    const activeElement = document.activeElement as HTMLElement;
    if (activeElement) {
      activeElement.blur();
    }

    // Close any DaisyUI dropdowns by blurring all dropdown triggers
    document.querySelectorAll(".dropdown [tabindex]").forEach((elem) => {
      (elem as HTMLElement).blur();
    });

    // Close details elements
    document.querySelectorAll("details[open]").forEach((details) => {
      (details as HTMLDetailsElement).removeAttribute("open");
    });
  });

  async function loadCharacters() {
    if (!chapterId) return;

    loading = true;
    try {
      const response = await apiClient.get<CharacterFinderResponse>(
        `/character-finder/chapters/${chapterId}`
      );

      if (!response || !response.matches) {
        throw new Error("Invalid response from character finder");
      }

      chapterTitle = response.chapter_title;
      newMatches = response.matches.filter((m) => !m.already_associated);
      alreadyAssociated = response.matches.filter((m) => m.already_associated);

      // Pre-select featured characters
      selectedCharacterIds.clear();
      for (const m of newMatches.filter((m) => m.is_featured)) {
        selectedCharacterIds.add(m.character_id);
      }
    } catch (error) {
      console.error("Failed to find characters:", error);
      showNotification("Failed to find characters in chapter", "error");
      onClose();
    } finally {
      loading = false;
    }
  }

  function toggleCharacter(characterId: number) {
    if (selectedCharacterIds.has(characterId)) {
      selectedCharacterIds.delete(characterId);
    } else {
      selectedCharacterIds.add(characterId);
    }
  }

  async function handleAddCharacters() {
    if (selectedCharacterIds.size === 0) {
      onClose();
      return;
    }

    adding = true;
    try {
      // Add characters to chapter
      const chapterPromises = Array.from(selectedCharacterIds).map((characterId) =>
        chapterCharactersAPI.create(chapterId!, characterId)
      );

      // Also add characters to book if they're not already in the book
      const bookPromises = Array.from(selectedCharacterIds)
        .filter((characterId) => !existingBookCharacterIds.includes(characterId))
        .map((characterId) =>
          booksAPI.addCharacterToBook(bookId, {
            character_id: characterId,
            role: "character", // Default role
          })
        );

      await Promise.all([...chapterPromises, ...bookPromises]);

      showNotification(
        `Added ${selectedCharacterIds.size} character${selectedCharacterIds.size === 1 ? "" : "s"} to chapter`,
        "success"
      );

      onClose();

      if (onComplete) {
        await onComplete(Array.from(selectedCharacterIds));
      }
    } catch (error) {
      console.error("Failed to add characters:", error);
      showNotification("Failed to add characters", "error");
    } finally {
      adding = false;
    }
  }

  function handleKeydown(e: KeyboardEvent) {
    if (e.key === "Escape") {
      onClose();
    }
  }

  function stripMarkdown(text: string): string {
    return text
      .replace(/[*_~`]/g, "")
      .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .replace(/^#+\s+/gm, "");
  }
</script>

<svelte:window onkeydown={handleKeydown} />

<!-- Modal -->
<dialog class="modal modal-open !p-0">
  <div
    class="modal-box flex flex-col p-4 md:p-6 fixed inset-0 w-full h-full max-w-none rounded-none md:relative md:w-11/12 md:max-w-4xl md:max-h-[90vh] md:h-auto md:rounded-box"
  >
    <!-- Header -->
    <div class="flex items-start justify-between mb-4 shrink-0">
      <div>
        <h3 class="font-bold text-lg">Character Finder</h3>
        <p class="text-sm text-base-content/60 mt-0.5">
          Chapter: <span class="font-semibold">{chapterTitle}</span>
        </p>
      </div>
      <button class="btn btn-sm btn-ghost btn-circle ml-4 shrink-0" onclick={onClose}>✕</button>
    </div>

    {#if loading}
      <div class="flex items-center justify-center py-12">
        <div class="flex flex-col items-center gap-4">
          <BookLoader size={64} />
          <p class="text-sm text-base-content/70">Analyzing chapter content...</p>
        </div>
      </div>
    {:else}
      <div class="flex-1 overflow-y-auto">
        {#if newMatches.length === 0 && alreadyAssociated.length === 0 && manualPool.length === 0}
          <div class="flex flex-col items-center justify-center py-12">
            <svg
              class="w-16 h-16 text-base-content/30 mb-4"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M9.172 16.172a4 4 0 015.656 0M9 10h.01M15 10h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
              />
            </svg>
            <h4 class="text-lg font-semibold mb-2">No Characters Found</h4>
            <p class="text-sm text-base-content/70 text-center">
              No character names were found in this chapter's content and no book characters are
              available to add.
            </p>
          </div>
        {:else}
          {#if newMatches.length > 0}
            <div class="mb-4">
              <p class="text-sm font-semibold text-success mb-2">
                Found {newMatches.length} character{newMatches.length === 1 ? "" : "s"}
              </p>
              <div class="space-y-3">
                {#each newMatches as match (match.character_id)}
                  <div class="card bg-base-200 border border-base-300">
                    <div class="card-body p-4">
                      <div class="flex items-center gap-2 mb-2">
                        <input
                          id="char-{match.character_id}"
                          type="checkbox"
                          class="checkbox checkbox-primary shrink-0"
                          checked={selectedCharacterIds.has(match.character_id)}
                          onchange={() => toggleCharacter(match.character_id)}
                        />
                        <label
                          for="char-{match.character_id}"
                          class="font-semibold cursor-pointer flex-1"
                        >
                          {match.character_name}
                        </label>
                      </div>
                      <div class="flex items-center gap-2 pl-8">
                        {#if match.is_featured}
                          <span class="badge badge-success badge-sm">Featured</span>
                        {:else}
                          <span class="badge badge-ghost badge-sm">Mentioned</span>
                        {/if}
                        <span class="badge badge-sm badge-ghost"
                          >{match.mention_count} mention{match.mention_count === 1 ? "" : "s"}</span
                        >
                      </div>

                      {#if match.contexts.length > 0}
                        <div class="text-sm space-y-1 mt-3">
                          <p class="font-semibold text-base-content/70 mb-1">Context:</p>
                          <!-- unkeyed: plain-text snippets with no identity, list never reordered -->
                          {#each match.contexts as context, index (index)}
                            <p class="text-base-content/80 italic pl-3 border-l-2 border-base-300">
                              "{stripMarkdown(context)}"
                            </p>
                          {/each}
                        </div>
                      {/if}
                    </div>
                  </div>
                {/each}
              </div>
            </div>
          {/if}

          {#if alreadyAssociated.length > 0}
            {#if newMatches.length > 0}
              <div class="divider"></div>
            {/if}
            <div class="mb-4">
              <p class="text-sm font-semibold text-base-content/60 mb-2">
                Already Associated ({alreadyAssociated.length})
              </p>
              <div class="space-y-2">
                {#each alreadyAssociated as match (match.character_id)}
                  <div class="flex items-center justify-between p-2 bg-base-200 rounded-sm text-sm">
                    <div class="flex items-center gap-2">
                      <svg
                        class="w-4 h-4 text-success"
                        fill="none"
                        stroke="currentColor"
                        viewBox="0 0 24 24"
                      >
                        <path
                          stroke-linecap="round"
                          stroke-linejoin="round"
                          stroke-width="2"
                          d="M5 13l4 4L19 7"
                        />
                      </svg>
                      <span class="font-medium">{match.character_name}</span>
                    </div>
                    <div class="flex items-center gap-2">
                      {#if match.is_featured}
                        <span class="badge badge-success badge-xs">Featured</span>
                      {:else}
                        <span class="badge badge-ghost badge-xs">Mentioned</span>
                      {/if}
                      <span class="text-base-content/60"
                        >{match.mention_count} mention{match.mention_count === 1 ? "" : "s"}</span
                      >
                    </div>
                  </div>
                {/each}
              </div>
            </div>
          {/if}

          {#if manualPool.length > 0}
            {#if newMatches.length > 0 || alreadyAssociated.length > 0}
              <div class="divider"></div>
            {/if}
            <div class="mb-4">
              <p class="text-sm font-semibold text-base-content/70 mb-1">Add manually</p>
              <p class="text-xs text-base-content/50 mb-3">
                Characters in this book not found in the text — useful for POV characters or silent
                presences.
              </p>
              <input
                type="text"
                class="input input-bordered input-sm w-full mb-3"
                placeholder="Search characters..."
                bind:value={manualSearchQuery}
              />
              {#if filteredManualPool.length === 0}
                <p class="text-sm text-base-content/50 text-center py-4">
                  No characters match your search.
                </p>
              {:else}
                <div class="space-y-1">
                  {#each filteredManualPool as character (character.id)}
                    <div class="flex items-center gap-2 p-2 rounded-sm hover:bg-base-200">
                      <input
                        id="manual-char-{character.id}"
                        type="checkbox"
                        class="checkbox checkbox-primary checkbox-sm shrink-0"
                        checked={selectedCharacterIds.has(character.id)}
                        onchange={() => toggleCharacter(character.id)}
                      />
                      <label
                        for="manual-char-{character.id}"
                        class="cursor-pointer flex-1 text-sm font-medium"
                      >
                        {character.name}
                        {#if character.aliases}
                          <span class="text-base-content/50 font-normal ml-1"
                            >({character.aliases})</span
                          >
                        {/if}
                      </label>
                    </div>
                  {/each}
                </div>
              {/if}
            </div>
          {/if}
        {/if}
      </div>

      <div class="mt-4 pt-4 border-t border-base-300 shrink-0">
        {#if newMatches.length > 0 || manualPool.length > 0}
          <div class="flex items-center justify-between gap-2 flex-wrap">
            <!-- Selection count summary -->
            <div class="text-xs text-base-content/50">
              {#if selectedCharacterIds.size > 0}
                <span class="badge badge-primary badge-sm"
                  >{selectedCharacterIds.size} selected</span
                >
              {:else}
                <span class="italic">No characters selected</span>
              {/if}
            </div>
            <div class="flex gap-2">
              <button
                type="button"
                class="btn btn-ghost btn-sm"
                onclick={onClose}
                disabled={adding}
              >
                Cancel
              </button>
              <button
                type="button"
                class="btn btn-primary btn-sm gap-2"
                onclick={handleAddCharacters}
                disabled={adding || selectedCharacterIds.size === 0}
              >
                {#if adding}
                  <BookLoader size={20} />
                  Adding…
                {:else}
                  <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M12 4v16m8-8H4"
                    />
                  </svg>
                  Add Selected{selectedCharacterIds.size > 0
                    ? ` (${selectedCharacterIds.size})`
                    : ""}
                {/if}
              </button>
            </div>
          </div>
        {:else}
          <div class="flex justify-end">
            <button type="button" class="btn btn-primary btn-sm" onclick={onClose}>Close</button>
          </div>
        {/if}
      </div>
    {/if}
  </div>

  <!-- Backdrop -->
  <form method="dialog" class="modal-backdrop">
    <button onclick={onClose}>close</button>
  </form>
</dialog>
