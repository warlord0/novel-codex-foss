<script lang="ts">
  import { SvelteMap, SvelteSet } from "svelte/reactivity";
  import { tick } from "svelte";
  import {
    hybridSearchChapters,
    hybridSearchLore,
    hybridSearchCharacters,
  } from "../js/api/search.ts";
  import { getBooks } from "../js/api/books.ts";
  import { getProject } from "../js/api/projects.ts";
  import type { Book } from "../types";
  import ContentModal from "./ContentModal.svelte";
  import BookLoader from "./BookLoader.svelte";

  type ItemType = "chapter" | "lore" | "character";

  interface PaletteItem {
    type: ItemType;
    id: number;
    label: string;
    sub: string;
    snippetHtml: string;
    // Document-side words FTS matched (stemmed variants included), extracted
    // from the snippet's [[...]] markers; empty for semantic-only hits
    matchedTerms: string[];
  }

  const GROUP_LABELS: Record<ItemType, string> = {
    chapter: "Chapters",
    lore: "Lore",
    character: "Characters",
  };

  let open = $state(false);
  let query = $state("");
  let searching = $state(false);
  let searched = $state(false);
  let items = $state.raw<PaletteItem[]>([]);
  let selectedIndex = $state(0);
  let inputEl = $state<HTMLInputElement>();
  let viewer = $state<{ type: ItemType; id: number; matchedTerms: string[] } | null>(null);

  // When opened from inside a book's planner, results scope to that book's
  // project by default; the chip (or Tab) widens to everywhere
  let scope = $state<{ projectId: number; label: string } | null>(null);
  let scopeEnabled = $state(true);

  // Non-reactive plumbing
  let books: Map<number, Book> | null = null;
  const projectTitles = new SvelteMap<number, string>();
  let debounceTimer: ReturnType<typeof setTimeout> | null = null;
  let searchSeq = 0; // discards stale responses arriving out of order

  export function openPalette() {
    open = true;
    query = "";
    items = [];
    selectedIndex = 0;
    searched = false;
    viewer = null;
    scope = null;
    scopeEnabled = true;
    void resolveScope();
    tick().then(() => inputEl?.focus());
  }

  async function resolveScope() {
    const match = /^#\/?book\/(\d+)/.exec(location.hash);
    if (!match) return;
    const bookId = Number(match[1]);
    await ensureBooks();
    const book = books?.get(bookId);
    if (!book) return;

    let label = projectTitles.get(book.project_id);
    if (label === undefined) {
      try {
        const project = await getProject(book.project_id);
        label = project.title;
        projectTitles.set(book.project_id, label);
      } catch {
        label = "This project";
      }
    }
    scope = { projectId: book.project_id, label };
    // The user may have typed before the scope resolved
    if (query.trim().length >= 2) void runSearch();
  }

  function toggleScope() {
    scopeEnabled = !scopeEnabled;
    inputEl?.focus();
    if (query.trim().length >= 2) void runSearch();
  }

  function closePalette() {
    if (debounceTimer) clearTimeout(debounceTimer);
    searchSeq++;
    searching = false;
    viewer = null;
    open = false;
  }

  async function ensureBooks() {
    if (books) return;
    try {
      const allBooks = await getBooks();
      books = new Map(allBooks.map((b) => [b.id, b]));
    } catch {
      books = new Map();
    }
  }

  function escapeHtml(s: string): string {
    return s
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // FTS snippets mark matched terms with [[ ]]; semantic-only hits fall back
  // to a plain content preview
  function snippetToHtml(snippet?: string, preview?: string): string {
    if (snippet) {
      return escapeHtml(snippet).replaceAll("[[", "<mark>").replaceAll("]]", "</mark>");
    }
    if (preview) return escapeHtml(preview.slice(0, 220));
    return "";
  }

  function extractMatchedTerms(snippet?: string): string[] {
    if (!snippet) return [];
    const terms = new SvelteSet<string>();
    for (const match of snippet.matchAll(/\[\[(.+?)\]\]/g)) {
      const term = match[1]?.trim();
      if (term) terms.add(term.toLowerCase());
    }
    return [...terms];
  }

  function onQueryInput() {
    if (debounceTimer) clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => void runSearch(), 250);
  }

  async function runSearch() {
    const q = query.trim();
    if (q.length < 2) {
      items = [];
      searched = false;
      return;
    }

    const seq = ++searchSeq;
    searching = true;
    try {
      await ensureBooks();
      const projectId = scopeEnabled && scope ? scope.projectId : undefined;
      const [chapters, lore, characters] = await Promise.all([
        hybridSearchChapters(q, 6, projectId),
        hybridSearchLore(q, 6, projectId),
        hybridSearchCharacters(q, 6, projectId),
      ]);
      if (seq !== searchSeq) return;

      const next: PaletteItem[] = [];
      for (const c of chapters) {
        next.push({
          type: "chapter",
          id: c.chapter_id,
          label: c.title ?? `Chapter ${c.chapter_id}`,
          sub: (c.book_id !== undefined && books?.get(c.book_id)?.title) || "",
          snippetHtml: snippetToHtml(c.snippet, c.content_preview),
          matchedTerms: extractMatchedTerms(c.snippet),
        });
      }
      for (const l of lore) {
        next.push({
          type: "lore",
          id: l.document_id,
          label: l.title ?? `Document ${l.document_id}`,
          sub: "",
          snippetHtml: snippetToHtml(l.snippet, l.content_preview),
          matchedTerms: extractMatchedTerms(l.snippet),
        });
      }
      for (const ch of characters) {
        next.push({
          type: "character",
          id: ch.character_id,
          label: ch.name ?? `Character ${ch.character_id}`,
          sub: ch.aliases ?? "",
          snippetHtml: snippetToHtml(ch.snippet, ch.description_preview),
          matchedTerms: extractMatchedTerms(ch.snippet),
        });
      }
      items = next;
      selectedIndex = 0;
      searched = true;
    } catch (error) {
      console.error("Search failed:", error);
      if (seq === searchSeq) {
        items = [];
        searched = true;
      }
    } finally {
      if (seq === searchSeq) searching = false;
    }
  }

  function moveSelection(delta: number) {
    if (items.length === 0) return;
    selectedIndex = (selectedIndex + delta + items.length) % items.length;
    tick().then(() => {
      document
        .getElementById(`palette-item-${selectedIndex}`)
        ?.scrollIntoView({ block: "nearest" });
    });
  }

  function openItem(item: PaletteItem | undefined) {
    if (!item) return;
    viewer = { type: item.type, id: item.id, matchedTerms: item.matchedTerms };
  }

  function onInputKeydown(e: KeyboardEvent) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      moveSelection(1);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      moveSelection(-1);
    } else if (e.key === "Enter") {
      e.preventDefault();
      openItem(items[selectedIndex]);
    } else if (e.key === "Tab" && scope) {
      e.preventDefault();
      toggleScope();
    }
  }

  function onWindowKeydown(e: KeyboardEvent) {
    if (e.key === "k" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      if (open) closePalette();
      else openPalette();
      return;
    }
    // The viewer modal handles its own Escape (closing back to the results)
    if (e.key === "Escape" && open && !viewer) {
      closePalette();
    }
  }

  // Wire up the static navbar search button (same pattern as the
  // theme-selector container in index.html)
  $effect(() => {
    const btn = document.getElementById("global-search-btn");
    if (!btn) return;
    const onClick = () => openPalette();
    btn.addEventListener("click", onClick);
    return () => btn.removeEventListener("click", onClick);
  });
</script>

<svelte:window onkeydown={onWindowKeydown} />

{#if open}
  <dialog class="modal modal-open" aria-label="Search">
    <div
      class="modal-box p-0 flex flex-col w-full max-w-2xl max-h-[70vh] mt-[-10vh] overflow-hidden"
    >
      <!-- Search input -->
      <div class="flex items-center gap-3 px-4 py-3 border-b border-base-300">
        <svg
          class="w-5 h-5 shrink-0 text-base-content/50"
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
          bind:this={inputEl}
          bind:value={query}
          oninput={onQueryInput}
          onkeydown={onInputKeydown}
          type="text"
          class="grow bg-transparent outline-hidden text-base"
          placeholder="Search chapters, lore, and characters…"
        />
        {#if searching}
          <BookLoader size={20} />
        {/if}
        {#if scope}
          <button
            class={[
              "badge badge-sm gap-1 shrink-0 cursor-pointer",
              scopeEnabled ? "badge-primary" : "badge-ghost",
            ]}
            onclick={toggleScope}
            title={scopeEnabled
              ? "Searching this project — click to search everywhere"
              : "Searching everywhere — click to search this project"}
          >
            {scopeEnabled ? scope.label : "Everywhere"}
          </button>
        {/if}
        <kbd class="kbd kbd-sm hidden sm:inline-flex">Esc</kbd>
      </div>

      <!-- Results -->
      <div class="flex-1 overflow-y-auto">
        {#if items.length > 0}
          <ul class="py-1">
            {#each items as item, i (item.type + ":" + item.id)}
              {#if i === 0 || items[i - 1]?.type !== item.type}
                <li
                  class="px-4 pt-3 pb-1 text-xs font-semibold uppercase tracking-wide text-base-content/50"
                >
                  {GROUP_LABELS[item.type]}
                </li>
              {/if}
              <li>
                <button
                  id="palette-item-{i}"
                  class={[
                    "w-full text-left px-4 py-2 flex flex-col gap-0.5",
                    {
                      "bg-primary/10": i === selectedIndex,
                      "hover:bg-base-200": i !== selectedIndex,
                    },
                  ]}
                  onclick={() => openItem(item)}
                  onmouseenter={() => (selectedIndex = i)}
                >
                  <span class="flex items-baseline gap-2 min-w-0">
                    <span class="font-medium truncate">{item.label}</span>
                    {#if item.sub}
                      <span class="text-xs text-base-content/50 truncate shrink-0 max-w-[40%]">
                        {item.sub}
                      </span>
                    {/if}
                  </span>
                  {#if item.snippetHtml}
                    <!-- eslint-disable-next-line svelte/no-at-html-tags -- built from escaped text; only <mark> tags injected -->
                    <span class="text-xs text-base-content/60 line-clamp-2 search-snippet">
                      {@html item.snippetHtml}
                    </span>
                  {/if}
                </button>
              </li>
            {/each}
          </ul>
        {:else if searching}
          <div class="px-4 py-8 text-center text-sm text-base-content/50">Searching…</div>
        {:else if searched}
          <div class="px-4 py-8 text-center text-sm text-base-content/50">
            No results for "{query.trim()}"
          </div>
        {:else}
          <div class="px-4 py-8 text-center text-sm text-base-content/50">
            Type at least two characters to search {scope && scopeEnabled
              ? scope.label
              : "everything"} — exact words and related ideas.
          </div>
        {/if}
      </div>

      <!-- Footer hints -->
      <div
        class="px-4 py-2 border-t border-base-300 flex items-center gap-4 text-xs text-base-content/50"
      >
        <span><kbd class="kbd kbd-xs">↑</kbd> <kbd class="kbd kbd-xs">↓</kbd> navigate</span>
        <span><kbd class="kbd kbd-xs">↵</kbd> open</span>
        {#if scope}
          <span><kbd class="kbd kbd-xs">Tab</kbd> scope</span>
        {/if}
        <span class="ml-auto hidden sm:inline">
          <kbd class="kbd kbd-xs">Ctrl</kbd>+<kbd class="kbd kbd-xs">K</kbd> toggle
        </span>
      </div>
    </div>

    <form method="dialog" class="modal-backdrop">
      <button onclick={closePalette} aria-label="Close search">close</button>
    </form>
  </dialog>
{/if}

{#if viewer}
  <ContentModal
    mode="read"
    contentType={viewer.type}
    itemId={viewer.id}
    highlightQuery={query.trim()}
    highlightTerms={viewer.matchedTerms}
    onClose={() => (viewer = null)}
  />
{/if}

<style>
  .search-snippet :global(mark) {
    background: color-mix(in oklch, var(--color-warning) 35%, transparent);
    color: inherit;
    border-radius: 2px;
    padding: 0 1px;
  }
</style>
