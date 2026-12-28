<script lang="ts">
  import type { CharacterWithRole } from "../../types";
  import CharacterCard from "../CharacterCard.svelte";
  import { getInitials } from "../../utils/characterHelpers.ts";
  import { hasTextFiles } from "../../utils/characterImport.ts";

  const {
    characters,
    searchQuery,
    roleFilter,
    viewMode,
    showPortraits,
    showAllCharacters,
    inBookCharacterIds,
    onUpdateSearchQuery,
    onClearSearch,
    onUpdateRoleFilter,
    onUpdateViewMode,
    onToggleShowPortraits,
    onToggleShowAllCharacters,
    onAddCharacter,
    onViewCharacter,
    onEditCharacter,
    onRemoveCharacter,
    onDeleteCharacter,
    onChangeCharacterRole,
    onImportCharacterFiles,
  }: {
    characters: CharacterWithRole[];
    searchQuery: string;
    roleFilter: string;
    viewMode: "grid" | "list";
    showPortraits: boolean;
    showAllCharacters: boolean;
    inBookCharacterIds: Set<number>;
    onUpdateSearchQuery: (data: { value: string }) => void;
    onClearSearch: () => void;
    onUpdateRoleFilter: (data: { value: string }) => void;
    onUpdateViewMode: (data: { mode: "grid" | "list" }) => void;
    onToggleShowPortraits: () => void;
    onToggleShowAllCharacters: () => void;
    onAddCharacter: () => void;
    onViewCharacter: (data: { characterId: number }) => void;
    onEditCharacter: (data: { characterId: number }) => void;
    onRemoveCharacter: (data: { characterId: number }) => void;
    onDeleteCharacter: (data: { characterId: number }) => void;
    onChangeCharacterRole: (data: { characterId: number; role: string }) => void;
    onImportCharacterFiles: (data: { files: File[] }) => void;
  } = $props();

  function handleSearchInput(e: Event) {
    const target = e.target as HTMLInputElement;
    onUpdateSearchQuery({ value: target.value });
  }

  function handleRoleFilterChange(e: Event) {
    const target = e.target as HTMLSelectElement;
    onUpdateRoleFilter({ value: target.value });
  }

  let dropCounter = $state(0);
  const isDropActive = $derived(dropCounter > 0);

  function onAreaDragEnter(e: DragEvent) {
    if (!e.dataTransfer) return;
    // Only activate for text/markdown files — images stay for portrait drops on cards
    if (!hasTextFiles(e.dataTransfer)) return;
    e.preventDefault();
    dropCounter++;
  }

  function onAreaDragOver(e: DragEvent) {
    if (!e.dataTransfer) return;
    if (!hasTextFiles(e.dataTransfer)) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
  }

  function onAreaDragLeave(e: DragEvent) {
    // Only decrement when truly leaving this element (not entering a child)
    const related = e.relatedTarget as Node | null;
    if (related && (e.currentTarget as HTMLElement).contains(related)) return;
    dropCounter = Math.max(0, dropCounter - 1);
  }

  function onAreaDrop(e: DragEvent) {
    e.preventDefault();
    dropCounter = 0;
    if (!e.dataTransfer) return;
    const files = Array.from(e.dataTransfer.files).filter((f) =>
      /\.(md|txt|markdown)$/i.test(f.name)
    );
    if (files.length > 0) {
      onImportCharacterFiles({ files });
    }
  }
</script>

<main
  class="flex-1 min-w-0 flex flex-col overflow-hidden relative"
  ondragenter={onAreaDragEnter}
  ondragover={onAreaDragOver}
  ondragleave={onAreaDragLeave}
  ondrop={onAreaDrop}
>
  <!-- Drop overlay (only shown when text/md files are dragged over) -->
  {#if isDropActive}
    <div
      class="absolute inset-0 z-50 flex flex-col items-center justify-center bg-base-100/80 backdrop-blur-xs pointer-events-none"
    >
      <div
        class="border-4 border-dashed border-primary rounded-2xl px-12 py-10 flex flex-col items-center gap-3 bg-base-100 shadow-xl"
      >
        <svg class="w-14 h-14 text-primary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="1.5"
            d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z"
          />
        </svg>
        <p class="text-lg font-semibold text-primary">Drop to import characters</p>
        <p class="text-sm text-base-content/60 text-center max-w-xs">
          Accepts <code>.md</code> and <code>.txt</code> files.<br />
          Use <code># Character Name</code> headings for multiple characters per file.
        </p>
      </div>
    </div>
  {/if}

  <!-- Character View Controls -->
  <div class="bg-base-200 border-b border-base-300 px-4 py-2">
    <div class="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
      <!-- Add, view mode, import hint -->
      <div class="flex items-center gap-2 shrink-0">
        <button class="btn btn-sm btn-primary gap-2" onclick={onAddCharacter}>
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M12 4.5v15m7.5-7.5h-15"
            />
          </svg>
          <span class="hidden sm:inline">Add Character</span>
        </button>

        <!-- View Mode Toggle -->
        <div class="btn-group shrink-0">
          <button
            class={["btn btn-sm", { "btn-active": viewMode === "grid" }]}
            onclick={() => onUpdateViewMode({ mode: "grid" })}
            title="Grid view"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M3.75 6A2.25 2.25 0 016 3.75h2.25A2.25 2.25 0 0110.5 6v2.25a2.25 2.25 0 01-2.25 2.25H6a2.25 2.25 0 01-2.25-2.25V6zM3.75 15.75A2.25 2.25 0 016 13.5h2.25a2.25 2.25 0 012.25 2.25V18a2.25 2.25 0 01-2.25 2.25H6A2.25 2.25 0 013.75 18v-2.25zM13.5 6a2.25 2.25 0 012.25-2.25H18A2.25 2.25 0 0120.25 6v2.25A2.25 2.25 0 0118 10.5h-2.25a2.25 2.25 0 01-2.25-2.25V6zM13.5 15.75a2.25 2.25 0 012.25-2.25H18a2.25 2.25 0 012.25 2.25V18A2.25 2.25 0 0118 20.25h-2.25A2.25 2.25 0 0113.5 18v-2.25z"
              />
            </svg>
          </button>
          <button
            class={["btn btn-sm", { "btn-active": viewMode === "list" }]}
            onclick={() => onUpdateViewMode({ mode: "list" })}
            title="List view"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M3.75 12h16.5m-16.5 3.75h16.5M3.75 19.5h16.5M5.625 4.5h12.75a1.875 1.875 0 010 3.75H5.625a1.875 1.875 0 010-3.75z"
              />
            </svg>
          </button>
        </div>

        <!-- Show/hide portraits -->
        <label class="label cursor-pointer gap-1.5 shrink-0">
          <span class="label-text text-sm">Portraits</span>
          <input
            type="checkbox"
            class="toggle toggle-sm"
            checked={showPortraits}
            onchange={onToggleShowPortraits}
          />
        </label>

        <!-- Show all project characters, not just those in this book -->
        <label class="label cursor-pointer gap-1.5 shrink-0">
          <span class="label-text text-sm">All characters</span>
          <input
            type="checkbox"
            class="toggle toggle-sm"
            checked={showAllCharacters}
            onchange={onToggleShowAllCharacters}
          />
        </label>

        <!-- Import hint (subtle) -->
        <div
          class="hidden lg:flex items-center gap-1 text-xs text-base-content/40 shrink-0"
          title="Drop .md or .txt files here to import characters"
        >
          <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12"
            />
          </svg>
          <span>Drop .md/.txt to import</span>
        </div>
      </div>

      <!-- Search and role filter -->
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
            placeholder="Search characters..."
            class="input input-sm input-bordered pl-10 pr-8 w-full sm:w-64"
            value={searchQuery}
            oninput={handleSearchInput}
          />
          {#if searchQuery}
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

        <!-- Role Filter -->
        <select
          class="select select-sm select-bordered shrink-0 w-32"
          value={roleFilter}
          onchange={handleRoleFilterChange}
        >
          <option value="all">All Roles</option>
          <option value="protagonist">Protagonist</option>
          <option value="antagonist">Antagonist</option>
          <option value="supporting">Supporting</option>
        </select>
      </div>
    </div>
  </div>

  <!-- Characters List -->
  <div class="flex-1 overflow-y-auto p-2 bg-base-200">
    {#if characters.length === 0}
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
            d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z"
          />
        </svg>
        <h3 class="text-lg font-semibold mb-2">
          {searchQuery || roleFilter !== "all" ? "No matching characters" : "No characters yet"}
        </h3>
        <p class="text-base-content/70">
          {searchQuery || roleFilter !== "all"
            ? "Try adjusting your filters"
            : "Start by adding characters to your book"}
        </p>
      </div>
    {:else if viewMode === "grid"}
      <div
        class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-6 gap-4"
      >
        {#each characters as character (character.id)}
          <CharacterCard
            {character}
            role={character.role || "character"}
            isFavourite={character.is_favourite || false}
            {showPortraits}
            isInBook={inBookCharacterIds.has(character.id)}
            {showAllCharacters}
            onView={(id) => onViewCharacter({ characterId: id })}
            onEdit={(id) => onEditCharacter({ characterId: id })}
            onRemove={(id) => onRemoveCharacter({ characterId: id })}
            onDelete={(id) => onDeleteCharacter({ characterId: id })}
            onDescriptionClick={(id) => onViewCharacter({ characterId: id })}
            onRoleChange={(id, role) => onChangeCharacterRole({ characterId: id, role })}
          />
        {/each}
      </div>
    {:else}
      <!-- List view -->
      <div class="space-y-2">
        {#each characters as character (character.id)}
          <div
            class={[
              "card bg-base-100 border shadow-xs hover:shadow-md card-lift",
              showAllCharacters && inBookCharacterIds.has(character.id)
                ? "border-primary/40"
                : "border-base-300",
            ]}
          >
            <div class="card-body p-4 flex-row items-center gap-4">
              <div class="avatar avatar-placeholder">
                <div class="bg-neutral text-neutral-content rounded-full w-12">
                  <span>{getInitials(character.name)}</span>
                </div>
              </div>
              <div class="flex-1">
                <h3 class="font-semibold">{character.name}</h3>
                <p class="text-sm text-base-content/70">{character.role}</p>
              </div>
              <button
                class="btn btn-sm btn-ghost"
                onclick={() => onEditCharacter({ characterId: character.id })}
              >
                Edit
              </button>
            </div>
          </div>
        {/each}
      </div>
    {/if}
  </div>
</main>
