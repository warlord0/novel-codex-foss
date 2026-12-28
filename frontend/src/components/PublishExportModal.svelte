<script lang="ts">
  import { SvelteMap } from "svelte/reactivity";
  import { showNotification } from "../js/utils/notifications.ts";
  import { exportForPublishing } from "../js/api/exports.ts";
  import { editionsAPI } from "../js/api/editions.ts";
  import type { PublishBookStatus } from "../types/index.js";
  import BookLoader from "./BookLoader.svelte";

  const {
    isOpen = false,
    onClose,
  }: {
    isOpen?: boolean;
    onClose: () => void;
  } = $props();

  let dialog: HTMLDialogElement;
  let isExporting = $state(false);
  let outputDir = $state("");

  let statuses = $state.raw<PublishBookStatus[]>([]);
  let isLoadingStatus = $state(false);
  // 'bump' | 'skip' per book_id -- only meaningful for books with
  // has_unreleased_changes; defaults to 'bump' since opening this modal
  // usually means "I want to publish what's changed."
  const decisions = new SvelteMap<number, "bump" | "skip">();

  $effect(() => {
    if (dialog) {
      if (isOpen) {
        dialog.showModal();
        void loadStatus();
      } else {
        dialog.close();
      }
    }
  });

  async function loadStatus() {
    isLoadingStatus = true;
    try {
      [statuses, outputDir] = await Promise.all([
        editionsAPI.getPublishExportStatus(),
        editionsAPI.getPublishExportDir(),
      ]);
      decisions.clear();
      for (const status of statuses) {
        if (status.has_unreleased_changes) {
          decisions.set(status.book_id, "bump");
        }
      }
    } catch (error) {
      console.error("Failed to load publish export status:", error);
      showNotification("Failed to load book status", "error");
    } finally {
      isLoadingStatus = false;
    }
  }

  function setDecision(bookId: number, decision: "bump" | "skip") {
    decisions.set(bookId, decision);
  }

  function nextEditionLabel(status: PublishBookStatus): string {
    return status.latest_edition_number === null
      ? "Edition 1"
      : `Edition ${status.latest_edition_number + 1}`;
  }

  async function handleExport() {
    isExporting = true;
    try {
      const toBump = statuses.filter((s) => decisions.get(s.book_id) === "bump");
      for (const status of toBump) {
        await editionsAPI.create(status.book_id);
      }

      const result = await exportForPublishing();

      if (result.errors.length > 0) {
        showNotification(
          `Exported ${result.books_exported} books with ${result.errors.length} errors`,
          "warning"
        );
        console.warn("Export errors:", result.errors);
      } else {
        showNotification(result.message, "success");
      }
      onClose();
    } catch (error) {
      console.error("Error running publish export:", error);
      const message = error instanceof Error ? error.message : "Publish export failed";
      showNotification(message, "error");
    } finally {
      isExporting = false;
    }
  }
</script>

<dialog bind:this={dialog} class="modal" onclose={onClose}>
  <div class="modal-box max-w-2xl">
    <h3 class="font-bold text-lg mb-4">Publish export</h3>

    <p class="text-sm text-base-content/70 mb-4">
      Writes every book marked for publishing, and belonging to a series, to the server's publish
      folder: metadata, synopsis, cover and EPUB. Only published editions are exported, never
      unreleased drafts.
    </p>

    {#if isLoadingStatus}
      <div class="flex items-center justify-center py-6">
        <BookLoader size={32} />
      </div>
    {:else if statuses.length === 0}
      <p class="text-sm text-base-content/60 mb-4">
        No books are currently eligible for publish export.
      </p>
    {:else}
      <div
        class="divide-y divide-base-300 border border-base-300 rounded-lg mb-4 max-h-64 overflow-y-auto"
      >
        {#each statuses as status (status.book_id)}
          <div class="p-3">
            <div class="flex items-center justify-between gap-3">
              <div class="min-w-0">
                <div class="text-sm font-medium truncate">{status.book_title}</div>
                <div class="text-xs text-base-content/60">{status.series_title}</div>
              </div>

              {#if !status.has_unreleased_changes}
                <span class="badge badge-success badge-outline shrink-0">
                  Edition {status.latest_edition_number} — up to date
                </span>
              {/if}
            </div>

            {#if status.has_unreleased_changes}
              <div class="mt-2 flex items-center justify-between gap-3 flex-wrap">
                <span class="text-xs text-base-content/60">
                  {#if status.latest_edition_number === null}
                    Never published — {status.chapters_changed_count} chapter{status.chapters_changed_count !==
                    1
                      ? "s"
                      : ""}
                  {:else}
                    {status.chapters_changed_count} chapter{status.chapters_changed_count !== 1
                      ? "s"
                      : ""} changed since Edition {status.latest_edition_number}
                  {/if}
                </span>
                <div class="join">
                  <button
                    type="button"
                    class={[
                      "btn btn-xs join-item",
                      { "btn-primary": decisions.get(status.book_id) === "bump" },
                    ]}
                    onclick={() => setDecision(status.book_id, "bump")}
                    disabled={isExporting}
                  >
                    Bump to {nextEditionLabel(status)}
                  </button>
                  <button
                    type="button"
                    class={[
                      "btn btn-xs join-item",
                      { "btn-active": decisions.get(status.book_id) === "skip" },
                    ]}
                    onclick={() => setDecision(status.book_id, "skip")}
                    disabled={isExporting}
                  >
                    {status.latest_edition_number === null
                      ? "Exclude this run"
                      : "Skip (export as-is)"}
                  </button>
                </div>
              </div>
            {/if}
          </div>
        {/each}
      </div>
    {/if}

    <label class="flex flex-col gap-1">
      <span class="text-sm">Output folder</span>
      <input type="text" class="input input-bordered w-full" value={outputDir} readonly />
      <span class="text-xs text-base-content/60">
        Set on the server by <code>PUBLISH_DIR</code>.
      </span>
    </label>

    <div class="modal-action">
      <button type="button" class="btn" onclick={onClose} disabled={isExporting}>Cancel</button>
      <button
        type="button"
        class="btn btn-primary"
        onclick={handleExport}
        disabled={isExporting || isLoadingStatus}
      >
        {#if isExporting}
          <BookLoader size={28} />
          Exporting...
        {:else}
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12"
            />
          </svg>
          Export
        {/if}
      </button>
    </div>
  </div>
  <form method="dialog" class="modal-backdrop">
    <button onclick={onClose}>close</button>
  </form>
</dialog>
