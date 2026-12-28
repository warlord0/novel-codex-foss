<script lang="ts">
  import { tick } from "svelte";
  import {
    applyHighlighting,
    clearHighlighting,
    goToHighlight,
  } from "../../utils/search-highlight.ts";

  // Search-match highlighting + prev/next nav for read-mode content --
  // confirmed byte-identical across LoreEditor/CharacterEditor/ChapterEditor
  // once there were three real instances to compare. Self-contained: owns
  // its own highlight state, since nothing outside this UI element reads it.

  const {
    contentDiv,
    query,
    terms = [],
    loading,
    renderedContent,
  }: {
    contentDiv: HTMLDivElement | undefined;
    query: string;
    terms?: string[];
    loading: boolean;
    renderedContent: string;
  } = $props();

  let highlights = $state<HTMLElement[]>([]);
  let currentHighlightIndex = $state(0);

  $effect(() => {
    if (renderedContent) {
      tick().then(() => {
        if (query) {
          highlights = applyHighlighting(contentDiv, query, terms);
          currentHighlightIndex = 0;
        } else {
          clearHighlighting(contentDiv);
          highlights = [];
          currentHighlightIndex = 0;
        }
      });
    }
  });
</script>

{#if query && highlights.length > 0}
  <div class="bg-warning/10 border-b border-base-300 px-6 py-1.5 flex items-center gap-3 text-sm">
    <span class="text-base-content/70">
      {highlights.length} match{highlights.length !== 1 ? "es" : ""} for "<strong>{query}</strong>"
    </span>
    <div class="ml-auto flex items-center gap-1">
      <button
        class="btn btn-xs btn-ghost"
        onclick={() =>
          (currentHighlightIndex = goToHighlight(
            highlights,
            currentHighlightIndex,
            currentHighlightIndex - 1
          ))}>↑ Prev</button
      >
      <span class="text-xs tabular-nums">{currentHighlightIndex + 1} / {highlights.length}</span>
      <button
        class="btn btn-xs btn-ghost"
        onclick={() =>
          (currentHighlightIndex = goToHighlight(
            highlights,
            currentHighlightIndex,
            currentHighlightIndex + 1
          ))}>Next ↓</button
      >
    </div>
  </div>
{:else if query && !loading && renderedContent && highlights.length === 0}
  <div class="bg-base-200 border-b border-base-300 px-6 py-1.5 text-sm text-base-content/60">
    No exact matches for "<strong>{query}</strong>" — this result was found by meaning, not exact
    words
  </div>
{/if}
