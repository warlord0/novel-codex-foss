<script lang="ts">
  import { onMount } from "svelte";
  import { SvelteMap, SvelteSet } from "svelte/reactivity";
  import { getBook, exportBookAsEpub, exportBookAsMarkdown } from "../../js/api/books.ts";
  import {
    getChapter,
    getChaptersByBook,
    createChapter,
    updateChapter,
    deleteChapter,
    renumberChapters,
    searchChapterContent,
  } from "../../js/api/chapters.ts";
  import { getActsByBook, createAct, updateAct, deleteAct } from "../../js/api/acts.ts";
  import { getCharacters, createCharacter, updateCharacter } from "../../js/api/characters.ts";
  import { chapterCharactersAPI } from "../../js/api/chapter-characters.ts";
  import { booksAPI, APIError } from "../../js/api/index.ts";
  import { showNotification } from "../../js/utils/notifications.ts";
  import type {
    Book,
    ChapterSummary,
    Act,
    Character,
    CharacterWithRole,
    ChapterCharacter,
    BookCharacterRelationship,
    LoreFolder,
    LoreDocumentSummary,
    ContentSearchMatch,
    CharacterImportDecision,
  } from "../../types";
  import { parseDroppedFiles } from "../../utils/characterImport.ts";
  import { getLoreFoldersByProject } from "../../js/api/lore-folders.ts";
  import { getLoreDocumentsByProject, createLoreDocument } from "../../js/api/lore-documents.ts";
  import ContentModal from "../ContentModal.svelte";
  import CharacterFinderModal from "../CharacterFinderModal.svelte";
  import AddCharacterToBookModal from "../AddCharacterToBookModal.svelte";
  import ConfirmModal from "../ConfirmModal.svelte";
  import ChapterHistoryModal from "../ChapterHistoryModal.svelte";
  import EditionsPanel from "../EditionsPanel.svelte";
  import ChaptersTab from "../PlannerPage/ChaptersTab.svelte";
  import CharactersTab from "../PlannerPage/CharactersTab.svelte";
  import LoreTab from "../PlannerPage/LoreTab.svelte";
  import ChapterImportConflictModal from "../ChapterImportConflictModal.svelte";
  import CharacterImportReviewModal from "../CharacterImportReviewModal.svelte";
  import type {
    ParsedChapterFile,
    ImportConflict,
    ResolvedConflict,
    ParsedCharacterEntry,
  } from "../../types";
  import {
    createLoreFolder,
    updateLoreFolder,
    deleteLoreFolder,
  } from "../../js/api/lore-folders.ts";
  import CONFIG from "../../js/config.ts";
  import BookLoader from "../BookLoader.svelte";

  import { appState } from "../../js/state/app-state.svelte.ts";

  const { bookId, initialTab = "plan" }: { bookId: number; initialTab?: string } = $props();

  // Local state
  let book = $state<Book | null>(null);
  let acts = $state<Act[]>([]);
  // Intentional initial-value capture: the router remounts PlannerPage on every
  // navigation, and after mount the tab is owned by switchTab(), not the prop
  // svelte-ignore state_referenced_locally
  let activeTab = $state(initialTab);
  let chapterCharacters = $state(new Map<number, CharacterWithRole[]>());
  let characterRoles = $state(new Map<number, string>());

  // Export state
  let isExporting = $state(false);

  // Content search state
  let contentSearchMode = $state(false);
  let contentSearchResults = $state.raw<ContentSearchMatch[]>([]);
  let isContentSearching = $state(false);

  // Character tab state
  let characterSearchQuery = $state("");
  let characterRoleFilter = $state("all");
  let characterViewMode = $state<"grid" | "list">("grid");
  // Unlike characterViewMode above, this one is deliberately persisted --
  // it's a display preference the user asked to remember across sessions.
  let showCharacterPortraits = $state(true);
  // Not persisted -- resets to "this book only" per session, same as
  // characterViewMode above.
  let showAllCharacters = $state(false);

  // Lore tab state
  let loreFolders = $state.raw<LoreFolder[]>([]);
  let loreDocuments = $state.raw<LoreDocumentSummary[]>([]);
  let loreSearchQuery = $state("");
  let showArchivedLore = $state(false);
  let selectedFolderId = $state<number | null>(null);
  let showLoreSidebar = $state(false);
  const expandedFolders = new SvelteSet<number>();

  // Inline folder editing state
  let creatingFolderUnder = $state<number | null | "none">("none");
  let newFolderName = $state("");
  let editingFolderId = $state<number | null>(null);
  let editingFolderName = $state("");

  // Unified modal state
  let contentModal = $state<{
    isOpen: boolean;
    mode: "read" | "edit";
    contentType: "chapter" | "character" | "lore";
    itemId: number | null;
    folderId?: number | null;
    highlightQuery?: string;
  }>({
    isOpen: false,
    mode: "read",
    contentType: "chapter",
    itemId: null,
    folderId: null,
    highlightQuery: "",
  });

  // Other modals
  let finderChapterId = $state<number | null>(null);
  let showAddCharacterModal = $state(false);
  let historyChapterId = $state<number | null>(null);
  let editionsPanelOpen = $state(false);

  // Confirm modal state
  let confirmModalOpen = $state(false);
  let confirmModalConfig = $state({
    title: "Confirm",
    message: "Are you sure?",
    confirmText: "Confirm",
    cancelText: "Cancel",
    confirmClass: "btn-error",
  });
  let confirmModalCallback: (() => Promise<void>) | null = null;

  // Chapter import state
  let importConflictModalOpen = $state(false);
  let importConflicts = $state<ImportConflict[]>([]);
  let isImporting = $state(false);

  // Character import state
  let characterImportModalOpen = $state(false);
  let characterImportEntries = $state<ParsedCharacterEntry[]>([]);
  /** All characters in the project — kept separate from the book-filtered store for matching. */
  let allProjectCharacters = $state<Character[]>([]);

  // Event handler for character finder from vanilla JS

  // Filtered chapters based on search
  const filteredChapters = $derived(
    appState.chapters.filter((chapter) => {
      if (!appState.filters.searchTerm) return true;
      const query = appState.filters.searchTerm.toLowerCase();
      return (
        chapter.title.toLowerCase().includes(query) ||
        chapter.content_preview?.toLowerCase().includes(query)
      );
    })
  );

  // Grouped chapters by act
  const chaptersByAct = $derived(groupChaptersByAct(filteredChapters, acts));

  // Reactive content search (intentional effect: debounced async API call).
  // The teardown clears the pending timer whenever the query changes or the
  // effect re-runs, so only the latest query fires.
  $effect(() => {
    if (contentSearchMode && appState.filters.searchTerm && book) {
      const query = appState.filters.searchTerm;
      const timer = setTimeout(() => triggerContentSearch(query), 300);
      return () => clearTimeout(timer);
    } else {
      contentSearchResults = [];
    }
  });

  async function triggerContentSearch(query: string) {
    if (!book) return;
    isContentSearching = true;
    try {
      const result = await searchChapterContent(book.id, query);
      contentSearchResults = result.matches;
    } catch {
      showNotification("Content search failed", "error");
      contentSearchResults = [];
    } finally {
      isContentSearching = false;
    }
  }

  function handleToggleContentSearch() {
    contentSearchMode = !contentSearchMode;
    contentSearchResults = [];
    if (contentSearchMode && appState.filters.searchTerm && book) {
      triggerContentSearch(appState.filters.searchTerm);
    }
  }

  // Characters actually relevant to this book (book relationship or chapter
  // association) -- independent of which list is currently displayed, so it
  // can badge out-of-book characters even while showAllCharacters is on.
  const inBookCharacterIds = $derived(new Set(appState.characters.map((c) => c.id)));

  // Filtered characters based on search and role filter
  const filteredCharacters = $derived(
    (showAllCharacters ? allProjectCharacters : appState.characters).filter((character) => {
      if (characterSearchQuery) {
        const query = characterSearchQuery.toLowerCase();
        const matchesSearch =
          character.name.toLowerCase().includes(query) ||
          character.description?.toLowerCase().includes(query);
        if (!matchesSearch) return false;
      }
      if (characterRoleFilter !== "all") {
        const role = characterRoles.get(character.id) || "character";
        if (role.toLowerCase() !== characterRoleFilter) return false;
      }
      return true;
    })
  );

  // Characters with roles for display
  const charactersWithRoles = $derived(
    filteredCharacters.map(
      (char) =>
        ({
          ...char,
          role: characterRoles.get(char.id) || "character",
        }) as CharacterWithRole
    )
  );

  // Filtered lore documents based on search and selected folder
  const filteredLoreDocuments = $derived(
    loreDocuments
      .filter((doc) => {
        if (!showArchivedLore && doc.is_archived) return false;
        if (selectedFolderId !== null) {
          if (doc.folder_id !== selectedFolderId) return false;
        }
        if (loreSearchQuery) {
          const query = loreSearchQuery.toLowerCase();
          return (
            doc.title.toLowerCase().includes(query) ||
            (doc.content_preview && doc.content_preview.toLowerCase().includes(query))
          );
        }
        return true;
      })
      .sort((a, b) => (a.position || 0) - (b.position || 0))
  );

  // Get folder name by ID
  function getFolderName(folderId: number | null): string | null {
    if (folderId === null) return null;
    const folder = loreFolders.find((f) => f.id === folderId);
    return folder ? folder.name : null;
  }

  // Toggle folder expansion
  function toggleFolderExpansion(folderId: number) {
    if (expandedFolders.has(folderId)) {
      expandedFolders.delete(folderId);
    } else {
      expandedFolders.add(folderId);
    }
  }

  // Handle folder click - select AND toggle expansion if has children
  function handleFolderClick(folderId: number) {
    console.log("Folder clicked:", folderId, "Has children:", hasChildren(folderId));
    handleSelectFolder(folderId);
    if (hasChildren(folderId)) {
      toggleFolderExpansion(folderId);
    }
    console.log("Selected folder:", selectedFolderId, "Expanded folders:", expandedFolders);
  }

  // Check if folder has children
  function hasChildren(folderId: number): boolean {
    const children = loreFolders.filter((f) => f.parent_folder_id === folderId);
    console.log(`Checking children for folder ${folderId}:`, children, "All folders:", loreFolders);
    return children.length > 0;
  }

  function groupChaptersByAct(chaps: ChapterSummary[], actsList: Act[]) {
    const grouped: Record<number, { act: Act; actNumber: number; chapters: ChapterSummary[] }> = {};

    // If no chapters, return empty groups
    if (!chaps || chaps.length === 0) {
      return grouped;
    }

    // If there are no acts, create a default "Act 1" for all chapters
    if (!actsList || actsList.length === 0) {
      const defaultAct: Act = {
        id: 0,
        book_id: bookId,
        title: "Act 1",
        sequence: 1,
        starts_at_chapter: 1,
        description: null,
      };
      grouped[1] = {
        act: defaultAct,
        actNumber: 1,
        chapters: [...chaps].sort((a, b) => a.sequence - b.sequence),
      };
      return grouped;
    }

    // Sort acts by starts_at_chapter to determine boundaries and assign act numbers
    const sortedActs = [...actsList].sort(
      (a, b) => (a.starts_at_chapter || 0) - (b.starts_at_chapter || 0)
    );

    // Assign sequential act numbers based on start order
    const actsWithNumbers = sortedActs.map((act, index) => ({
      ...act,
      actNumber: index + 1,
    }));

    // Helper to find which act a chapter belongs to
    function findActForChapter(chapterSeq: number) {
      if (actsWithNumbers.length === 0) return null;

      let currentAct = actsWithNumbers[0];
      for (const act of actsWithNumbers) {
        if (chapterSeq >= (act.starts_at_chapter || 1)) {
          currentAct = act;
        } else {
          break;
        }
      }
      return currentAct;
    }

    // Create act groups with sequential numbers
    actsWithNumbers.forEach((act) => {
      grouped[act.actNumber] = { act, actNumber: act.actNumber, chapters: [] };
    });

    // Add chapters to their acts
    chaps.forEach((chapter) => {
      const act = findActForChapter(chapter.sequence);
      if (!act) return; // Skip if no act found

      if (!grouped[act.actNumber]) {
        grouped[act.actNumber] = { act, actNumber: act.actNumber, chapters: [] };
      }
      grouped[act.actNumber]!.chapters.push(chapter);
    });

    // Sort chapters within each act by sequence
    Object.values(grouped).forEach((group) => {
      group.chapters.sort((a, b) => a.sequence - b.sequence);
    });

    return grouped;
  }

  async function loadLoreData() {
    if (!book) return;
    try {
      const [loreFoldersData, loreDocumentsData] = await Promise.all([
        getLoreFoldersByProject(book.project_id),
        getLoreDocumentsByProject(book.project_id, true),
      ]);
      loreFolders = loreFoldersData;
      loreDocuments = loreDocumentsData;
      console.log(
        `Reloaded ${loreFolders.length} lore folders and ${loreDocuments.length} lore documents`
      );
    } catch (error) {
      console.error("Failed to reload lore data:", error);
      showNotification("Failed to reload lore data", "error");
    }
  }

  async function loadCharacters() {
    if (!book) return;
    try {
      const allCharactersData = await getCharacters({ project_id: book.project_id });
      allProjectCharacters = allCharactersData;
      const bookCharacterRelationships = await booksAPI.getBookCharacters(bookId).catch(() => []);

      // Build characterId -> role map
      const rolesMap = new SvelteMap<number, string>();
      const bookCharacterIds = new SvelteSet<number>();
      bookCharacterRelationships.forEach((rel: BookCharacterRelationship) => {
        rolesMap.set(rel.character_id, rel.role || "character");
        bookCharacterIds.add(rel.character_id);
      });
      characterRoles = rolesMap;

      // Filter to only characters in this book or in chapters
      const chapterIds = appState.chapters.map((c) => c.id);
      const batchResponse = await chapterCharactersAPI.getBatch(chapterIds);
      const chapterCharacterIds = new SvelteSet<number>();
      Object.values(batchResponse).forEach((chapterChars: Array<{ character_id: number }>) => {
        chapterChars.forEach((cc) => chapterCharacterIds.add(cc.character_id));
      });

      const relevantCharacters = allCharactersData.filter(
        (char) => bookCharacterIds.has(char.id) || chapterCharacterIds.has(char.id)
      );
      appState.characters = relevantCharacters;
      console.log(`Reloaded ${relevantCharacters.length} characters`);
    } catch (error) {
      console.error("Failed to reload characters:", error);
      showNotification("Failed to reload characters", "error");
    }
  }

  async function loadData() {
    // Set loading state
    appState.loading.chapters = true;
    appState.loading.characters = true;

    try {
      // Load book first to get project_id
      const bookData = await getBook(bookId);
      book = bookData;

      // Load book-character relationships to know which characters belong to this book
      const bookCharacterRelationships = await booksAPI.getBookCharacters(bookId).catch(() => []);

      // Build characterId -> role map and get list of character IDs for this book
      const rolesMap = new SvelteMap<number, string>();
      const bookCharacterIds = new SvelteSet<number>();
      bookCharacterRelationships.forEach((rel: BookCharacterRelationship) => {
        rolesMap.set(rel.character_id, rel.role || "character");
        bookCharacterIds.add(rel.character_id);
      });
      characterRoles = rolesMap;
      console.log("Loaded character roles:", bookCharacterRelationships.length);

      // Load all other data
      console.log("Loading data for project_id:", bookData.project_id);
      const [chaptersData, actsData, allCharactersData, loreFoldersData, loreDocumentsData] =
        await Promise.all([
          getChaptersByBook(bookId),
          getActsByBook(bookId),
          getCharacters({ project_id: bookData.project_id }),
          getLoreFoldersByProject(bookData.project_id),
          getLoreDocumentsByProject(bookData.project_id, true),
        ]);

      console.log("Raw loreDocumentsData:", loreDocumentsData);

      // Set lore data
      loreFolders = loreFoldersData;
      loreDocuments = loreDocumentsData;
      restoreSelectedFolder();
      console.log(
        `Loaded ${loreFolders.length} lore folders and ${loreDocuments.length} lore documents`
      );
      console.log("Lore folders:", loreFolders);
      console.log("Lore documents (first 5):", loreDocuments.slice(0, 5));

      // Update stores and acts first
      appState.chapters = chaptersData;
      acts = actsData.sort((a, b) => (a.starts_at_chapter || 0) - (b.starts_at_chapter || 0));

      // Load chapter-character associations using the batch endpoint with actual chapter IDs
      const chapterIds = chaptersData.map((c) => c.id);
      console.log(
        "Loading character associations for chapter IDs:",
        chapterIds.slice(0, 10),
        "..."
      );

      const batchResponse = await chapterCharactersAPI.getBatch(chapterIds);

      // Collect all character IDs that are associated with chapters
      const chapterCharacterIds = new SvelteSet<number>();
      Object.values(batchResponse).forEach((chapterChars: Array<{ character_id: number }>) => {
        chapterChars.forEach((cc) => chapterCharacterIds.add(cc.character_id));
      });

      // Find characters in chapters that don't have BookCharacter relationships
      const missingBookCharacters = Array.from(chapterCharacterIds).filter(
        (charId) => !bookCharacterIds.has(charId)
      );

      // Auto-create BookCharacter relationships for missing characters
      if (missingBookCharacters.length > 0) {
        console.log(
          `Found ${missingBookCharacters.length} characters in chapters without BookCharacter relationships. Auto-creating...`
        );
        try {
          await Promise.all(
            missingBookCharacters.map((charId) =>
              booksAPI
                .addCharacterToBook(bookId, {
                  character_id: charId,
                  role: "character",
                })
                .catch((err) => {
                  // Ignore if relationship already exists (race condition)
                  if (err.statusCode !== 400) throw err;
                })
            )
          );

          // Reload book-character relationships to get the new ones
          const updatedRelationships = await booksAPI.getBookCharacters(bookId);
          rolesMap.clear();
          bookCharacterIds.clear();
          updatedRelationships.forEach((rel: BookCharacterRelationship) => {
            rolesMap.set(rel.character_id, rel.role || "character");
            bookCharacterIds.add(rel.character_id);
          });
          characterRoles = rolesMap;
          console.log(
            `Successfully created ${missingBookCharacters.length} missing BookCharacter relationships`
          );
        } catch (error) {
          console.error("Failed to auto-create BookCharacter relationships:", error);
        }
      }

      // Combine book characters and chapter characters
      const allRelevantCharacterIds = new Set([...bookCharacterIds, ...chapterCharacterIds]);

      // Keep all project characters for import matching
      allProjectCharacters = allCharactersData;

      // Filter characters to only those in this book (either via book relationship or chapter association)
      const charactersData = allCharactersData.filter((char) =>
        allRelevantCharacterIds.has(char.id)
      );
      console.log(
        `Filtered to ${charactersData.length} characters for this book (${bookCharacterIds.size} via book, ${chapterCharacterIds.size} via chapters, out of ${allCharactersData.length} project characters)`
      );

      // Update character store
      appState.characters = charactersData;

      // Build chapter -> characters map from batch response, including role information
      const chapterCharMap = new SvelteMap<number, CharacterWithRole[]>();
      Object.entries(batchResponse).forEach(
        ([chapterIdStr, chapterCharacters]: [string, ChapterCharacter[]]) => {
          const chapterId = Number(chapterIdStr);
          const characters = chapterCharacters
            .map((cc): CharacterWithRole | undefined => {
              const char = charactersData.find((c) => c.id === cc.character_id);
              if (char) {
                // Add role information to character
                return {
                  ...char,
                  role: rolesMap.get(char.id) || "character",
                } as CharacterWithRole;
              }
              return undefined;
            })
            .filter((c): c is CharacterWithRole => c !== undefined);

          if (characters.length > 0) {
            chapterCharMap.set(chapterId, characters);
            console.log(
              `Chapter ${chapterId} has ${characters.length} characters:`,
              characters.map((c) => `${c.name} (${c.role})`)
            );
          }
        }
      );

      chapterCharacters = chapterCharMap;
      console.log("Chapter characters map size:", chapterCharacters.size);
    } catch (e) {
      console.error("Error loading planner:", e);
      const errorMsg = "Failed to load book data. Please try again.";
      appState.errors.chapters = errorMsg;
      showNotification(errorMsg, "error");
    } finally {
      appState.loading.chapters = false;
      appState.loading.characters = false;
    }
  }

  onMount(async () => {
    // Update global current book store
    appState.currentBookId = bookId;

    // Ensure URL reflects the current tab
    const currentHash = window.location.hash;
    const expectedHash = `#/book/${bookId}/${activeTab}`;
    if (currentHash !== expectedHash) {
      window.location.hash = expectedHash;
    }

    showCharacterPortraits =
      (localStorage.getItem(CONFIG.STORAGE_KEYS.CHARACTERS_SHOW_PORTRAITS) ?? "true") === "true";

    // Load all data
    await loadData();
  });

  function toggleCharacterPortraits() {
    showCharacterPortraits = !showCharacterPortraits;
    localStorage.setItem(
      CONFIG.STORAGE_KEYS.CHARACTERS_SHOW_PORTRAITS,
      String(showCharacterPortraits)
    );
  }

  function toggleShowAllCharacters() {
    showAllCharacters = !showAllCharacters;
  }

  function switchTab(tab: string) {
    activeTab = tab;
    // Update URL hash to persist tab selection
    window.location.hash = `#/book/${bookId}/${tab}`;
  }

  function clearFilter() {
    appState.filters.searchTerm = "";
  }

  function clearCharacterSearch() {
    characterSearchQuery = "";
  }

  function handleCharacterView(characterId: number) {
    contentModal = {
      isOpen: true,
      mode: "read",
      contentType: "character",
      itemId: characterId,
    };
  }

  function handleCharacterEdit(characterId: number) {
    contentModal = {
      isOpen: true,
      mode: "edit",
      contentType: "character",
      itemId: characterId,
    };
  }

  async function handleCharacterRemove(characterId: number) {
    // Find which chapters actually have this character
    const chaptersWithCharacter: number[] = [];
    chapterCharacters.forEach((characters, chapterId) => {
      if (characters.some((c) => c.id === characterId)) {
        chaptersWithCharacter.push(chapterId);
      }
    });

    const chapterCount = chaptersWithCharacter.length;
    const message =
      chapterCount > 0
        ? `This will remove the character from this book and ${chapterCount} chapter${chapterCount > 1 ? "s" : ""}, but not delete it permanently from the project.`
        : "This will remove the character from this book, but not delete it permanently from the project.";

    confirmModalConfig = {
      title: "Remove Character from Book?",
      message,
      confirmText: "Remove",
      cancelText: "Cancel",
      confirmClass: "btn-warning",
    };
    confirmModalCallback = async () => {
      try {
        // Remove from book
        await booksAPI.removeCharacterFromBook(bookId, characterId).catch((err) => {
          // Ignore if relationship doesn't exist
          if (err.statusCode !== 404) throw err;
        });

        // Remove from chapters where character actually appears
        if (chaptersWithCharacter.length > 0) {
          const removeFromChaptersPromises = chaptersWithCharacter.map((chapterId) =>
            chapterCharactersAPI.delete(chapterId, characterId)
          );
          await Promise.all(removeFromChaptersPromises);
        }

        showNotification("Character removed from book", "success");
        await loadData();
      } catch (error) {
        console.error("Failed to remove character:", error);
        showNotification("Failed to remove character from book", "error");
      }
    };
    confirmModalOpen = true;
  }

  async function handleCharacterDelete(characterId: number) {
    confirmModalConfig = {
      title: "Delete Character Permanently?",
      message:
        "This will permanently delete the character from all books in this project. This action cannot be undone.",
      confirmText: "Delete",
      cancelText: "Cancel",
      confirmClass: "btn-error",
    };
    confirmModalCallback = async () => {
      try {
        const { deleteCharacter } = await import("../../js/api/characters.ts");
        await deleteCharacter(characterId);
        showNotification("Character deleted permanently", "success");
        await loadData();
      } catch (error) {
        console.error("Failed to delete character:", error);
        showNotification("Failed to delete character", "error");
      }
    };
    confirmModalOpen = true;
  }

  async function handleCharacterRoleChange(characterId: number, newRole: string) {
    if (!book) return;

    try {
      await booksAPI.updateCharacterRole(book.id, characterId, newRole);
      showNotification("Character role updated", "success");
      await loadData();
    } catch (error) {
      console.error("Failed to update character role:", error);
      showNotification("Failed to update character role", "error");
    }
  }

  function handleAddCharacter() {
    // Open add character to book modal
    showAddCharacterModal = true;
  }

  function closeAddCharacterModal() {
    showAddCharacterModal = false;
  }

  async function handleAddCharacterComplete() {
    await loadData();
  }

  // ── Character import ────────────────────────────────────────────────────────

  async function handleImportCharacterFiles(files: File[]) {
    const entries = await parseDroppedFiles(files);
    if (entries.length === 0) {
      showNotification("No character entries found in the dropped files", "warning");
      return;
    }
    characterImportEntries = entries;
    characterImportModalOpen = true;
  }

  async function handleCharacterImportConfirm(decisions: CharacterImportDecision[]) {
    if (!book) return;
    characterImportModalOpen = false;

    let created = 0;
    let updated = 0;
    let failed = 0;

    for (const decision of decisions) {
      if (decision.action === "skip") continue;

      try {
        if (decision.action === "create") {
          // Create the character in the project
          const newChar = await createCharacter({
            project_id: book.project_id,
            name: decision.parsed.name,
            description: decision.parsed.description || null,
          });
          // Link to current book — ignore 400 (already associated)
          await booksAPI
            .addCharacterToBook(bookId, {
              character_id: newChar.id,
              role: "character",
            })
            .catch((err: unknown) => {
              if (!(err instanceof APIError && err.status === 400)) throw err;
            });
          created++;
        } else if (decision.action === "update" && decision.targetCharacterId) {
          // PUT /characters/{id} requires a full CharacterBase body (name is required).
          // Find the existing character so we can preserve all non-description fields.
          const existing = allProjectCharacters.find((c) => c.id === decision.targetCharacterId);
          if (!existing) throw new Error(`Character ${decision.targetCharacterId} not found`);
          await updateCharacter(decision.targetCharacterId, {
            name: existing.name,
            aliases: existing.aliases ?? undefined,
            description: decision.parsed.description || existing.description,
            skip_in_character_finder: existing.skip_in_character_finder,
            is_favourite: existing.is_favourite,
            portrait_x: existing.portrait_x,
            portrait_y: existing.portrait_y,
            portrait_zoom: existing.portrait_zoom,
          });
          // Ensure they're also linked to the current book — ignore 400 (already associated)
          await booksAPI
            .addCharacterToBook(bookId, {
              character_id: decision.targetCharacterId,
              role: "character",
            })
            .catch((err: unknown) => {
              if (!(err instanceof APIError && err.status === 400)) throw err;
            });
          updated++;
        }
      } catch (error) {
        const detail = error instanceof Error ? error.message : JSON.stringify(error);
        console.error(`Character import failed for "${decision.parsed.name}":`, detail);
        failed++;
      }
    }

    // Refresh
    await loadData();

    // Notify
    const parts: string[] = [];
    if (created > 0) parts.push(`${created} created`);
    if (updated > 0) parts.push(`${updated} updated`);
    if (failed > 0) parts.push(`${failed} failed`);
    if (parts.length > 0) {
      showNotification(parts.join(" · "), failed > 0 ? "warning" : "success");
    }
  }

  function handleCharacterImportCancel() {
    characterImportModalOpen = false;
    characterImportEntries = [];
  }

  function handleCreateNewCharacterFromModal() {
    // Close add modal and open character editor in create mode
    showAddCharacterModal = false;
    contentModal = {
      isOpen: true,
      mode: "edit",
      contentType: "character",
      itemId: null,
    };
  }

  // Lore handlers
  function handleSelectFolder(folderId: number | null) {
    selectedFolderId = folderId;
    // "All Documents" is stored as "null", which matches no folder on restore
    localStorage.setItem(CONFIG.STORAGE_KEYS.LORE_FOLDER_PREFIX + bookId, String(folderId));
  }

  // A missing or deleted folder leaves "All Documents" selected
  function restoreSelectedFolder() {
    const saved = Number(localStorage.getItem(CONFIG.STORAGE_KEYS.LORE_FOLDER_PREFIX + bookId));
    let folder = loreFolders.find((f) => f.id === saved);
    if (!folder) return;
    selectedFolderId = folder.id;
    // Open it and its parents so the selection is visible
    while (folder) {
      expandedFolders.add(folder.id);
      const parentId: number | null = folder.parent_folder_id;
      folder = loreFolders.find((f) => f.id === parentId);
    }
  }

  function handleCreateFolder(parentFolderId: number | null = null) {
    // Close any open dropdowns (DaisyUI dropdowns close when focus is removed)
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }

    // Start creating a new folder under the specified parent (or root if null)
    creatingFolderUnder = parentFolderId;
    newFolderName = "";
    // Expand the parent folder if creating under it
    if (parentFolderId !== null && !expandedFolders.has(parentFolderId)) {
      expandedFolders.add(parentFolderId);
    }
  }

  async function handleSaveNewFolder() {
    if (!book || !newFolderName.trim()) return;

    try {
      await createLoreFolder({
        name: newFolderName.trim(),
        parent_folder_id: creatingFolderUnder === "none" ? null : creatingFolderUnder,
        position: 0,
        project_id: book.project_id,
      });
      showNotification("Folder created successfully", "success");
      await loadLoreData();
      // Cancel creation mode
      creatingFolderUnder = "none";
      newFolderName = "";
    } catch (error) {
      console.error("Failed to create folder:", error);
      showNotification("Failed to create folder", "error");
    }
  }

  function handleCancelNewFolder() {
    creatingFolderUnder = "none";
    newFolderName = "";
  }

  function handleCreateDocument() {
    contentModal = {
      isOpen: true,
      mode: "edit",
      contentType: "lore",
      itemId: null,
      folderId: selectedFolderId,
    };
  }

  async function handleImportFiles(
    toCreate: Array<{ title: string; content: string }>,
    skipped: string[],
    folderId: number | null
  ) {
    if (!book) return;
    let importedCount = 0;
    const failed: string[] = [];

    for (const item of toCreate) {
      try {
        await createLoreDocument({
          project_id: book.project_id,
          title: item.title,
          content: item.content,
          folder_id: folderId,
        });
        importedCount++;
      } catch {
        failed.push(item.title);
      }
    }

    await loadLoreData();

    if (importedCount > 0 && skipped.length === 0 && failed.length === 0) {
      showNotification(
        `Imported ${importedCount} document${importedCount !== 1 ? "s" : ""}`,
        "success"
      );
    } else if (importedCount > 0 || skipped.length > 0 || failed.length > 0) {
      const parts: string[] = [];
      if (importedCount > 0) parts.push(`${importedCount} imported`);
      if (skipped.length > 0)
        parts.push(`${skipped.length} skipped (title already exists: ${skipped.join(", ")})`);
      if (failed.length > 0) parts.push(`${failed.length} failed`);
      showNotification(
        parts.join(" · "),
        skipped.length > 0 || failed.length > 0 ? "warning" : "success"
      );
    }
  }

  function handleEditFolder(folderId: number) {
    // Close any open dropdowns
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }

    const folder = loreFolders.find((f) => f.id === folderId);
    if (folder) {
      editingFolderId = folderId;
      editingFolderName = folder.name;
    }
  }

  async function handleSaveEditFolder() {
    if (!editingFolderId || !editingFolderName.trim()) return;

    try {
      await updateLoreFolder(editingFolderId, {
        name: editingFolderName.trim(),
      });
      showNotification("Folder updated successfully", "success");
      await loadLoreData();
      // Cancel edit mode
      editingFolderId = null;
      editingFolderName = "";
    } catch (error) {
      console.error("Failed to update folder:", error);
      showNotification("Failed to update folder", "error");
    }
  }

  function handleMoveFolder(folderId: number, newParentId: number | null) {
    const folder = loreFolders.find((f) => f.id === folderId);
    if (!folder) return;

    // Skip if already has this parent
    if (folder.parent_folder_id === newParentId) return;

    const destinationName =
      newParentId === null
        ? "root level"
        : loreFolders.find((f) => f.id === newParentId)?.name || "unknown folder";

    confirmModalConfig = {
      title: "Move Folder",
      message: `Move "${folder.name}" to ${newParentId === null ? "the root level" : `"${destinationName}"`}?`,
      confirmText: "Move",
      cancelText: "Cancel",
      confirmClass: "btn-primary",
    };

    confirmModalCallback = async () => {
      try {
        await updateLoreFolder(folderId, { parent_folder_id: newParentId });
        showNotification("Folder moved successfully", "success");
        await loadLoreData();
      } catch (error) {
        console.error("Failed to move folder:", error);
        showNotification("Failed to move folder", "error");
      }
    };

    confirmModalOpen = true;
  }

  function handleCancelEditFolder() {
    editingFolderId = null;
    editingFolderName = "";
  }

  function handleMoveDocument(documentId: number, newFolderId: number | null) {
    const doc = loreDocuments.find((d) => d.id === documentId);
    if (!doc) return;

    // Skip if already in the target folder
    if (doc.folder_id === newFolderId) return;

    const destinationName =
      newFolderId === null
        ? "root level"
        : loreFolders.find((f) => f.id === newFolderId)?.name || "unknown folder";

    confirmModalConfig = {
      title: "Move Document",
      message: `Move "${doc.title}" to ${newFolderId === null ? "the root level" : `"${destinationName}"`}?`,
      confirmText: "Move",
      cancelText: "Cancel",
      confirmClass: "btn-primary",
    };

    confirmModalCallback = async () => {
      try {
        const { updateLoreDocument } = await import("../../js/api/lore-documents.ts");
        await updateLoreDocument(documentId, { folder_id: newFolderId });
        showNotification("Document moved successfully", "success");
        await loadLoreData();
      } catch (error) {
        console.error("Failed to move document:", error);
        showNotification("Failed to move document", "error");
      }
    };

    confirmModalOpen = true;
  }

  async function handleDeleteFolder(folderId: number) {
    // Close any open dropdowns
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }

    const folder = loreFolders.find((f) => f.id === folderId);
    if (!folder) return;

    // Check if folder has children
    const children = loreFolders.filter((f) => f.parent_folder_id === folderId);
    const docs = loreDocuments.filter((d) => d.folder_id === folderId);

    let message = `Are you sure you want to delete "${folder.name}"?`;
    if (children.length > 0 || docs.length > 0) {
      message += "\n\nThis folder contains:";
      if (children.length > 0)
        message += `\n- ${children.length} subfolder${children.length > 1 ? "s" : ""}`;
      if (docs.length > 0) message += `\n- ${docs.length} document${docs.length > 1 ? "s" : ""}`;
      message += "\n\nAll contents will be moved to the parent folder.";
    }

    confirmModalConfig = {
      title: "Delete Folder",
      message,
      confirmText: "Delete",
      cancelText: "Cancel",
      confirmClass: "btn-error",
    };
    confirmModalCallback = async () => {
      try {
        await deleteLoreFolder(folderId);
        showNotification("Folder deleted successfully", "success");
        await loadLoreData();
      } catch (error) {
        console.error("Failed to delete folder:", error);
        showNotification("Failed to delete folder", "error");
      }
    };
    confirmModalOpen = true;
  }

  function handleViewDocument(documentId: number) {
    const doc = loreDocuments.find((d) => d.id === documentId);
    contentModal = {
      isOpen: true,
      mode: "read",
      contentType: "lore",
      itemId: documentId,
      folderId: doc?.folder_id || null,
    };
  }

  function handleEditDocument(documentId: number) {
    const doc = loreDocuments.find((d) => d.id === documentId);
    contentModal = {
      isOpen: true,
      mode: "edit",
      contentType: "lore",
      itemId: documentId,
      folderId: doc?.folder_id || null,
    };
  }

  async function handleDeleteDocument(documentId: number) {
    const doc = loreDocuments.find((d) => d.id === documentId);
    if (!doc) return;

    confirmModalConfig = {
      title: "Archive Lore Document",
      message: `Archive "${doc.title}"? It will be hidden from listings and search, but stays recoverable — toggle "Show archived" to view it again or restore it.`,
      confirmText: "Archive",
      cancelText: "Cancel",
      confirmClass: "btn-error",
    };
    confirmModalCallback = async () => {
      try {
        const { archiveLoreDocument } = await import("../../js/api/lore-documents.ts");
        await archiveLoreDocument(documentId);
        showNotification("Lore document archived", "success");
        await loadLoreData();
      } catch (error) {
        console.error("Failed to archive lore document:", error);
        showNotification("Failed to archive lore document", "error");
      }
    };
    confirmModalOpen = true;
  }

  async function handleUnarchiveDocument(documentId: number) {
    try {
      const { unarchiveLoreDocument } = await import("../../js/api/lore-documents.ts");
      await unarchiveLoreDocument(documentId);
      showNotification("Lore document restored", "success");
      await loadLoreData();
    } catch (error) {
      console.error("Failed to restore lore document:", error);
      showNotification("Failed to restore lore document", "error");
    }
  }

  function handleToggleShowArchivedLore() {
    showArchivedLore = !showArchivedLore;
  }

  function clearLoreSearch() {
    loreSearchQuery = "";
  }

  function toggleLoreSidebar() {
    showLoreSidebar = !showLoreSidebar;
  }

  // Chapter handlers
  function handleCreateChapter() {
    contentModal = {
      isOpen: true,
      mode: "edit",
      contentType: "chapter",
      itemId: null,
    };
  }

  function handleReadChapter(chapterId: number, highlightQuery?: string) {
    contentModal = {
      isOpen: true,
      mode: "read",
      contentType: "chapter",
      itemId: chapterId,
      highlightQuery: highlightQuery || "",
    };
  }

  function handleEditChapter(chapterId: number) {
    // Close any open dropdowns
    const activeElement = document.activeElement as HTMLElement;
    if (activeElement) {
      activeElement.blur();
    }

    contentModal = {
      isOpen: true,
      mode: "edit",
      contentType: "chapter",
      itemId: chapterId,
    };
  }

  async function handleViewHistory(chapterId: number) {
    historyChapterId = chapterId;
  }

  function closeHistoryModal() {
    historyChapterId = null;
  }

  async function handleRestoreChapter(content: string, title: string) {
    if (!historyChapterId) return;

    try {
      await updateChapter(historyChapterId, { content, title });
      // Reload chapters
      const newChapters = await getChaptersByBook(bookId);
      appState.chapters = newChapters;
      showNotification("Chapter restored from history", "success");
    } catch (error) {
      console.error("Failed to restore chapter:", error);
      throw error;
    }
  }

  function closeContentModal() {
    contentModal = {
      ...contentModal,
      isOpen: false,
    };
  }

  async function handleContentModalSave() {
    if (contentModal.contentType === "chapter") {
      // Reload chapters after save
      const newChapters = await getChaptersByBook(bookId);
      appState.chapters = newChapters;

      // Reload book to get updated word count
      const updatedBook = await getBook(bookId);
      book = updatedBook;

      console.log(
        "[PlannerPage] Reloaded after chapter save. Book word count:",
        updatedBook.word_count
      );

      // Check for duplicate sequence numbers
      const sequenceCounts = new SvelteMap<number, number>();
      newChapters.forEach((ch) => {
        sequenceCounts.set(ch.sequence, (sequenceCounts.get(ch.sequence) || 0) + 1);
      });

      const hasDuplicates = Array.from(sequenceCounts.values()).some((count) => count > 1);
      console.log("[PlannerPage] Sequence counts:", Object.fromEntries(sequenceCounts));
      console.log("[PlannerPage] Has duplicates:", hasDuplicates);

      if (hasDuplicates) {
        console.log("[PlannerPage] Auto-renumbering to fix duplicates");
        // Close modal to prevent stale data issues
        closeContentModal();

        // Automatically renumber to fix duplicates
        try {
          await renumberChapters(bookId);
          const reorderedChapters = await getChaptersByBook(bookId);
          appState.chapters = reorderedChapters;
          showNotification("Chapters automatically renumbered to fix duplicates", "info");
        } catch (error) {
          console.error("Failed to renumber chapters:", error);
          showNotification("Failed to renumber chapters", "error");
        }
      }
    } else if (contentModal.contentType === "character") {
      // Reload characters after save
      await loadCharacters();
    } else if (contentModal.contentType === "lore") {
      // Reload lore data after save
      await loadLoreData();
    }
  }

  function handleContentModalEdit(itemId: number) {
    // Switch from read to edit mode
    contentModal = {
      ...contentModal,
      mode: "edit",
      itemId: itemId,
    };
  }

  async function handleDeleteChapter(chapterId: number) {
    confirmModalConfig = {
      title: "Delete Chapter",
      message: "Are you sure you want to delete this chapter? This action cannot be undone.",
      confirmText: "Delete",
      cancelText: "Cancel",
      confirmClass: "btn-error",
    };

    confirmModalCallback = async () => {
      try {
        await deleteChapter(chapterId);
        // Reload chapters
        const newChapters = await getChaptersByBook(bookId);
        appState.chapters = newChapters;
        showNotification("Chapter deleted successfully", "success");

        // Check if there are gaps in sequence numbers and auto-renumber
        const sortedChapters = [...newChapters].sort((a, b) => a.sequence - b.sequence);
        let hasGaps = false;
        for (let i = 0; i < sortedChapters.length; i++) {
          if (sortedChapters[i]!.sequence !== i + 1) {
            hasGaps = true;
            break;
          }
        }

        if (hasGaps) {
          // Automatically renumber to close gaps
          try {
            await renumberChapters(bookId);
            const reorderedChapters = await getChaptersByBook(bookId);
            appState.chapters = reorderedChapters;
            showNotification("Chapters automatically renumbered to close gaps", "info");
          } catch (error) {
            console.error("Failed to renumber chapters:", error);
            showNotification("Failed to renumber chapters", "error");
          }
        }
      } catch (error) {
        console.error("Failed to delete chapter:", error);
        // The API explains refusals (e.g. timeline dependencies), so show its message.
        showNotification(
          error instanceof Error ? error.message : "Failed to delete chapter",
          "error"
        );
      }
    };

    confirmModalOpen = true;
  }

  async function handleMoveChapterUp(chapterId: number) {
    try {
      const chapter = appState.chapters.find((c) => c.id === chapterId);
      if (!chapter || chapter.sequence <= 1) return;

      await updateChapter(chapterId, { sequence: chapter.sequence - 1 });
      // Reload chapters
      const newChapters = await getChaptersByBook(bookId);
      appState.chapters = newChapters;
      showNotification("Chapter moved up", "success");
    } catch (error) {
      console.error("Failed to move chapter:", error);
      showNotification("Failed to move chapter", "error");
    }
  }

  async function handleMoveChapterDown(chapterId: number) {
    try {
      const chapter = appState.chapters.find((c) => c.id === chapterId);
      if (!chapter) return;

      await updateChapter(chapterId, { sequence: chapter.sequence + 1 });
      // Reload chapters
      const newChapters = await getChaptersByBook(bookId);
      appState.chapters = newChapters;
      showNotification("Chapter moved down", "success");
    } catch (error) {
      console.error("Failed to move chapter:", error);
      showNotification("Failed to move chapter", "error");
    }
  }

  async function handleRemoveCharacterFromChapter(chapterId: number, characterId: number) {
    try {
      await chapterCharactersAPI.delete(chapterId, characterId);
      await refreshChapterCharacters();
      showNotification("Character removed from chapter", "success");
    } catch (error) {
      console.error("Failed to remove character:", error);
      showNotification("Failed to remove character", "error");
    }
  }

  function handleFindCharacters(chapterId: number) {
    finderChapterId = chapterId;
  }

  function closeCharacterFinder() {
    finderChapterId = null;
  }

  async function handleCharacterFinderComplete(addedCharacterIds: number[]) {
    // Merge any newly book-relevant characters in from the already-cached
    // allProjectCharacters (no refetch needed -- the finder never creates
    // characters, only associates existing ones) and rebuild the per-chapter
    // character map via the existing lightweight refresh. Deliberately NOT
    // loadData() -- it gates the whole page behind appState.loading.chapters,
    // which unmounts/remounts everything and resets scroll position.
    const existingIds = new Set(appState.characters.map((c) => c.id));
    const newlyRelevant = addedCharacterIds
      .filter((id) => !existingIds.has(id))
      .map((id) => allProjectCharacters.find((c) => c.id === id))
      .filter((c): c is Character => c !== undefined);
    if (newlyRelevant.length > 0) {
      appState.characters = [...appState.characters, ...newlyRelevant];
    }
    await refreshChapterCharacters();
  }

  async function refreshChapterCharacters() {
    // Reload chapter-character relationships
    const batchResponse = await chapterCharactersAPI.getBatch(appState.chapters.map((c) => c.id));
    const chapterCharMap = new SvelteMap<number, CharacterWithRole[]>();
    Object.entries(batchResponse).forEach(
      ([chapterIdStr, chapterCharacters]: [string, ChapterCharacter[]]) => {
        const chapterId = Number(chapterIdStr);
        const characters = chapterCharacters
          .map((cc): CharacterWithRole | undefined => {
            const char = appState.characters.find((c) => c.id === cc.character_id);
            if (char) {
              return {
                ...char,
                role: characterRoles.get(char.id) || "character",
              } as CharacterWithRole;
            }
            return undefined;
          })
          .filter((c): c is CharacterWithRole => c !== undefined);

        if (characters.length > 0) {
          chapterCharMap.set(chapterId, characters);
        }
      }
    );

    chapterCharacters = chapterCharMap;
  }

  // Act handlers
  async function handleCreateAct() {
    try {
      const nextSequence = acts.length + 1;

      // Start the new act at the same chapter as the last act
      // This allows the user to easily adjust where they want the act break
      let startsAt = 1;

      if (acts.length > 0) {
        const sortedActs = [...acts].sort(
          (a, b) => (a.starts_at_chapter || 0) - (b.starts_at_chapter || 0)
        );
        const lastAct = sortedActs[sortedActs.length - 1]!;
        // Use the same starting chapter as the last act
        startsAt = lastAct.starts_at_chapter || 1;
      }

      const data = {
        book_id: bookId,
        title: `Act ${nextSequence}`,
        sequence: nextSequence,
        starts_at_chapter: startsAt,
        description: null,
      };

      await createAct(data);
      showNotification("Act created successfully", "success");

      // Reload acts
      const updatedActs = await getActsByBook(bookId);
      acts = updatedActs.sort((a, b) => (a.starts_at_chapter || 0) - (b.starts_at_chapter || 0));
    } catch (error) {
      console.error("Error creating act:", error);
      showNotification("Failed to create act", "error");
    }
  }

  async function handleUpdateAct(
    actId: number,
    updates: { title?: string; description?: string | null; starts_at_chapter?: number }
  ) {
    try {
      await updateAct(actId, updates);

      // Update local state
      const actIndex = acts.findIndex((a) => a.id === actId);
      if (actIndex !== -1) {
        const act = acts[actIndex]!;
        if (updates.title !== undefined) {
          act.title = updates.title;
        }
        if (updates.description !== undefined) {
          act.description = updates.description;
        }
        if (updates.starts_at_chapter !== undefined) {
          act.starts_at_chapter = updates.starts_at_chapter;
        }
      }

      showNotification("Act updated successfully", "success");
    } catch (error) {
      console.error("Error updating act:", error);
      showNotification("Failed to update act", "error");
      throw error;
    }
  }

  async function handleDeleteAct(actId: number) {
    confirmModalConfig = {
      title: "Delete Act",
      message:
        "Are you sure you want to delete this act? This will not delete the chapters, but they will need to be reassigned to other acts.",
      confirmText: "Delete",
      cancelText: "Cancel",
      confirmClass: "btn-error",
    };

    confirmModalCallback = async () => {
      try {
        await deleteAct(actId);
        showNotification("Act deleted successfully", "success");

        // Reload acts
        const updatedActs = await getActsByBook(bookId);
        acts = updatedActs.sort((a, b) => (a.starts_at_chapter || 0) - (b.starts_at_chapter || 0));
      } catch (error) {
        console.error("Error deleting act:", error);
        showNotification("Failed to delete act", "error");
      }
    };

    confirmModalOpen = true;
  }

  async function handleConfirmModalConfirm() {
    confirmModalOpen = false;
    if (confirmModalCallback) {
      await confirmModalCallback();
      confirmModalCallback = null;
    }
  }

  function handleConfirmModalCancel() {
    confirmModalOpen = false;
    confirmModalCallback = null;
  }

  // Chapter import handlers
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

  async function handleImportChapters(files: ParsedChapterFile[]) {
    isImporting = true;
    const conflicts: ImportConflict[] = [];
    const toCreate: ParsedChapterFile[] = [];

    try {
      for (const file of files) {
        // Find conflicting chapters by sequence or title
        const matchBySeq =
          file.sequence !== null
            ? appState.chapters.find((c) => c.sequence === file.sequence)
            : null;
        const matchByTitle = appState.chapters.find(
          (c) => c.title.toLowerCase() === file.title.toLowerCase()
        );

        const match = matchBySeq || matchByTitle;

        if (match) {
          // Fetch full chapter content and compare hashes
          let identical = false;
          try {
            const fullChapter = await getChapter(match.id);
            const existingHash = await computeHash(fullChapter.content || "");
            identical = existingHash === file.contentHash;
          } catch (error) {
            console.error(`Failed to fetch chapter ${match.id} for comparison:`, error);
          }

          conflicts.push({
            filename: file.filename,
            title: file.title,
            sequence: file.sequence,
            content: file.content,
            contentHash: file.contentHash,
            wordCount: file.wordCount,
            conflictType: matchBySeq ? "sequence" : "title",
            existingChapterId: match.id,
            existingChapterTitle: match.title,
            existingChapterSequence: match.sequence,
            identicalContent: identical,
          });
        } else {
          toCreate.push(file);
        }
      }

      // Create non-conflicting chapters
      if (toCreate.length > 0) {
        await createImportedChapters(toCreate);
      }

      // Show conflict modal if needed — keep isImporting=true until resolved
      if (conflicts.length > 0) {
        importConflicts = conflicts;
        importConflictModalOpen = true;
        return; // isImporting cleared by handleImportConflictResolve/Cancel
      }

      if (toCreate.length > 0) {
        showNotification(
          `Imported ${toCreate.length} chapter${toCreate.length !== 1 ? "s" : ""} successfully`,
          "success"
        );
      }
    } finally {
      if (!importConflictModalOpen) {
        isImporting = false;
      }
    }
  }

  async function createImportedChapters(files: ParsedChapterFile[]) {
    const maxSeq =
      appState.chapters.length > 0 ? Math.max(...appState.chapters.map((c) => c.sequence)) : 0;
    let nextSeq = maxSeq + 1;

    for (const file of files) {
      const sequence = file.sequence ?? nextSeq++;
      // If we used a specified sequence, still track for auto-assign
      if (file.sequence !== null && file.sequence >= nextSeq) {
        nextSeq = file.sequence + 1;
      }

      await createChapter({
        book_id: bookId,
        title: file.title,
        sequence,
        content: file.content,
        word_count: file.wordCount,
      });
    }

    // Refresh
    const newChapters = await getChaptersByBook(bookId);
    appState.chapters = newChapters;

    const updatedBook = await getBook(bookId);
    book = updatedBook;
  }

  async function handleImportConflictResolve(resolved: ResolvedConflict[]) {
    importConflictModalOpen = false;

    try {
      const toOverwrite = resolved.filter((r) => r.resolution === "overwrite");
      const toCreateNew = resolved.filter((r) => r.resolution === "create_new");
      const skipped = resolved.filter((r) => r.resolution === "skip");

      // Overwrite existing chapters
      for (const { conflict } of toOverwrite) {
        await updateChapter(conflict.existingChapterId, {
          title: conflict.title,
          content: conflict.content,
          word_count: conflict.wordCount,
        });
      }

      // Create new chapters with next available sequence
      if (toCreateNew.length > 0) {
        const createFiles: ParsedChapterFile[] = toCreateNew.map(({ conflict }) => ({
          filename: conflict.filename,
          title: conflict.title,
          sequence: null, // auto-assign
          content: conflict.content,
          contentHash: conflict.contentHash,
          wordCount: conflict.wordCount,
        }));
        await createImportedChapters(createFiles);
      } else if (toOverwrite.length > 0) {
        // Refresh if we only overwrote (createImportedChapters already refreshes)
        const newChapters = await getChaptersByBook(bookId);
        appState.chapters = newChapters;

        const updatedBook = await getBook(bookId);
        book = updatedBook;
      }

      // Summary notification
      const parts: string[] = [];
      if (toOverwrite.length > 0) parts.push(`${toOverwrite.length} overwritten`);
      if (toCreateNew.length > 0) parts.push(`${toCreateNew.length} created`);
      if (skipped.length > 0) parts.push(`${skipped.length} skipped`);
      if (parts.length > 0) {
        showNotification(`Import resolved: ${parts.join(", ")}`, "success");
      }
    } finally {
      isImporting = false;
    }
  }

  function handleImportConflictCancel() {
    importConflictModalOpen = false;
    importConflicts = [];
    isImporting = false;
  }

  async function handleExportEpub() {
    if (!book || isExporting) return;

    isExporting = true;
    try {
      await exportBookAsEpub(book.id, book.title, book.series_title, book.series_number);
      showNotification("ePUB exported successfully", "success");
    } catch (error) {
      console.error("Failed to export ePUB:", error);
      const message = error instanceof Error ? error.message : "Failed to export ePUB";
      showNotification(message, "error");
    } finally {
      isExporting = false;
    }
  }

  async function handleExportMarkdown() {
    if (!book || isExporting) return;

    isExporting = true;
    try {
      await exportBookAsMarkdown(book.id, book.title);
      showNotification("Markdown exported successfully", "success");
    } catch (error) {
      console.error("Failed to export Markdown:", error);
      const message = error instanceof Error ? error.message : "Failed to export Markdown";
      showNotification(message, "error");
    } finally {
      isExporting = false;
    }
  }
</script>

{#if appState.loading.chapters}
  <div class="flex items-center justify-center h-screen">
    <BookLoader size={64} />
  </div>
{:else if appState.errors.chapters}
  <div class="container mx-auto p-6">
    <div class="alert alert-error">
      <span>{appState.errors.chapters}</span>
    </div>
  </div>
{:else if book}
  <div class="flex flex-col h-screen">
    <!-- Top Navigation Bar -->
    <nav class="bg-base-200 border-b border-base-300 px-4 py-2">
      <div class="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-2">
        <!-- Top row: Back button and book info -->
        <div class="flex items-center gap-4 min-w-0">
          <button
            class="btn btn-sm btn-ghost btn-circle shrink-0"
            onclick={() => (window.location.hash = "#/")}
            title="Back to projects"
          >
            <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M15 19l-7-7 7-7"
              />
            </svg>
          </button>

          <div class="flex items-center gap-2 min-w-0 flex-1">
            <svg class="w-6 h-6 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M12 6.042A8.967 8.967 0 006 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 016 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 016-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0018 18a8.967 8.967 0 00-6 2.292m0-14.25v14.25"
              />
            </svg>
            <div class="min-w-0">
              <h1 class="text-lg font-bold truncate">{book.title}</h1>
              {#if book.series_title}
                <p class="text-xs opacity-70 truncate">
                  {book.series_title}
                  {#if book.series_number}
                    · Book {book.series_number}{/if}
                </p>
              {/if}
            </div>
          </div>
        </div>

        <!-- Bottom row (mobile) / Center (desktop): View mode tabs -->
        <div class="flex items-center justify-center lg:justify-start gap-2">
          <div class="btn-group">
            <button
              class={["btn btn-sm hover:bg-base-300", { "btn-active": activeTab === "plan" }]}
              onclick={() => switchTab("plan")}
              title="Chapters view"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2"
                />
              </svg>
              <span class="hidden sm:inline ml-1">Chapters</span>
            </button>
            <button
              class={["btn btn-sm hover:bg-base-300", { "btn-active": activeTab === "characters" }]}
              onclick={() => switchTab("characters")}
              title="Characters view"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z"
                />
              </svg>
              <span class="hidden sm:inline ml-1">Characters</span>
            </button>
            <button
              class={["btn btn-sm hover:bg-base-300", { "btn-active": activeTab === "lore" }]}
              onclick={() => switchTab("lore")}
              title="Lore view"
            >
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M12 6.042A8.967 8.967 0 006 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 016 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 016-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0018 18a8.967 8.967 0 00-6 2.292m0-14.25v14.25"
                />
              </svg>
              <span class="hidden sm:inline ml-1">Lore</span>
            </button>
          </div>

          <!-- Export dropdown -->
          <div class="dropdown dropdown-end">
            <button class="btn btn-sm hover:bg-base-300" disabled={isExporting} title="Export book">
              {#if isExporting}
                <BookLoader size={20} />
              {:else}
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"
                  />
                </svg>
              {/if}
              <span class="hidden sm:inline ml-1">Export</span>
              <svg class="w-3 h-3 ml-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M19 9l-7 7-7-7"
                />
              </svg>
            </button>
            <ul
              tabindex="0"
              role="menu"
              class="dropdown-content menu bg-base-200 rounded-box z-50 w-48 p-2 shadow-lg border border-base-300 mt-1"
              onkeydown={(e) => {
                if (e.key === "Escape") (document.activeElement as HTMLElement)?.blur();
              }}
            >
              <li>
                <button class="flex items-center gap-2 w-full text-left" onclick={handleExportEpub}>
                  <svg
                    class="w-4 h-4 shrink-0"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M12 6.042A8.967 8.967 0 006 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 016 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 016-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0018 18a8.967 8.967 0 00-6 2.292m0-14.25v14.25"
                    />
                  </svg>
                  Export as EPUB
                </button>
              </li>
              <li>
                <button
                  class="flex items-center gap-2 w-full text-left"
                  onclick={handleExportMarkdown}
                >
                  <svg
                    class="w-4 h-4 shrink-0"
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
                  Export as Markdown
                </button>
              </li>
              <li>
                <button
                  class="flex items-center gap-2 w-full text-left"
                  onclick={() => {
                    editionsPanelOpen = true;
                  }}
                >
                  <svg
                    class="w-4 h-4 shrink-0"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M9 12h3.75M9 15h3.75M9 18h3.75m3-14.25H6.75A2.25 2.25 0 004.5 6v13.5A2.25 2.25 0 006.75 21.75h10.5A2.25 2.25 0 0019.5 19.5V6a2.25 2.25 0 00-2.25-2.25h-1.5m-6 0v3h6v-3m-6 0h6"
                    />
                  </svg>
                  Manage Editions
                </button>
              </li>
            </ul>
          </div>
        </div>
      </div>
    </nav>

    <!-- Main Content Area -->
    <div class="flex flex-1 overflow-hidden">
      {#if activeTab === "plan"}
        <ChaptersTab
          {filteredChapters}
          {chaptersByAct}
          {chapterCharacters}
          searchTerm={appState.filters.searchTerm}
          {contentSearchMode}
          {contentSearchResults}
          {isContentSearching}
          {isImporting}
          onToggleContentSearch={handleToggleContentSearch}
          onCreateAct={handleCreateAct}
          onCreateChapter={handleCreateChapter}
          onClearFilter={clearFilter}
          onUpdateSearchTerm={(data) => (appState.filters.searchTerm = data.value)}
          onReadChapter={(data) => handleReadChapter(data.chapterId, data.highlightQuery)}
          onEditChapter={(data) => handleEditChapter(data.chapterId)}
          onFindCharacters={(data) => handleFindCharacters(data.chapterId)}
          onViewHistory={(data) => handleViewHistory(data.chapterId)}
          onDeleteChapter={(data) => handleDeleteChapter(data.chapterId)}
          onMoveChapterUp={(data) => handleMoveChapterUp(data.chapterId)}
          onMoveChapterDown={(data) => handleMoveChapterDown(data.chapterId)}
          onRemoveCharacterFromChapter={(data) =>
            handleRemoveCharacterFromChapter(data.chapterId, data.characterId)}
          onUpdateAct={(data) => handleUpdateAct(data.actId, data.updates)}
          onDeleteAct={(data) => handleDeleteAct(data.actId)}
          onImportChapters={(data) => handleImportChapters(data.files)}
        />
      {:else if activeTab === "characters"}
        <CharactersTab
          characters={charactersWithRoles}
          searchQuery={characterSearchQuery}
          roleFilter={characterRoleFilter}
          viewMode={characterViewMode}
          showPortraits={showCharacterPortraits}
          {showAllCharacters}
          {inBookCharacterIds}
          onUpdateSearchQuery={(data) => {
            characterSearchQuery = data.value;
          }}
          onClearSearch={clearCharacterSearch}
          onUpdateRoleFilter={(data) => {
            characterRoleFilter = data.value;
          }}
          onUpdateViewMode={(data) => {
            characterViewMode = data.mode;
          }}
          onToggleShowPortraits={toggleCharacterPortraits}
          onToggleShowAllCharacters={toggleShowAllCharacters}
          onAddCharacter={handleAddCharacter}
          onViewCharacter={(data) => handleCharacterView(data.characterId)}
          onEditCharacter={(data) => handleCharacterEdit(data.characterId)}
          onRemoveCharacter={(data) => handleCharacterRemove(data.characterId)}
          onDeleteCharacter={(data) => handleCharacterDelete(data.characterId)}
          onChangeCharacterRole={(data) => handleCharacterRoleChange(data.characterId, data.role)}
          onImportCharacterFiles={(data) => handleImportCharacterFiles(data.files)}
        />
      {:else if activeTab === "lore"}
        <LoreTab
          {loreFolders}
          {selectedFolderId}
          {expandedFolders}
          {editingFolderId}
          bind:editingFolderName
          {creatingFolderUnder}
          bind:newFolderName
          {showLoreSidebar}
          {loreDocuments}
          {filteredLoreDocuments}
          {loreSearchQuery}
          {showArchivedLore}
          {getFolderName}
          onSelectFolder={(data) => handleSelectFolder(data.folderId)}
          onClickFolder={(data) => handleFolderClick(data.folderId)}
          onCreateFolder={(data) => handleCreateFolder(data.parentFolderId)}
          onEditFolder={(data) => handleEditFolder(data.folderId)}
          onDeleteFolder={(data) => handleDeleteFolder(data.folderId)}
          onSaveNewFolder={handleSaveNewFolder}
          onCancelNewFolder={handleCancelNewFolder}
          onSaveEditFolder={handleSaveEditFolder}
          onCancelEditFolder={handleCancelEditFolder}
          onMoveFolder={(data) => handleMoveFolder(data.folderId, data.newParentId)}
          onMoveDocument={(data) => handleMoveDocument(data.documentId, data.newFolderId)}
          onCreateDocument={handleCreateDocument}
          onViewDocument={(data) => handleViewDocument(data.documentId)}
          onEditDocument={(data) => handleEditDocument(data.documentId)}
          onDeleteDocument={(data) => handleDeleteDocument(data.documentId)}
          onUnarchiveDocument={(data) => handleUnarchiveDocument(data.documentId)}
          onToggleShowArchived={handleToggleShowArchivedLore}
          onUpdateSearchQuery={(data) => {
            loreSearchQuery = data.value;
          }}
          onClearSearch={clearLoreSearch}
          onToggleSidebar={toggleLoreSidebar}
          onImportFiles={(data) => handleImportFiles(data.toCreate, data.skipped, data.folderId)}
        />
      {/if}
    </div>
  </div>
{:else}
  <div class="container mx-auto p-6">
    <div class="alert alert-info">
      <span>No book data found.</span>
    </div>
  </div>
{/if}

<!-- Full-page overlay container for vanilla JS views (editor, reader, history) -->
<div id="planner-overlay" class="fixed inset-0 bg-base-100 z-[100] hidden overflow-hidden">
  <div id="plan-view" class="h-full w-full flex flex-col">
    <main class="flex-1 flex flex-col overflow-hidden">
      <!-- Editor, reader, and history views will be injected here by vanilla JS -->
    </main>
  </div>
</div>

<!-- Unified Content Modal (Chapters & Characters & Lore, Read & Edit) -->
{#if contentModal.isOpen}
  <ContentModal
    mode={contentModal.mode}
    contentType={contentModal.contentType}
    itemId={contentModal.itemId}
    {bookId}
    projectId={book?.project_id || 0}
    folderId={contentModal.folderId || null}
    {loreFolders}
    nextChapterNumber={appState.chapters.length + 1}
    onClose={closeContentModal}
    onSave={handleContentModalSave}
    onEdit={handleContentModalEdit}
    highlightQuery={contentModal.highlightQuery || ""}
  />
{/if}

<!-- Add Character to Book Modal -->
{#if showAddCharacterModal && book}
  <AddCharacterToBookModal
    {bookId}
    projectId={book.project_id}
    existingCharacterIds={appState.characters.map((c) => c.id)}
    onClose={closeAddCharacterModal}
    onComplete={handleAddCharacterComplete}
    onCreateNewCharacter={handleCreateNewCharacterFromModal}
  />
{/if}

<!-- Character Finder Modal -->
{#if finderChapterId !== null && book}
  <CharacterFinderModal
    chapterId={finderChapterId}
    bookId={book.id}
    existingBookCharacterIds={appState.characters.map((c) => c.id)}
    bookCharacters={appState.characters}
    onClose={closeCharacterFinder}
    onComplete={handleCharacterFinderComplete}
  />
{/if}

<!-- Chapter History Modal -->
{#if historyChapterId !== null}
  <ChapterHistoryModal
    chapterId={historyChapterId}
    onClose={closeHistoryModal}
    onRestore={handleRestoreChapter}
  />
{/if}

<!-- Editions Panel -->
{#if editionsPanelOpen && book}
  <EditionsPanel
    bookId={book.id}
    bookTitle={book.title}
    onClose={() => {
      editionsPanelOpen = false;
    }}
  />
{/if}

<!-- Confirm Modal -->
<ConfirmModal
  isOpen={confirmModalOpen}
  title={confirmModalConfig.title}
  message={confirmModalConfig.message}
  confirmText={confirmModalConfig.confirmText}
  cancelText={confirmModalConfig.cancelText}
  confirmClass={confirmModalConfig.confirmClass}
  onConfirm={handleConfirmModalConfirm}
  onCancel={handleConfirmModalCancel}
/>

<!-- Chapter Import Conflict Modal -->
<ChapterImportConflictModal
  isOpen={importConflictModalOpen}
  conflicts={importConflicts}
  onResolve={(resolved) => handleImportConflictResolve(resolved)}
  onCancel={handleImportConflictCancel}
/>

<!-- Character Import Review Modal -->
<CharacterImportReviewModal
  isOpen={characterImportModalOpen}
  parsedEntries={characterImportEntries}
  projectCharacters={allProjectCharacters}
  onConfirm={(decisions) => handleCharacterImportConfirm(decisions)}
  onCancel={handleCharacterImportCancel}
/>
