<script lang="ts">
  import { onMount } from "svelte";
  import { editionsAPI } from "../js/api/editions.ts";
  import { exportBookEditionAsEpub } from "../js/api/books.ts";
  import { showNotification } from "../js/utils/notifications.ts";
  import type { Edition, EditionDiff } from "../types/index.js";
  import ConfirmModal from "./ConfirmModal.svelte";
  import BookLoader from "./BookLoader.svelte";

  const {
    bookId,
    bookTitle,
    onClose,
  }: {
    bookId: number;
    bookTitle: string;
    onClose: () => void;
  } = $props();

  let editions = $state.raw<Edition[]>([]);
  let diff = $state<EditionDiff | null>(null);
  let isLoading = $state(true);
  let isPublishing = $state(false);
  let isExportingEditionId = $state<number | null>(null);
  let showPublishConfirm = $state(false);
  let newLabel = $state("");
  let newNotes = $state("");

  onMount(async () => {
    await loadAll();
  });

  async function loadAll() {
    isLoading = true;
    try {
      const [editionsResult, diffResult] = await Promise.all([
        editionsAPI.getByBook(bookId),
        editionsAPI.getDiff(bookId),
      ]);
      editions = editionsResult;
      diff = diffResult;
    } catch (error) {
      console.error("Failed to load editions:", error);
      showNotification("Failed to load editions", "error");
    } finally {
      isLoading = false;
    }
  }

  function formatDate(dateString: string): string {
    return (
      new Date(dateString).toLocaleDateString() + " " + new Date(dateString).toLocaleTimeString()
    );
  }

  function hasAnyChange(d: EditionDiff): boolean {
    return (
      d.chapters_added.length > 0 ||
      d.chapters_removed.length > 0 ||
      d.chapters_changed.length > 0 ||
      d.acts_changed
    );
  }

  function handlePublishClick() {
    showPublishConfirm = true;
  }

  async function confirmPublish() {
    showPublishConfirm = false;
    isPublishing = true;
    try {
      await editionsAPI.create(bookId, {
        label: newLabel.trim() || undefined,
        notes: newNotes.trim() || undefined,
      });
      newLabel = "";
      newNotes = "";
      showNotification("Edition published", "success");
      await loadAll();
    } catch (error) {
      console.error("Failed to publish edition:", error);
      const message = error instanceof Error ? error.message : "Failed to publish edition";
      showNotification(message, "error");
    } finally {
      isPublishing = false;
    }
  }

  async function handleExportEdition(edition: Edition) {
    isExportingEditionId = edition.id;
    try {
      await exportBookEditionAsEpub(bookId, edition.id, edition.edition_number, bookTitle);
      showNotification("Edition EPUB exported", "success");
    } catch (error) {
      console.error("Failed to export edition:", error);
      const message = error instanceof Error ? error.message : "Failed to export edition";
      showNotification(message, "error");
    } finally {
      isExportingEditionId = null;
    }
  }
</script>

<dialog class="modal modal-open">
  <div
    class="modal-box flex flex-col p-0 fixed inset-0 w-full h-full min-h-screen max-w-none rounded-none md:relative md:inset-auto md:w-11/12 md:max-w-3xl md:h-[85vh] md:min-h-0 md:rounded-box"
    style="margin: 0;"
  >
    <!-- Header -->
    <div class="flex items-center justify-between p-4 border-b border-base-300">
      <div>
        <h3 class="font-bold text-lg">Editions</h3>
        <p class="text-sm text-base-content/70">{bookTitle}</p>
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

    <div class="flex-1 overflow-y-auto p-4 space-y-6">
      {#if isLoading}
        <div class="flex items-center justify-center py-8">
          <BookLoader size={40} />
        </div>
      {:else}
        <!-- Publish New Edition -->
        <div class="bg-base-200 rounded-lg p-4">
          <h4 class="font-semibold text-sm mb-2">
            {editions.length === 0 ? "Publish First Edition" : "Publish New Edition"}
          </h4>

          {#if diff}
            {#if !hasAnyChange(diff)}
              <p class="text-sm text-base-content/60 mb-3">No changes since the latest edition.</p>
            {:else}
              <ul class="text-sm space-y-1 mb-3">
                {#if diff.chapters_added.length > 0}
                  <li>
                    + {diff.chapters_added.length} chapter{diff.chapters_added.length !== 1
                      ? "s"
                      : ""} added
                  </li>
                {/if}
                {#if diff.chapters_removed.length > 0}
                  <li>
                    − {diff.chapters_removed.length} chapter{diff.chapters_removed.length !== 1
                      ? "s"
                      : ""} removed
                  </li>
                {/if}
                {#if diff.chapters_changed.length > 0}
                  <li>
                    ~ {diff.chapters_changed.length} chapter{diff.chapters_changed.length !== 1
                      ? "s"
                      : ""} changed
                  </li>
                {/if}
                {#if diff.acts_changed}
                  <li>Act structure changed</li>
                {/if}
                <li class="text-base-content/60">
                  Net word count: {diff.word_count_delta >= 0
                    ? "+"
                    : ""}{diff.word_count_delta.toLocaleString()}
                </li>
              </ul>
            {/if}
          {/if}

          <div class="form-control mb-2">
            <input
              type="text"
              bind:value={newLabel}
              placeholder="Label (optional, e.g. 'Second Edition')"
              class="input input-bordered input-sm w-full"
              disabled={isPublishing}
            />
          </div>
          <div class="form-control mb-3">
            <textarea
              bind:value={newNotes}
              placeholder="Notes (optional)"
              class="textarea textarea-bordered textarea-sm w-full"
              rows="2"
              disabled={isPublishing}
            ></textarea>
          </div>

          <button
            class="btn btn-sm btn-primary"
            onclick={handlePublishClick}
            disabled={isPublishing}
          >
            {#if isPublishing}
              <BookLoader size={20} />
            {/if}
            Publish {editions.length === 0
              ? "Edition 1"
              : `Edition ${(editions[0]?.edition_number ?? 0) + 1}`}
          </button>
        </div>

        <!-- Past Editions -->
        <div>
          <h4 class="font-semibold text-sm mb-2">Published Editions</h4>
          {#if editions.length === 0}
            <p class="text-sm text-base-content/60">No editions published yet.</p>
          {:else}
            <div class="divide-y divide-base-300 border border-base-300 rounded-lg">
              {#each editions as edition (edition.id)}
                <div class="flex items-center justify-between gap-3 p-3">
                  <div class="min-w-0">
                    <div class="text-sm font-medium">
                      Edition {edition.edition_number}
                      {#if edition.label}<span class="text-base-content/60">— {edition.label}</span
                        >{/if}
                    </div>
                    <div class="text-xs text-base-content/60 mt-0.5">
                      {formatDate(edition.created_at)}
                    </div>
                    {#if edition.notes}
                      <div class="text-xs text-base-content/50 mt-1">{edition.notes}</div>
                    {/if}
                  </div>
                  <button
                    class="btn btn-xs shrink-0"
                    onclick={() => handleExportEdition(edition)}
                    disabled={isExportingEditionId === edition.id}
                  >
                    {#if isExportingEditionId === edition.id}
                      <BookLoader size={16} />
                    {:else}
                      Export EPUB
                    {/if}
                  </button>
                </div>
              {/each}
            </div>
          {/if}
        </div>
      {/if}
    </div>
  </div>

  <form method="dialog" class="modal-backdrop">
    <button onclick={onClose}>close</button>
  </form>
</dialog>

<ConfirmModal
  isOpen={showPublishConfirm}
  title="Publish New Edition?"
  message={diff && !hasAnyChange(diff)
    ? "There are no changes since the latest edition. Publish anyway?"
    : "This locks in the current chapters and acts as a new, permanent edition. Past editions always stay exportable exactly as they were. The synopsis and dedication are never locked in -- they always show the current, live text on every export."}
  confirmText="Publish"
  cancelText="Cancel"
  confirmClass="btn-primary"
  onConfirm={confirmPublish}
  onCancel={() => {
    showPublishConfirm = false;
  }}
/>
