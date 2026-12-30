<script lang="ts">
  import { onMount } from "svelte";
  import { chapterHistoryAPI } from "../js/api/index.ts";
  import { getChapter } from "../js/api/chapters.ts";
  import { showNotification } from "../js/utils/notifications.ts";
  import type { ChapterHistory, Chapter } from "../types/index.js";
  import { diffLines, type Change } from "diff";
  import ConfirmModal from "./ConfirmModal.svelte";
  import BookLoader from "./BookLoader.svelte";

  const {
    chapterId,
    onClose,
    onRestore,
  }: {
    chapterId: number;
    onClose: () => void;
    onRestore: (content: string, title: string) => Promise<void>;
  } = $props();

  let currentChapter = $state<Chapter | null>(null);
  let historyRecords = $state.raw<ChapterHistory[]>([]);
  let isLoading = $state(true);
  let selectedVersion = $state<ChapterHistory | null>(null);
  let compareWith = $state<"current" | "previous" | null>("current");
  let diffResult = $state.raw<Change[]>([]);
  let showRestoreConfirm = $state(false);

  onMount(async () => {
    await Promise.all([loadCurrentChapter(), loadHistory()]);
  });

  async function loadCurrentChapter() {
    try {
      currentChapter = await getChapter(chapterId);
    } catch (error) {
      console.error("Failed to load current chapter:", error);
      showNotification("Failed to load current chapter", "error");
    }
  }

  async function loadHistory() {
    isLoading = true;
    try {
      historyRecords = await chapterHistoryAPI.getByChapter(chapterId);
      console.log(`Loaded ${historyRecords.length} history records`);
    } catch (error) {
      console.error("Failed to load chapter history:", error);
      showNotification("Failed to load chapter history", "error");
    } finally {
      isLoading = false;
    }
  }

  function formatDate(dateString: string): string {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMs / 3600000);
    const diffDays = Math.floor(diffMs / 86400000);

    if (diffMins < 1) return "Just now";
    if (diffMins < 60) return `${diffMins} minute${diffMins > 1 ? "s" : ""} ago`;
    if (diffHours < 24) return `${diffHours} hour${diffHours > 1 ? "s" : ""} ago`;
    if (diffDays < 7) return `${diffDays} day${diffDays > 1 ? "s" : ""} ago`;

    return date.toLocaleDateString() + " " + date.toLocaleTimeString();
  }

  function selectVersion(version: ChapterHistory) {
    selectedVersion = version;
    calculateDiff();
  }

  function calculateDiff() {
    if (!selectedVersion || !currentChapter) {
      diffResult = [];
      return;
    }

    let oldContent = "";

    if (compareWith === "current") {
      oldContent = selectedVersion.content || "";
      diffResult = diffLines(oldContent, currentChapter.content || "");
    } else if (compareWith === "previous") {
      const currentIndex = historyRecords.findIndex((h) => h.id === selectedVersion!.id);
      if (currentIndex < historyRecords.length - 1) {
        const previousVersion = historyRecords[currentIndex + 1]!;
        oldContent = previousVersion.content || "";
        diffResult = diffLines(oldContent, selectedVersion.content || "");
      } else {
        diffResult = [];
      }
    }
  }

  function setCompareMode(mode: "current" | "previous") {
    compareWith = mode;
    calculateDiff();
  }

  function handleRestore() {
    if (!selectedVersion) return;
    showRestoreConfirm = true;
  }

  async function confirmRestore() {
    showRestoreConfirm = false;
    if (!selectedVersion) return;

    try {
      await onRestore(selectedVersion.content, selectedVersion.title);
      showNotification("Chapter restored successfully", "success");
      onClose();
    } catch (error) {
      console.error("Failed to restore chapter:", error);
      showNotification("Failed to restore chapter", "error");
    }
  }

  function getDiffLineClass(change: Change): string {
    if (change.added) return "bg-success/20 text-success-content";
    if (change.removed) return "bg-error/20 text-error-content";
    return "";
  }

  function getDiffSymbol(change: Change): string {
    if (change.added) return "+";
    if (change.removed) return "-";
    return " ";
  }
</script>

<dialog class="modal modal-open">
  <div
    class="modal-box flex flex-col p-0 fixed inset-0 w-full h-full min-h-screen max-w-none rounded-none md:relative md:inset-auto md:w-11/12 md:max-w-6xl md:h-[95vh] md:min-h-0 md:rounded-box"
    style="margin: 0;"
  >
    <!-- Header -->
    <div class="flex items-center justify-between p-4 border-b border-base-300">
      <div>
        <h3 class="font-bold text-lg">Chapter History</h3>
        {#if currentChapter}
          <p class="text-sm text-base-content/70">{currentChapter.title}</p>
        {:else}
          <p class="text-sm text-base-content/70">Loading...</p>
        {/if}
      </div>
      <button class="btn btn-sm btn-ghost btn-circle" aria-label="Close" onclick={onClose}>
        <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M6 18L18 6M6 6l12 12"
          />
        </svg>
      </button>
    </div>

    <div class="flex-1 flex overflow-hidden">
      <!-- Sidebar - Version List -->
      <div class="w-80 border-r border-base-300 flex flex-col">
        <div class="p-4 border-b border-base-300">
          <h4 class="font-semibold text-sm">Version History</h4>
          <p class="text-xs text-base-content/60 mt-1">
            {historyRecords.length} version{historyRecords.length !== 1 ? "s" : ""}
          </p>
        </div>

        <div class="flex-1 overflow-y-auto">
          {#if isLoading}
            <div class="flex items-center justify-center py-8">
              <BookLoader size={40} />
            </div>
          {:else if historyRecords.length === 0}
            <div class="p-4 text-center text-sm text-base-content/60">No history available</div>
          {:else}
            <div class="divide-y divide-base-300">
              {#each historyRecords as version, index (version.id)}
                <button
                  class={[
                    "w-full text-left p-4 hover:bg-base-200 transition-colors",
                    { "bg-base-200": selectedVersion?.id === version.id },
                  ]}
                  onclick={() => selectVersion(version)}
                >
                  <div class="flex items-start justify-between gap-2">
                    <div class="flex-1 min-w-0">
                      <div class="text-sm font-medium truncate">{version.title}</div>
                      <div class="text-xs text-base-content/60 mt-1">
                        {formatDate(version.history_created_at)}
                      </div>
                      <div class="text-xs text-base-content/50 mt-0.5">
                        {version.word_count?.toLocaleString() || 0} words
                      </div>
                    </div>
                    {#if index === 0}
                      <span class="badge badge-sm badge-primary">Latest</span>
                    {/if}
                  </div>
                </button>
              {/each}
            </div>
          {/if}
        </div>
      </div>

      <!-- Main Content Area -->
      <div class="flex-1 flex flex-col overflow-hidden">
        {#if !selectedVersion}
          <div class="flex-1 flex items-center justify-center text-base-content/60">
            <div class="text-center">
              <svg
                class="w-16 h-16 mx-auto mb-4 opacity-30"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"
                />
              </svg>
              <p>Select a version to view</p>
            </div>
          </div>
        {:else}
          <!-- Compare Mode Toggle -->
          <div class="p-4 border-b border-base-300 flex items-center justify-between">
            <div class="join">
              <button
                class={["join-item btn btn-sm", { "btn-active": compareWith === "current" }]}
                onclick={() => setCompareMode("current")}
              >
                Compare with Current
              </button>
              <button
                class={["join-item btn btn-sm", { "btn-active": compareWith === "previous" }]}
                onclick={() => setCompareMode("previous")}
                disabled={historyRecords.findIndex((h) => h.id === selectedVersion!.id) >=
                  historyRecords.length - 1}
              >
                Compare with Previous
              </button>
            </div>

            <button class="btn btn-sm btn-primary" onclick={handleRestore}>
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"
                />
              </svg>
              Restore This Version
            </button>
          </div>

          <!-- Diff View -->
          <div class="flex-1 overflow-auto p-4 bg-base-200">
            {#if diffResult.length === 0}
              <div class="text-center text-base-content/60 py-8">No differences to show</div>
            {:else}
              <div class="bg-base-100 rounded-lg p-4 font-mono text-sm">
                <!-- unkeyed: diff Change objects have no identity; result is replaced wholesale per comparison -->
                {#each diffResult as change, index (index)}
                  {#if change.value.trim()}
                    <div class="flex">
                      <span class="w-8 shrink-0 text-base-content/50 select-none">
                        {getDiffSymbol(change)}
                      </span>
                      <pre
                        class="flex-1 whitespace-pre-wrap {getDiffLineClass(
                          change
                        )} px-2 -mx-2 rounded-sm">{change.value}</pre>
                    </div>
                  {/if}
                {/each}
              </div>
            {/if}
          </div>
        {/if}
      </div>
    </div>
  </div>

  <form method="dialog" class="modal-backdrop">
    <button onclick={onClose}>close</button>
  </form>
</dialog>

<ConfirmModal
  isOpen={showRestoreConfirm}
  title="Restore This Version?"
  message={selectedVersion
    ? `Restore the version from ${formatDate(selectedVersion.history_created_at)}? This will replace the current chapter content. The current version will be saved in history.`
    : ""}
  confirmText="Restore"
  cancelText="Cancel"
  confirmClass="btn-primary"
  onConfirm={confirmRestore}
  onCancel={() => {
    showRestoreConfirm = false;
  }}
/>
