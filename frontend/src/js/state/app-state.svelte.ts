// src/js/state/app-state.svelte.ts - Global app state ($state runes)
//
// Components and modules read fields directly (reactive in templates and
// $derived) and assign to update. Deeply reactive via $state, so nested writes like
// `appState.filters.searchTerm = x` are tracked.

import type { ViewType, ChapterSummary, Character } from "../../types";

class AppState {
  // Navigation (set by the router)
  currentView = $state<ViewType>("landing");
  currentBookId = $state<number | null>(null);

  // Planner data — always reassigned wholesale from API responses, never
  // mutated in place, so raw state skips the deep-reactivity proxy.
  chapters = $state.raw<ChapterSummary[]>([]);
  characters = $state.raw<Character[]>([]);

  // Filters
  filters = $state({ searchTerm: "", sortBy: "date", groupBy: "series" });

  // Loading / error states
  loading = $state({
    projects: false,
    books: false,
    chapters: false,
    characters: false,
  });
  errors = $state<Record<string, string | null>>({});
}

export const appState = new AppState();
