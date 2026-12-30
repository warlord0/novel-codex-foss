<script lang="ts">
  import type { ChapterSummary, Character } from "../types/index.js";
  import { formatWordCount, stripMarkdown } from "../utils/formatting.js";
  import CharacterPopover from "./CharacterPopover.svelte";

  // Extended character type with optional role
  interface CharacterWithRole extends Character {
    role?: string;
  }

  const {
    chapter,
    characters = [],
    historyCount = 0,
    isFirst = false,
    isLast = false,
    onRead,
    onEdit,
    onFindCharacters,
    onViewHistory,
    onDelete,
    onMoveUp,
    onMoveDown,
    onPreviewClick,
    onRemoveCharacter,
  }: {
    chapter: ChapterSummary;
    characters?: CharacterWithRole[];
    historyCount?: number;
    isFirst?: boolean;
    isLast?: boolean;
    onRead: (chapterId: number) => void;
    onEdit: (chapterId: number) => void;
    onFindCharacters: (chapterId: number) => void;
    onViewHistory: (chapterId: number) => void;
    onDelete: (chapterId: number) => void;
    onMoveUp: (chapterId: number) => void;
    onMoveDown: (chapterId: number) => void;
    onPreviewClick: (chapterId: number) => void;
    onRemoveCharacter: (chapterId: number, characterId: number) => void;
  } = $props();

  const hasHistory = $derived(historyCount > 0);
  const hasContent = $derived(chapter.content_preview?.trim());

  // Popover state
  let hoveredCharacter = $state<CharacterWithRole | null>(null);
  let hoveredBadgeElement = $state<HTMLElement | null>(null);
  let popoverTimeout = $state<number | null>(null);

  function handleCharacterMouseEnter(character: CharacterWithRole, event: MouseEvent) {
    if (popoverTimeout) {
      clearTimeout(popoverTimeout);
    }
    hoveredCharacter = character;
    hoveredBadgeElement = event.currentTarget as HTMLElement;
  }

  function handleCharacterMouseLeave() {
    if (popoverTimeout) {
      clearTimeout(popoverTimeout);
    }
    popoverTimeout = window.setTimeout(() => {
      hoveredCharacter = null;
      hoveredBadgeElement = null;
    }, 100);
  }

  // Get badge class for role - moved from old character-renderer.ts
  function getRoleBadgeClass(role: string = "character"): string {
    switch (role.toLowerCase()) {
      case "protagonist":
        return "badge-success";
      case "antagonist":
        return "badge-error";
      case "supporting":
        return "badge-secondary";
      default:
        return "badge-ghost";
    }
  }
</script>

<div
  class="card bg-base-100 border border-base-300 shadow-xs hover:shadow-md card-lift chapter-drop-zone"
  data-chapter-id={chapter.id}
>
  <div class="card-body p-4">
    <!-- Header with title and controls -->
    <div class="flex items-start justify-between">
      <div class="flex-1">
        <div class="flex items-center gap-2 mb-1">
          <span class="badge badge-sm">Chapter {chapter.sequence}</span>
          <span class="text-xs text-base-content/60">
            - {formatWordCount(chapter.word_count || 0)}
          </span>
        </div>
        <h4 class="font-semibold text-base">{chapter.title}</h4>
      </div>

      <!-- Controls -->
      <div class="flex items-center gap-1">
        <!-- Resequencing controls -->
        <div class="join join-vertical">
          <button
            class="join-item btn btn-xs btn-ghost btn-square"
            disabled={isFirst}
            onclick={() => onMoveUp(chapter.id)}
            title="Move chapter up"
          >
            <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M5 15l7-7 7 7"
              />
            </svg>
          </button>
          <button
            class="join-item btn btn-xs btn-ghost btn-square"
            disabled={isLast}
            onclick={() => onMoveDown(chapter.id)}
            title="Move chapter down"
          >
            <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M19 9l-7 7-7-7"
              />
            </svg>
          </button>
        </div>

        <!-- Actions dropdown -->
        <div class="dropdown dropdown-end">
          <button tabindex="0" class="btn btn-xs btn-ghost btn-square" title="Actions">
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M12 6.75a.75.75 0 110-1.5.75.75 0 010 1.5zM12 12.75a.75.75 0 110-1.5.75.75 0 010 1.5zM12 18.75a.75.75 0 110-1.5.75.75 0 010 1.5z"
              />
            </svg>
          </button>
          <ul class="dropdown-content z-[100] menu p-2 shadow-lg bg-base-200 rounded-box w-48">
            <li>
              <button onclick={() => onRead(chapter.id)}>
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M12 6.042A8.967 8.967 0 006 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 016 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 016-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0018 18a8.967 8.967 0 00-6 2.292m0-14.25v14.25"
                  />
                </svg>
                Read Chapter
              </button>
            </li>
            <li>
              <button onclick={() => onEdit(chapter.id)}>
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931zm0 0L19.5 7.125M18 14v4.75A2.25 2.25 0 0115.75 21H5.25A2.25 2.25 0 013 18.75V8.25A2.25 2.25 0 015.25 6H10"
                  />
                </svg>
                Edit Chapter
              </button>
            </li>
            <li>
              <button onclick={() => onFindCharacters(chapter.id)}>
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607zM15 10.5a3 3 0 11-6 0 3 3 0 016 0z"
                  />
                </svg>
                Character Finder
              </button>
            </li>
            <li class={{ disabled: !hasHistory }}>
              <button
                onclick={() => hasHistory && onViewHistory(chapter.id)}
                class={hasHistory ? "" : "text-base-content/30 cursor-not-allowed"}
                title={hasHistory
                  ? `View ${historyCount} version${historyCount === 1 ? "" : "s"}`
                  : "No history available"}
              >
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"
                  />
                </svg>
                View History{hasHistory ? ` (${historyCount})` : ""}
              </button>
            </li>
            <li></li>
            <li>
              <button onclick={() => onDelete(chapter.id)}>
                <svg
                  class="w-4 h-4 text-error"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M14.74 9l-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 01-2.244 2.077H8.084a2.25 2.25 0 01-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 00-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 013.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 00-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 00-7.5 0"
                  />
                </svg>
                <span class="text-error">Delete Chapter</span>
              </button>
            </li>
          </ul>
        </div>
      </div>
    </div>

    <!-- Preview text -->
    <div
      role="button"
      tabindex="0"
      class="text-sm text-base-content/70 mt-2 line-clamp-4 cursor-pointer hover:text-base-content transition-colors"
      onclick={() => onPreviewClick(chapter.id)}
      onkeydown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          onPreviewClick(chapter.id);
        }
      }}
    >
      {#if hasContent}
        {stripMarkdown(chapter.content_preview || "")}
      {:else}
        <span class="italic text-base-content/40">No content yet. Click to edit.</span>
      {/if}
    </div>

    <!-- Characters -->
    <div
      class="flex flex-wrap gap-1 mt-2 min-h-[28px] chapter-characters-container"
      data-chapter-id={chapter.id}
    >
      {#if characters.length > 0}
        {#each characters as character (character.id)}
          {@const badgeClass = getRoleBadgeClass(character.role)}
          <div role="list" class="flex flex-wrap gap-2">
            <span
              role="listitem"
              class="badge badge-sm {badgeClass} gap-1"
              data-character-id={character.id}
              onmouseenter={(e) => handleCharacterMouseEnter(character, e)}
              onmouseleave={handleCharacterMouseLeave}
            >
              {character.name}
              <svg
                onclick={(e) => {
                  e.stopPropagation();
                  onRemoveCharacter(chapter.id, character.id);
                }}
                onkeydown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.stopPropagation();
                    onRemoveCharacter(chapter.id, character.id);
                  }
                }}
                role="button"
                tabindex="0"
                data-chapter-id={chapter.id}
                data-character-id={character.id}
                aria-label="Remove character from chapter"
                class="size-[1em] cursor-pointer hover:text-error remove-chapter-character-btn"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            </span>
          </div>
        {/each}
      {/if}
    </div>
  </div>
</div>

<!-- Character Popover -->
{#if hoveredCharacter && hoveredBadgeElement}
  <CharacterPopover
    characterName={hoveredCharacter.name}
    characterDescription={hoveredCharacter.description ?? undefined}
    triggerElement={hoveredBadgeElement}
  />
{/if}
