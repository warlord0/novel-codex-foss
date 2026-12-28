<script lang="ts">
  import type { LoreFolder } from "../types";
  import LoreEditor from "./ContentModal/LoreEditor.svelte";
  import CharacterEditor from "./ContentModal/CharacterEditor.svelte";
  import ChapterEditor from "./ContentModal/ChapterEditor.svelte";

  const {
    mode,
    contentType,
    itemId = null,
    bookId = undefined,
    projectId = undefined,
    folderId = null,
    loreFolders = [],
    nextChapterNumber = 1,
    onClose,
    onSave = undefined,
    onEdit = undefined,
    highlightQuery = "",
    highlightTerms = [],
  }: {
    mode: "read" | "edit";
    contentType: "chapter" | "character" | "lore";
    itemId?: number | null;
    bookId?: number;
    projectId?: number;
    folderId?: number | null;
    loreFolders?: LoreFolder[];
    nextChapterNumber?: number;
    onClose: () => void;
    onSave?: () => Promise<void>;
    onEdit?: (id: number) => void;
    highlightQuery?: string;
    /** Document-side words the search actually matched (e.g. FTS stemmed
     *  variants) — preferred over splitting highlightQuery when present */
    highlightTerms?: string[];
  } = $props();
</script>

{#if contentType === "lore"}
  <LoreEditor
    {mode}
    {itemId}
    {projectId}
    {folderId}
    {loreFolders}
    {onClose}
    {onSave}
    {onEdit}
    {highlightQuery}
    {highlightTerms}
  />
{:else if contentType === "character"}
  <CharacterEditor
    {mode}
    {itemId}
    {projectId}
    {bookId}
    {onClose}
    {onSave}
    {onEdit}
    {highlightQuery}
    {highlightTerms}
  />
{:else}
  <ChapterEditor
    {mode}
    {itemId}
    {bookId}
    {nextChapterNumber}
    {onClose}
    {onSave}
    {onEdit}
    {highlightQuery}
    {highlightTerms}
  />
{/if}
