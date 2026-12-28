<script lang="ts">
  import { SvelteMap } from "svelte/reactivity";
  import { showNotification } from "../../js/utils/notifications.ts";
  import type {
    ChapterSummary,
    Act,
    ParsedChapterFile,
    ContentSearchMatch,
    CharacterWithRole,
  } from "../../types";
  import ChapterCard from "../ChapterCard.svelte";
  import ActHeader from "../ActHeader.svelte";
  import BookLoader from "../BookLoader.svelte";

  const {
    filteredChapters,
    chaptersByAct,
    chapterCharacters,
    searchTerm,
    contentSearchMode = false,
    contentSearchResults = [],
    isContentSearching = false,
    isImporting = false,
    onCreateAct,
    onCreateChapter,
    onClearFilter,
    onUpdateSearchTerm,
    onReadChapter,
    onEditChapter,
    onFindCharacters,
    onViewHistory,
    onDeleteChapter,
    onMoveChapterUp,
    onMoveChapterDown,
    onRemoveCharacterFromChapter,
    onUpdateAct,
    onDeleteAct,
    onImportChapters,
    onToggleContentSearch,
  }: {
    filteredChapters: ChapterSummary[];
    chaptersByAct: Record<number, { act: Act; actNumber: number; chapters: ChapterSummary[] }>;
    chapterCharacters: Map<number, CharacterWithRole[]>;
    searchTerm: string;
    contentSearchMode?: boolean;
    contentSearchResults?: ContentSearchMatch[];
    isContentSearching?: boolean;
    isImporting?: boolean;
    onCreateAct: () => void;
    onCreateChapter: () => void;
    onClearFilter: () => void;
    onUpdateSearchTerm: (data: { value: string }) => void;
    onReadChapter: (data: { chapterId: number; highlightQuery?: string }) => void;
    onEditChapter: (data: { chapterId: number }) => void;
    onFindCharacters: (data: { chapterId: number }) => void;
    onViewHistory: (data: { chapterId: number }) => void;
    onDeleteChapter: (data: { chapterId: number }) => void;
    onMoveChapterUp: (data: { chapterId: number }) => void;
    onMoveChapterDown: (data: { chapterId: number }) => void;
    onRemoveCharacterFromChapter: (data: { chapterId: number; characterId: number }) => void;
    onUpdateAct: (data: { actId: number; updates: Record<string, unknown> }) => void;
    onDeleteAct: (data: { actId: number }) => void;
    onImportChapters: (data: { files: ParsedChapterFile[] }) => void;
    onToggleContentSearch: () => void;
  } = $props();

  let isDragOver = $state(false);

  const ALLOWED_EXTENSIONS = /\.(md|markdown|txt)$/i;

  function handleSearchInput(e: Event) {
    const target = e.target as HTMLInputElement;
    onUpdateSearchTerm({ value: target.value });
  }

  function isValidFile(file: File): boolean {
    // Check extension
    if (!ALLOWED_EXTENSIONS.test(file.name)) return false;
    // Check MIME type (allow text/* or empty for .md files)
    if (file.type && !file.type.startsWith("text/")) return false;
    return true;
  }

  function parseFilename(filename: string): { sequence: number | null; title: string } {
    // Try: "01 - Chapter Title.md", "01_Chapter_Title.md", "01. Title.md"
    const match = filename.match(/^(\d+)\s*[-_.\s]\s*(.+)\.(md|markdown|txt)$/i);
    if (match) {
      return { sequence: parseInt(match[1]!, 10), title: match[2]!.trim() };
    }
    // Fallback: strip extension, use as title
    const name = filename.replace(/\.(md|markdown|txt)$/i, "");
    return { sequence: null, title: name };
  }

  function extractTitleFromContent(content: string): string | null {
    const match = content.match(/^#\s+(.+)$/m);
    return match ? match[1]!.trim() : null;
  }

  function countWords(text: string): number {
    const stripped = text.replace(/^#+\s+.*$/gm, "").replace(/[#*_`~[\]()>|-]/g, " ");
    const words = stripped
      .trim()
      .split(/\s+/)
      .filter((w) => w.length > 0);
    return words.length;
  }

  async function computeHash(content: string): Promise<string> {
    if (crypto.subtle) {
      const encoder = new TextEncoder();
      const data = encoder.encode(content);
      const hashBuffer = await crypto.subtle.digest("SHA-256", data);
      const hashArray = Array.from(new Uint8Array(hashBuffer));
      return hashArray.map((b) => b.toString(16).padStart(2, "0")).join("");
    }
    // Fallback for non-secure contexts (HTTP on non-localhost)
    let hash = 5381;
    for (let i = 0; i < content.length; i++) {
      hash = ((hash << 5) + hash) ^ content.charCodeAt(i);
      hash |= 0;
    }
    return (hash >>> 0).toString(16).padStart(8, "0");
  }

  function handleDragOver(e: DragEvent) {
    e.preventDefault();
    if (!isImporting && e.dataTransfer?.types.includes("Files")) {
      isDragOver = true;
    }
  }

  function handleDragLeave(e: DragEvent) {
    // Only deactivate if leaving the main container (not entering a child)
    const relatedTarget = e.relatedTarget as Node | null;
    const currentTarget = e.currentTarget as HTMLElement;
    if (!relatedTarget || !currentTarget.contains(relatedTarget)) {
      isDragOver = false;
    }
  }

  async function handleDrop(e: DragEvent) {
    e.preventDefault();
    isDragOver = false;

    if (isImporting) return;

    const files = e.dataTransfer?.files;
    if (!files || files.length === 0) return;

    const validFiles: File[] = [];
    const rejectedFiles: string[] = [];

    for (const file of Array.from(files)) {
      if (isValidFile(file)) {
        validFiles.push(file);
      } else {
        rejectedFiles.push(file.name);
      }
    }

    if (rejectedFiles.length > 0) {
      showNotification(
        `Rejected ${rejectedFiles.length} file${rejectedFiles.length !== 1 ? "s" : ""} (only .md, .markdown, .txt accepted): ${rejectedFiles.join(", ")}`,
        "warning"
      );
    }

    if (validFiles.length === 0) return;

    // Parse all valid files
    const parsedFiles: ParsedChapterFile[] = [];
    for (const file of validFiles) {
      const content = await readFileAsText(file);
      const { sequence, title: filenameTitle } = parseFilename(file.name);
      const contentTitle = extractTitleFromContent(content);
      const title = contentTitle || filenameTitle;
      const contentHash = await computeHash(content);
      const wordCount = countWords(content);

      parsedFiles.push({
        filename: file.name,
        title,
        sequence,
        content,
        contentHash,
        wordCount,
      });
    }

    onImportChapters({ files: parsedFiles });
  }

  function readFileAsText(file: File): Promise<string> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result as string);
      reader.onerror = () => reject(reader.error);
      reader.readAsText(file);
    });
  }

  const groupedContentResults = $derived(
    (() => {
      const groups = new SvelteMap<
        number,
        {
          chapter_id: number;
          chapter_title: string;
          chapter_sequence: number;
          matches: ContentSearchMatch[];
        }
      >();
      for (const match of contentSearchResults) {
        if (!groups.has(match.chapter_id)) {
          groups.set(match.chapter_id, {
            chapter_id: match.chapter_id,
            chapter_title: match.chapter_title,
            chapter_sequence: match.chapter_sequence,
            matches: [],
          });
        }
        groups.get(match.chapter_id)!.matches.push(match);
      }
      return Array.from(groups.values()).sort((a, b) => a.chapter_sequence - b.chapter_sequence);
    })()
  );

  /**
   * Build HTML with the match_text portion wrapped in a <mark> tag.
   * Uses a simple indexOf approach (case-insensitive) to find the first
   * occurrence of match_text within snippet and highlight it.
   */
  function buildSnippetHtml(
    snippet: string,
    matchText: string,
    isTruncatedStart: boolean,
    isTruncatedEnd: boolean
  ): string {
    const prefix = isTruncatedStart ? "…" : "";
    const suffix = isTruncatedEnd ? "…" : "";
    const idx = snippet.toLowerCase().indexOf(matchText.toLowerCase());
    if (idx === -1) {
      return prefix + escapeHtml(snippet) + suffix;
    }
    const before = escapeHtml(snippet.slice(0, idx));
    const highlighted = escapeHtml(snippet.slice(idx, idx + matchText.length));
    const after = escapeHtml(snippet.slice(idx + matchText.length));
    return `${prefix}${before}<mark class="bg-warning/40 text-inherit rounded-xs px-0.5">${highlighted}</mark>${after}${suffix}`;
  }

  function escapeHtml(str: string): string {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
</script>

<main
  class="flex-1 flex flex-col overflow-hidden relative"
  ondragover={handleDragOver}
  ondragleave={handleDragLeave}
  ondrop={handleDrop}
>
  <!-- Importing overlay — blocks further drops while import is in progress -->
  {#if isImporting}
    <div
      class="absolute inset-0 z-50 flex items-center justify-center bg-base-100/70 pointer-events-auto"
    >
      <div class="text-center">
        <BookLoader size={64} class="mb-4 mx-auto block" />
        <p class="text-lg font-semibold text-base-content">Importing chapters…</p>
        <p class="text-sm text-base-content/60">Please wait before dropping more files</p>
      </div>
    </div>
  {/if}

  <!-- Drop zone overlay -->
  {#if isDragOver && !isImporting}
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
            d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"
          />
        </svg>
        <p class="text-lg font-semibold text-primary">Drop files to import chapters</p>
        <p class="text-sm text-base-content/60 text-center max-w-xs">
          Accepts <code>.md</code> and <code>.txt</code> files.<br />
          Use <code>01 - Chapter Title.md</code> for sequence order.
        </p>
      </div>
    </div>
  {/if}

  <!-- Chapter View Controls -->
  <div class="bg-base-200 border-b border-base-300 px-4 py-2">
    <div class="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
      <!-- Create buttons -->
      <div class="flex items-center gap-2 shrink-0">
        <button class="btn btn-sm btn-primary gap-2" onclick={onCreateChapter}>
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M12 4v16m8-8H4"
            />
          </svg>
          <span class="hidden sm:inline">New Chapter</span>
        </button>
        <button class="btn btn-sm btn-ghost gap-2" onclick={onCreateAct}>
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M12 4v16m8-8H4"
            />
          </svg>
          <span class="hidden sm:inline">New Act</span>
        </button>
      </div>

      <!-- Search row -->
      <div class="flex items-center gap-2">
        <div class="relative flex-1 sm:flex-none">
          {#if isContentSearching}
            <BookLoader size={20} class="absolute left-3 top-1/2 -translate-y-1/2 z-10" />
          {:else}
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
          {/if}
          <input
            type="text"
            placeholder={contentSearchMode ? "Search chapter content..." : "Filter chapters..."}
            class="input input-sm input-bordered pl-10 pr-8 w-full sm:w-64"
            value={searchTerm}
            oninput={handleSearchInput}
          />
          {#if searchTerm}
            <button
              class="btn btn-xs btn-ghost btn-circle absolute right-1 top-1/2 -translate-y-1/2"
              onclick={onClearFilter}
              title="Clear filter"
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

        <!-- Search mode toggle -->
        <div class="btn-group shrink-0">
          <button
            class={["btn btn-xs", { "btn-active": !contentSearchMode }]}
            onclick={() => {
              if (contentSearchMode) onToggleContentSearch();
            }}
            title="Filter by chapter title"
          >
            Title
          </button>
          <button
            class={["btn btn-xs", { "btn-active": contentSearchMode }]}
            onclick={() => {
              if (!contentSearchMode) onToggleContentSearch();
            }}
            title="Search within chapter content"
          >
            Content
          </button>
        </div>
      </div>
    </div>
  </div>

  <!-- Acts and Chapters / Content Search Results -->
  <div class="flex-1 overflow-y-auto p-2 bg-base-200">
    {#if contentSearchMode}
      <!-- Content search mode -->
      {#if !searchTerm}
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
              d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"
            />
          </svg>
          <h3 class="text-lg font-semibold mb-2">Search within chapter content</h3>
          <p class="text-base-content/70">
            Type a word or phrase above to search across all chapter text
          </p>
        </div>
      {:else if isContentSearching}
        <div class="flex items-center justify-center py-12">
          <BookLoader size={40} />
        </div>
      {:else if groupedContentResults.length === 0}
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
              d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
            />
          </svg>
          <h3 class="text-lg font-semibold mb-2">No matches found</h3>
          <p class="text-base-content/70">Try a different search term</p>
        </div>
      {:else}
        <div class="space-y-4 max-w-4xl mx-auto">
          {#each groupedContentResults as group (group.chapter_id)}
            <div class="card bg-base-100 shadow-xs">
              <div class="card-body p-4">
                <!-- Chapter header -->
                <button
                  class="flex items-center gap-2 text-left hover:text-primary transition-colors w-full"
                  onclick={() =>
                    onReadChapter({ chapterId: group.chapter_id, highlightQuery: searchTerm })}
                >
                  <span class="badge badge-outline badge-sm shrink-0"
                    >Ch. {group.chapter_sequence}</span
                  >
                  <span class="font-semibold">{group.chapter_title}</span>
                  <svg
                    class="w-4 h-4 ml-auto shrink-0 opacity-50"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M9 5l7 7-7 7"
                    />
                  </svg>
                </button>

                <!-- Match snippets -->
                <div class="space-y-2 mt-2">
                  {#each group.matches as match (match)}
                    <button
                      class="w-full text-left text-sm text-base-content/80 bg-base-200 hover:bg-base-300 rounded-lg px-3 py-2 transition-colors leading-relaxed"
                      onclick={() =>
                        onReadChapter({ chapterId: group.chapter_id, highlightQuery: searchTerm })}
                    >
                      <!-- XSS-safe: buildSnippetHtml escapes all user text; only the <mark> wrapper is raw HTML -->
                      {@html buildSnippetHtml(
                        match.snippet,
                        match.match_text,
                        match.is_truncated_start,
                        match.is_truncated_end
                      )}
                    </button>
                  {/each}
                </div>
              </div>
            </div>
          {/each}
        </div>
      {/if}
    {:else}
      <!-- Title filter mode (default) -->
      {#if filteredChapters.length === 0}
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
              d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
            />
          </svg>
          <h3 class="text-lg font-semibold mb-2">
            {searchTerm ? "No matching chapters" : "No chapters yet"}
          </h3>
          <p class="text-base-content/70">
            {searchTerm
              ? "Try adjusting your search"
              : "Start writing your story by adding the first chapter, or drag & drop .md/.txt files here to import"}
          </p>
        </div>
      {:else}
        {#each Object.entries(chaptersByAct).sort((a, b) => Number(a[0]) - Number(b[0])) as [_actNumber, group] (_actNumber)}
          <div class="mb-8">
            <!-- Act Header -->
            <ActHeader
              act={group.act}
              actNumber={group.actNumber}
              onUpdate={async (actId, updates) => {
                onUpdateAct({ actId, updates });
              }}
              onDelete={async (actId) => {
                onDeleteAct({ actId });
              }}
              onCreate={group.act.id === 0
                ? async () => {
                    onCreateAct();
                  }
                : undefined}
            />

            <!-- Chapters Grid -->
            <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
              {#each group.chapters as chapter, idx (chapter.id)}
                {@const chapterChars = chapterCharacters.get(chapter.id) || []}
                <ChapterCard
                  {chapter}
                  characters={chapterChars}
                  historyCount={chapter.history_count}
                  isFirst={idx === 0}
                  isLast={idx === group.chapters.length - 1}
                  onRead={(id) => onReadChapter({ chapterId: id })}
                  onEdit={(id) => onEditChapter({ chapterId: id })}
                  onFindCharacters={(id) => onFindCharacters({ chapterId: id })}
                  onViewHistory={(id) => onViewHistory({ chapterId: id })}
                  onDelete={(id) => onDeleteChapter({ chapterId: id })}
                  onMoveUp={(id) => onMoveChapterUp({ chapterId: id })}
                  onMoveDown={(id) => onMoveChapterDown({ chapterId: id })}
                  onPreviewClick={(id) => onReadChapter({ chapterId: id })}
                  onRemoveCharacter={(chapterId, characterId) =>
                    onRemoveCharacterFromChapter({ chapterId, characterId })}
                />
              {/each}
            </div>
          </div>
        {/each}
      {/if}
    {/if}
  </div>
</main>
