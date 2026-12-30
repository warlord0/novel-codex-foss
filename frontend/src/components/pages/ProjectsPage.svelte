<script lang="ts">
  import { onMount } from "svelte";
  import { SvelteSet } from "svelte/reactivity";
  import { getBooks, deleteBook } from "../../js/api/books.ts";
  import { getSeries } from "../../js/api/series.ts";
  import { getProjects } from "../../js/api/projects.ts";
  import { exportProjectAsMarkdown } from "../../js/api/exports.ts";
  import { showNotification } from "../../js/utils/notifications.ts";
  import CONFIG from "../../js/config.ts";
  import type { Book, Series, Project } from "../../types/index.js";
  import NovelCard from "../NovelCard.svelte";
  import NovelListItem from "../NovelListItem.svelte";
  import BookModal from "../BookModal.svelte";
  import ConfirmModal from "../ConfirmModal.svelte";
  import ProjectsModal from "../ProjectsModal.svelte";
  import SeriesModal from "../SeriesModal.svelte";
  import PublishExportModal from "../PublishExportModal.svelte";
  import BookLoader from "../BookLoader.svelte";

  type SortBy =
    | "series"
    | "published"
    | "published-asc"
    | "updated"
    | "name"
    | "name-desc"
    | "word-count";
  type GroupBy = "series" | "none";
  type ViewMode = "grid" | "list";

  interface SeriesWithNovels extends Series {
    novels: Book[];
  }

  interface ProjectWithSeries extends Project {
    series: SeriesWithNovels[];
  }

  let allNovels = $state.raw<Book[]>([]);
  let allSeries = $state.raw<Series[]>([]);
  let allProjects = $state.raw<Project[]>([]);

  let isLoading = $state(true);
  let searchTerm = $state("");

  let isBookModalOpen = $state(false);
  let editingBookId = $state<number | null>(null);

  let isConfirmModalOpen = $state(false);
  let bookToDeleteId = $state<number | null>(null);

  let isProjectsModalOpen = $state(false);
  let isSeriesModalOpen = $state(false);
  let seriesBeingEdited = $state<Series | null>(null);
  let isPublishExportModalOpen = $state(false);

  let defaultSeriesProjectId = $state<number | null>(null);
  let defaultBookSeriesId = $state<number | null>(null);

  let viewMode = $state<ViewMode>("grid");
  let sortBy = $state<SortBy>("series");
  let groupBy = $state<GroupBy>("none");
  const collapsedItems = new SvelteSet<string>();

  onMount(() => {
    viewMode = (localStorage.getItem(CONFIG.STORAGE_KEYS.PROJECTS_VIEW_MODE) || "grid") as ViewMode;
    sortBy = (localStorage.getItem(CONFIG.STORAGE_KEYS.PROJECTS_SORT_BY) || "series") as SortBy;
    groupBy = (localStorage.getItem(CONFIG.STORAGE_KEYS.PROJECTS_GROUP_BY) || "none") as GroupBy;

    const storedCollapsed = localStorage.getItem(CONFIG.STORAGE_KEYS.PROJECTS_COLLAPSED_ITEMS);
    if (storedCollapsed) {
      try {
        for (const key of JSON.parse(storedCollapsed) as string[]) {
          collapsedItems.add(key);
        }
      } catch {
        // Corrupt storage — leave the set empty
      }
    }

    loadData();
  });

  function toggleCollapse(key: string) {
    if (collapsedItems.has(key)) {
      collapsedItems.delete(key);
    } else {
      collapsedItems.add(key);
    }
    localStorage.setItem(
      CONFIG.STORAGE_KEYS.PROJECTS_COLLAPSED_ITEMS,
      JSON.stringify([...collapsedItems])
    );
  }

  async function loadData() {
    isLoading = true;
    try {
      const [novels, series, projects] = await Promise.all([
        getBooks(),
        getSeries(),
        getProjects(),
      ]);
      allNovels = novels || [];
      allSeries = series || [];
      allProjects = projects || [];
    } catch (error) {
      console.error("Error loading page data:", error);
      showNotification("Failed to load novels and series", "error");
    } finally {
      isLoading = false;
    }
  }

  // --- Event Handlers ---
  function openNewBookModal() {
    editingBookId = null;
    isBookModalOpen = true;
  }

  function handleEditNovel(bookId: number) {
    // Changed from CustomEvent<number> to number
    editingBookId = bookId;
    isBookModalOpen = true;
  }

  function handleDeleteNovel(bookId: number) {
    // Changed from CustomEvent<number> to number
    bookToDeleteId = bookId;
    isConfirmModalOpen = true;
  }

  async function executeDelete() {
    if (bookToDeleteId === null) return;

    try {
      await deleteBook(bookToDeleteId);
      showNotification("Novel deleted successfully", "success");
      allNovels = allNovels.filter((n) => n.id !== bookToDeleteId);
    } catch (error) {
      console.error("Error deleting novel:", error);
      showNotification("Failed to delete novel", "error");
    } finally {
      isConfirmModalOpen = false;
      bookToDeleteId = null;
    }
  }

  function handleNavigate(bookId: number) {
    // Changed from CustomEvent<number> to number
    window.location.hash = `#/book/${bookId}`;
  }

  function handleSortSelect(newSort: SortBy) {
    sortBy = newSort;
    localStorage.setItem(CONFIG.STORAGE_KEYS.PROJECTS_SORT_BY, newSort);
    (document.activeElement as HTMLElement)?.blur();
    showNotification(`Sorted by ${getSortLabel(newSort)}`, "success");
  }

  function handleGroupSelect(newGroup: GroupBy) {
    groupBy = newGroup;
    localStorage.setItem(CONFIG.STORAGE_KEYS.PROJECTS_GROUP_BY, newGroup);
    (document.activeElement as HTMLElement)?.blur();
    if (newGroup === "series") {
      showNotification("Grouped by series", "success");
    } else {
      showNotification("Grouping removed", "success");
    }
  }

  function handleViewModeSelect(newViewMode: ViewMode) {
    viewMode = newViewMode;
    localStorage.setItem(CONFIG.STORAGE_KEYS.PROJECTS_VIEW_MODE, newViewMode);
  }

  function openSeriesEdit(s: Series) {
    seriesBeingEdited = s;
    isSeriesModalOpen = true;
  }

  function openAddSeriesForProject(p: Project) {
    defaultSeriesProjectId = p.id;
    seriesBeingEdited = null;
    isSeriesModalOpen = true;
  }

  async function handleProjectExport(p: Project) {
    try {
      showNotification(`Exporting "${p.title}"…`, "info");
      await exportProjectAsMarkdown(p.id, p.title);
      showNotification("Project export downloaded", "success");
    } catch (error) {
      console.error("Project export failed:", error);
      showNotification("Failed to export project", "error");
    }
  }

  function openAddNovelForSeries(s: Series) {
    defaultBookSeriesId = s.id;
    editingBookId = null;
    isBookModalOpen = true;
  }

  async function handleModalSave() {
    await loadData();
  }

  const filteredNovels = $derived(
    allNovels.filter((novel) => {
      const query = searchTerm.toLowerCase();
      return (
        novel.title.toLowerCase().includes(query) ||
        novel.series_title?.toLowerCase().includes(query)
      );
    })
  );

  const sortedNovels = $derived(sortNovels(filteredNovels, sortBy));

  const groupedData = $derived(generateGroupedData(sortedNovels, allSeries, allProjects, groupBy));

  // --- Logic Functions (from original file) ---

  function sortNovels(novels: Book[], currentSortBy: SortBy): Book[] {
    const sorted = [...novels];
    // This is the same sorting logic from the original projects.ts
    switch (currentSortBy) {
      case "series":
        return sorted.sort((a, b) => {
          const aIsInSeries = a.series_id != null;
          const bIsInSeries = b.series_id != null;
          if (aIsInSeries && !bIsInSeries) return -1;
          if (!aIsInSeries && bIsInSeries) return 1;
          if (aIsInSeries && bIsInSeries) {
            const seriesTitleA = a.series_title || "";
            const seriesTitleB = b.series_title || "";
            const seriesTitleCompare = seriesTitleA.localeCompare(seriesTitleB);
            if (seriesTitleCompare !== 0) return seriesTitleCompare;
            const aNum = a.series_number == null ? Infinity : a.series_number;
            const bNum = b.series_number == null ? Infinity : b.series_number;
            if (aNum !== bNum) return aNum - bNum;
          }
          return a.title.localeCompare(b.title);
        });
      case "published":
        return sorted.sort(
          (a, b) =>
            new Date(b.published_date || b.created_at).getTime() -
            new Date(a.published_date || a.created_at).getTime()
        );
      case "published-asc":
        return sorted.sort(
          (a, b) =>
            new Date(a.published_date || a.created_at).getTime() -
            new Date(b.published_date || b.created_at).getTime()
        );
      case "updated":
        return sorted.sort(
          (a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
        );
      case "name":
        return sorted.sort((a, b) => a.title.localeCompare(b.title));
      case "name-desc":
        return sorted.sort((a, b) => b.title.localeCompare(a.title));
      case "word-count":
        return sorted.sort((a, b) => (b.word_count || 0) - (a.word_count || 0));
      default:
        return sorted;
    }
  }

  function generateGroupedData(
    novels: Book[],
    series: Series[],
    projects: Project[],
    currentGroupBy: GroupBy
  ) {
    if (currentGroupBy !== "series") return null;

    const seriesById: Record<number, SeriesWithNovels> = series.reduce(
      (acc, s) => {
        acc[s.id] = { ...s, novels: [] };
        return acc;
      },
      {} as Record<number, SeriesWithNovels>
    );

    const standaloneNovels: Book[] = [];
    for (const novel of novels) {
      const targetSeries = novel.series_id ? seriesById[novel.series_id] : undefined;
      if (targetSeries) {
        targetSeries.novels.push(novel);
      } else {
        standaloneNovels.push(novel);
      }
    }

    const projectsById: Record<number, ProjectWithSeries> = projects.reduce(
      (acc, p) => {
        acc[p.id] = { ...p, series: [] };
        return acc;
      },
      {} as Record<number, ProjectWithSeries>
    );

    const unassignedSeries: SeriesWithNovels[] = [];
    for (const s of Object.values(seriesById)) {
      const targetProject = s.project_id ? projectsById[s.project_id] : undefined;
      if (targetProject) {
        targetProject.series.push(s);
      } else {
        unassignedSeries.push(s);
      }
    }

    const projectsWithContent = Object.values(projectsById);

    return {
      projects: projectsWithContent,
      unassignedSeries,
      standaloneNovels,
    };
  }

  function getSortLabel(s: SortBy): string {
    const labels: Record<SortBy, string> = {
      series: "Series",
      published: "published (newest)",
      "published-asc": "published (oldest)",
      updated: "recently modified",
      name: "title A-Z",
      "name-desc": "title Z-A",
      "word-count": "word count",
    };
    return labels[s] || s;
  }
</script>

<BookModal
  isOpen={isBookModalOpen}
  bookId={editingBookId}
  defaultSeriesId={defaultBookSeriesId}
  onSave={handleModalSave}
  onClose={() => {
    isBookModalOpen = false;
    defaultBookSeriesId = null;
  }}
/>
<ProjectsModal
  isOpen={isProjectsModalOpen}
  onSave={handleModalSave}
  onClose={() => {
    isProjectsModalOpen = false;
  }}
/>
<SeriesModal
  isOpen={isSeriesModalOpen}
  series={seriesBeingEdited}
  defaultProjectId={defaultSeriesProjectId}
  onSave={handleModalSave}
  onClose={() => {
    isSeriesModalOpen = false;
    seriesBeingEdited = null;
    defaultSeriesProjectId = null;
  }}
/>
<PublishExportModal
  isOpen={isPublishExportModalOpen}
  onClose={() => {
    isPublishExportModalOpen = false;
  }}
/>
<ConfirmModal
  isOpen={isConfirmModalOpen}
  title="Delete Novel"
  message="Are you sure you want to delete this novel? This action cannot be undone."
  confirmText="Delete"
  confirmClass="btn-error"
  onConfirm={executeDelete}
  onCancel={() => {
    isConfirmModalOpen = false;
  }}
/>

<div class="container mx-auto px-2 py-8 max-w-7xl">
  <!-- Header -->
  <div class="text-center mb-8">
    <h1 class="text-4xl font-bold mb-2">Your Novels</h1>
    <p class="text-base-content/70">
      This is your personal library of novels. Which one do you want to work on today?
    </p>
  </div>

  <!-- Controls Bar -->
  <div class="flex flex-col lg:flex-row justify-between items-start lg:items-center gap-4 mb-6">
    <!-- Left Controls -->
    <div class="flex flex-wrap items-center gap-2 w-full lg:w-auto">
      <!-- Search -->
      <div class="relative flex-1 lg:flex-initial">
        <div class="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none z-10">
          <svg
            class="w-5 h-5 text-base-content/40"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
            ><path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z"
            /></svg
          >
        </div>
        <input
          type="text"
          placeholder="Search name/series..."
          class="input input-sm w-full lg:w-64 pl-10 pr-10"
          bind:value={searchTerm}
        />
        {#if searchTerm}
          <button
            onclick={() => (searchTerm = "")}
            class="absolute inset-y-0 right-0 pr-3 flex items-center text-base-content/40 hover:text-base-content"
            title="Clear search"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"
              ><path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M6 18L18 6M6 6l12 12"
              /></svg
            >
          </button>
        {/if}
      </div>

      <!-- Sort -->
      <div class="dropdown dropdown-end">
        <div tabindex="0" role="button" class="btn btn-sm btn-ghost gap-2">
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"
            ><path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M3 4.5h14.25M3 9h9.75M3 13.5h9.75m4.5-4.5v12m0 0l-3.75-3.75M17.25 21L21 17.25"
            /></svg
          >
          <span class="hidden sm:inline">Sort</span>
          <span class="hidden lg:inline text-xs opacity-70">{getSortLabel(sortBy)}</span>
        </div>
        <ul
          tabindex="0"
          role="menu"
          class="dropdown-content z-[100] menu p-2 shadow-lg bg-base-200 rounded-box w-52 mt-2"
        >
          <li>
            <button class="w-full text-left" onclick={() => handleSortSelect("series")}
              >Series</button
            >
          </li>
          <li></li>
          <li>
            <button class="w-full text-left" onclick={() => handleSortSelect("published")}
              >Published (Newest)</button
            >
          </li>
          <li>
            <button class="w-full text-left" onclick={() => handleSortSelect("published-asc")}
              >Published (Oldest)</button
            >
          </li>
          <li>
            <button class="w-full text-left" onclick={() => handleSortSelect("updated")}
              >Recently Modified</button
            >
          </li>
          <li></li>
          <li>
            <button class="w-full text-left" onclick={() => handleSortSelect("name")}
              >Title (A-Z)</button
            >
          </li>
          <li>
            <button class="w-full text-left" onclick={() => handleSortSelect("name-desc")}
              >Title (Z-A)</button
            >
          </li>
          <li></li>
          <li>
            <button class="w-full text-left" onclick={() => handleSortSelect("word-count")}
              >Word Count</button
            >
          </li>
        </ul>
      </div>

      <!-- Group By -->
      <div class="dropdown dropdown-end">
        <div tabindex="0" role="button" class="btn btn-sm btn-ghost gap-2">
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"
            ><path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25h16.5"
            /></svg
          >
          <span class="hidden sm:inline">Group By</span>
          <span class="hidden lg:inline text-xs opacity-70"
            >{groupBy === "series" ? "Series" : "None"}</span
          >
        </div>
        <ul
          tabindex="0"
          role="menu"
          class="dropdown-content z-[100] menu p-2 shadow-lg bg-base-200 rounded-box w-52 mt-2"
        >
          <li>
            <button class="w-full text-left" onclick={() => handleGroupSelect("series")}
              >Series</button
            >
          </li>
          <li>
            <button class="w-full text-left" onclick={() => handleGroupSelect("none")}>None</button>
          </li>
        </ul>
      </div>

      <!-- View Toggle -->
      <div class="join">
        <button
          class={["join-item btn btn-sm", { "btn-active": viewMode === "grid" }]}
          onclick={() => handleViewModeSelect("grid")}
          title="Grid view"
        >
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"
            ><path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M3.75 6A2.25 2.25 0 016 3.75h2.25A2.25 2.25 0 0110.5 6v2.25a2.25 2.25 0 01-2.25 2.25H6a2.25 2.25 0 01-2.25-2.25V6zM3.75 15.75A2.25 2.25 0 016 13.5h2.25a2.25 2.25 0 012.25 2.25V18a2.25 2.25 0 01-2.25 2.25H6A2.25 2.25 0 013.75 18v-2.25zM13.5 6a2.25 2.25 0 012.25-2.25H18A2.25 2.25 0 0120.25 6v2.25A2.25 2.25 0 0118 10.5h-2.25a2.25 2.25 0 01-2.25-2.25V6zM13.5 15.75a2.25 2.25 0 012.25-2.25H18a2.25 2.25 0 012.25 2.25V18A2.25 2.25 0 0118 20.25h-2.25A2.25 2.25 0 0113.5 18v-2.25z"
            /></svg
          >
        </button>
        <button
          class={["join-item btn btn-sm", { "btn-active": viewMode === "list" }]}
          onclick={() => handleViewModeSelect("list")}
          title="List view"
        >
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"
            ><path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M8.25 6.75h12M8.25 12h12m-12 5.25h12M3.75 6.75h.007v.008H3.75V6.75zm.375 0a.375.375 0 11-.75 0 .375.375 0 01.75 0zM3.75 12h.007v.008H3.75V12zm.375 0a.375.375 0 11-.75 0 .375.375 0 01.75 0zm-.375 5.25h.007v.008H3.75v-.008zm.375 0a.375.375 0 11-.75 0 .375.375 0 01.75 0z"
            /></svg
          >
        </button>
      </div>
    </div>

    <!-- Right Controls -->
    <div class="flex flex-wrap items-center gap-2">
      <div class="divider divider-horizontal hidden lg:flex my-0 mx-2"></div>
      <button
        class="btn btn-sm btn-secondary gap-2"
        onclick={() => (isPublishExportModalOpen = true)}
      >
        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"
          ><path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12"
          /></svg
        >
        Publish export
      </button>
      <div class="divider divider-horizontal hidden lg:flex my-0 mx-2"></div>
      <div class="dropdown dropdown-end">
        <div tabindex="0" role="button" class="btn btn-sm btn-ghost btn-circle">
          <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"
            ><path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924-1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"
            ></path><path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"
            ></path></svg
          >
        </div>
        <ul
          tabindex="0"
          role="menu"
          class="dropdown-content z-[100] menu p-2 shadow-lg bg-base-200 rounded-box w-52 mt-2"
        >
          <li>
            <button class="w-full text-left" onclick={() => (isProjectsModalOpen = true)}
              >Edit Projects</button
            >
          </li>
        </ul>
      </div>
    </div>
  </div>

  <!-- Content Area -->
  <div id="novels-content" class="bg-base-200 rounded-box p-6">
    {#if isLoading}
      <div class="col-span-full flex justify-center py-12">
        <BookLoader size={64} />
      </div>
    {:else if sortedNovels.length === 0}
      <div class="col-span-full text-center py-12">
        {#if searchTerm}
          <div class="mb-4">
            <svg
              class="w-16 h-16 mx-auto text-base-content/30"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
              ><path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z"
              /></svg
            >
          </div>
          <h3 class="text-lg font-semibold mb-2">No novels found</h3>
          <p class="text-base-content/70 mb-4">Try a different search term</p>
        {:else}
          <div class="mb-4">
            <svg
              class="w-16 h-16 mx-auto text-base-content/30"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
              ><path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M12 6.042A8.967 8.967 0 006 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 016 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 016-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0018 18a8.967 8.967 0 00-6 2.292m0-14.25v14.25"
              /></svg
            >
          </div>
          <h3 class="text-lg font-semibold mb-2">No novels yet</h3>
          <p class="text-base-content/70 mb-4">Create your first novel to get started!</p>
          <button class="btn btn-primary" onclick={openNewBookModal}>Create Your First Novel</button
          >
        {/if}
      </div>
    {:else if groupBy === "series" && groupedData}
      <div class="space-y-6">
        {#each groupedData.projects as project (project.id)}
          <div class="collapse collapse-arrow bg-base-200 rounded-box !mx-0 group/project-row">
            <input
              type="checkbox"
              checked={!collapsedItems.has("p-" + project.id)}
              onchange={() => toggleCollapse("p-" + project.id)}
            />
            <div class="collapse-title text-lg font-semibold flex items-center gap-2 !px-2">
              {project.title}
              <button
                type="button"
                class="btn btn-ghost btn-xs btn-circle opacity-0 group-hover/project-row:opacity-100 transition-opacity relative z-[1]"
                onclick={(e) => {
                  e.stopPropagation();
                  openAddSeriesForProject(project);
                }}
                title="Add series to project"
              >
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M12 4v16m8-8H4"
                  />
                </svg>
              </button>
              <button
                type="button"
                class="btn btn-ghost btn-xs btn-circle opacity-0 group-hover/project-row:opacity-100 transition-opacity relative z-[1]"
                onclick={(e) => {
                  e.stopPropagation();
                  handleProjectExport(project);
                }}
                title="Export project as Markdown zip"
              >
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"
                  />
                </svg>
              </button>
              <button
                type="button"
                class="btn btn-ghost btn-xs btn-circle opacity-0 group-hover/project-row:opacity-100 transition-opacity relative z-[1]"
                onclick={(e) => {
                  e.stopPropagation();
                  window.location.hash = `#/timeline/${project.id}`;
                }}
                title="Story timeline"
              >
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M4 6h9M4 12h14M4 18h6"
                  />
                </svg>
              </button>
              <button
                type="button"
                class="btn btn-ghost btn-xs btn-circle opacity-0 group-hover/project-row:opacity-100 transition-opacity relative z-[1]"
                onclick={(e) => {
                  e.stopPropagation();
                  window.location.hash = `#/name-registry/${project.id}`;
                }}
                title="Character name registry"
              >
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M17 20h5v-2a4 4 0 00-3-3.87M9 20H4v-2a4 4 0 013-3.87m6-1.13a4 4 0 10-4-4 4 4 0 004 4zm6 0a4 4 0 10-4-4"
                  />
                </svg>
              </button>
            </div>
            <div class="collapse-content !px-0 !py-0">
              <div class="space-y-4">
                {#each project.series as series (series.id)}
                  <div class="collapse collapse-arrow bg-base-100 rounded-box group/series-row">
                    <input
                      type="checkbox"
                      checked={!collapsedItems.has("s-" + series.id)}
                      onchange={() => toggleCollapse("s-" + series.id)}
                    />
                    <div class="collapse-title text-md font-semibold flex items-center gap-2">
                      {series.title}
                      <span class="badge badge-sm badge-ghost">{series.novels.length}</span>
                      <button
                        type="button"
                        class="btn btn-ghost btn-xs btn-circle opacity-0 group-hover/series-row:opacity-100 transition-opacity relative z-[1]"
                        onclick={(e) => {
                          e.stopPropagation();
                          openSeriesEdit(series);
                        }}
                        title="Edit series"
                      >
                        <svg
                          class="w-3.5 h-3.5"
                          fill="none"
                          stroke="currentColor"
                          viewBox="0 0 24 24"
                        >
                          <path
                            stroke-linecap="round"
                            stroke-linejoin="round"
                            stroke-width="2"
                            d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"
                          />
                        </svg>
                      </button>
                      <button
                        type="button"
                        class="btn btn-ghost btn-xs btn-circle opacity-0 group-hover/series-row:opacity-100 transition-opacity relative z-[1]"
                        onclick={(e) => {
                          e.stopPropagation();
                          openAddNovelForSeries(series);
                        }}
                        title="Add novel to series"
                      >
                        <svg
                          class="w-3.5 h-3.5"
                          fill="none"
                          stroke="currentColor"
                          viewBox="0 0 24 24"
                        >
                          <path
                            stroke-linecap="round"
                            stroke-linejoin="round"
                            stroke-width="2"
                            d="M12 4v16m8-8H4"
                          />
                        </svg>
                      </button>
                    </div>
                    <div class="collapse-content !px-0 !py-0">
                      {#if viewMode === "list"}
                        <div class="space-y-2 pt-4">
                          {#each series.novels as book (book.id)}
                            <NovelListItem
                              {book}
                              onEdit={handleEditNovel}
                              onDelete={handleDeleteNovel}
                              onNavigate={handleNavigate}
                            />
                          {/each}
                        </div>
                      {:else}
                        <div
                          class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 pt-4 px-4 pb-4 bg-base-200 rounded-box"
                        >
                          {#each series.novels as book (book.id)}
                            <NovelCard
                              {book}
                              onEdit={handleEditNovel}
                              onDelete={handleDeleteNovel}
                              onNavigate={handleNavigate}
                            />
                          {/each}
                        </div>
                      {/if}
                    </div>
                  </div>
                {/each}
              </div>
            </div>
          </div>
        {/each}
        {#each groupedData.unassignedSeries as series (series.id)}
          <div class="collapse collapse-arrow bg-base-200 rounded-box group/series-row">
            <input
              type="checkbox"
              checked={!collapsedItems.has("s-" + series.id)}
              onchange={() => toggleCollapse("s-" + series.id)}
            />
            <div class="collapse-title text-lg font-semibold flex items-center gap-2">
              {series.title}
              <span class="badge badge-sm badge-ghost">{series.novels.length}</span>
              <button
                type="button"
                class="btn btn-ghost btn-xs btn-circle opacity-0 group-hover/series-row:opacity-100 transition-opacity relative z-[1]"
                onclick={(e) => {
                  e.stopPropagation();
                  openSeriesEdit(series);
                }}
                title="Edit series"
              >
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"
                  />
                </svg>
              </button>
              <button
                type="button"
                class="btn btn-ghost btn-xs btn-circle opacity-0 group-hover/series-row:opacity-100 transition-opacity relative z-[1]"
                onclick={(e) => {
                  e.stopPropagation();
                  openAddNovelForSeries(series);
                }}
                title="Add novel to series"
              >
                <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M12 4v16m8-8H4"
                  />
                </svg>
              </button>
            </div>
            <div class="collapse-content">
              {#if viewMode === "list"}
                <div class="space-y-2 pt-4">
                  {#each series.novels as book (book.id)}
                    <NovelListItem
                      {book}
                      onEdit={handleEditNovel}
                      onDelete={handleDeleteNovel}
                      onNavigate={handleNavigate}
                    />
                  {/each}
                </div>
              {:else}
                <div
                  class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 pt-4 px-4 pb-4 bg-base-300 rounded-box"
                >
                  {#each series.novels as book (book.id)}
                    <NovelCard
                      {book}
                      onEdit={handleEditNovel}
                      onDelete={handleDeleteNovel}
                      onNavigate={handleNavigate}
                    />
                  {/each}
                </div>
              {/if}
            </div>
          </div>
        {/each}
        {#if groupedData.standaloneNovels.length > 0}
          <div class="collapse collapse-arrow bg-base-200 rounded-box">
            <input
              type="checkbox"
              checked={!collapsedItems.has("standalone")}
              onchange={() => toggleCollapse("standalone")}
            />
            <div class="collapse-title text-lg font-semibold">Standalone Novels</div>
            <div class="collapse-content">
              {#if viewMode === "list"}
                <div class="space-y-2 pt-4">
                  {#each groupedData.standaloneNovels as book (book.id)}
                    <NovelListItem
                      {book}
                      onEdit={handleEditNovel}
                      onDelete={handleDeleteNovel}
                      onNavigate={handleNavigate}
                    />
                  {/each}
                </div>
              {:else}
                <div
                  class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 pt-4 px-4 pb-4 bg-base-300 rounded-box"
                >
                  {#each groupedData.standaloneNovels as book (book.id)}
                    <NovelCard
                      {book}
                      onEdit={handleEditNovel}
                      onDelete={handleDeleteNovel}
                      onNavigate={handleNavigate}
                    />
                  {/each}
                </div>
              {/if}
            </div>
          </div>
        {/if}
      </div>
    {:else if viewMode === "list"}
      <div class="space-y-2">
        {#each sortedNovels as book (book.id)}
          <NovelListItem
            {book}
            onEdit={handleEditNovel}
            onDelete={handleDeleteNovel}
            onNavigate={handleNavigate}
          />
        {/each}
      </div>
    {:else}
      <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
        {#each sortedNovels as book (book.id)}
          <NovelCard
            {book}
            onEdit={handleEditNovel}
            onDelete={handleDeleteNovel}
            onNavigate={handleNavigate}
          />
        {/each}
      </div>
    {/if}
  </div>
</div>
