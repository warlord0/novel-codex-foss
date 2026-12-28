<script lang="ts">
  import { getBooks } from "../js/api/books.ts";
  import { getChapters } from "../js/api/chapters.ts";
  import {
    createTemporalMarker,
    deleteTemporalMarker,
    updateTemporalMarker,
  } from "../js/api/temporal-markers.ts";
  import type { Book, ChapterSummary, ChapterTemporalMarker, TemporalMarkerInput } from "../types";
  import BookLoader from "./BookLoader.svelte";

  type Mode = "after" | "before" | "during" | "day" | "after_previous";

  const {
    isOpen = false,
    projectId,
    chapterId,
    chapterLabel,
    bookId,
    marker = null,
    onSaved,
    onClose,
  }: {
    isOpen?: boolean;
    projectId: number;
    chapterId: number;
    chapterLabel: string; // e.g. "War Torn · Ch 4 — The Drop"
    bookId: number;
    marker?: ChapterTemporalMarker | null;
    onSaved: () => void;
    onClose: () => void;
  } = $props();

  const UNITS = [
    { value: "DAYS", label: "days" },
    { value: "WEEKS", label: "weeks" },
    { value: "MONTHS", label: "months" },
    { value: "YEARS", label: "years" },
  ];

  let dialog: HTMLDialogElement;

  $effect(() => {
    if (dialog) {
      if (isOpen) {
        dialog.showModal();
      } else {
        dialog.close();
      }
    }
  });

  // ── Form state, initialised from the existing marker when the modal opens ───

  let mode = $state<Mode>("after");
  let dayNumber = $state(0);
  let offsetValue = $state(1);
  let offsetUnit = $state("DAYS");
  let targetBookId = $state<number | null>(null);
  let targetChapterId = $state<number | null>(null);
  let durationValue = $state<number | null>(null);
  let durationUnit = $state("DAYS");
  let notes = $state("");
  let eventAnchoredWarning = $state(false);
  let saving = $state(false);
  let saveError = $state<string | null>(null);

  let books = $state.raw<Book[]>([]);
  let targetChapters = $state.raw<ChapterSummary[]>([]);

  // A chapter-level unit for display; sub-day AI durations collapse to "same day"
  function initDuration(value: number | null, unit: string | null) {
    if (value !== null && unit !== null && unit !== "HOURS" && unit !== "MINUTES") {
      durationValue = value;
      durationUnit = unit;
    } else {
      durationValue = null;
      durationUnit = "DAYS";
    }
  }

  function initFromMarker() {
    saveError = null;
    eventAnchoredWarning = false;
    notes = marker?.notes ?? "";
    initDuration(marker?.chapter_duration_value ?? null, marker?.chapter_duration_unit ?? null);

    if (!marker) {
      mode = "after";
      offsetValue = 1;
      offsetUnit = "DAYS";
      targetBookId = bookId;
      targetChapterId = null;
      return;
    }

    const targetsChapter = marker.relation_target_chapter_id !== null;
    if (marker.relation_type === "ABSOLUTE") {
      mode = "day";
      dayNumber = marker.duration_value ?? 0;
    } else if (marker.relation_type === "AFTER_PREVIOUS") {
      mode = "after_previous";
      offsetValue = marker.duration_value ?? 0;
      offsetUnit = marker.duration_unit ?? "DAYS";
    } else if (marker.relation_type === "AFTER_CHAPTER" && targetsChapter) {
      mode = "after";
      offsetValue = marker.duration_value ?? 0;
      offsetUnit = marker.duration_unit ?? "DAYS";
      targetChapterId = marker.relation_target_chapter_id;
    } else if (marker.relation_type === "FLASHBACK" && targetsChapter) {
      mode = "before";
      offsetValue = marker.duration_value ?? 0;
      offsetUnit = marker.duration_unit ?? "DAYS";
      targetChapterId = marker.relation_target_chapter_id;
    } else if (marker.relation_type === "CONCURRENT" && targetsChapter) {
      mode = "during";
      targetChapterId = marker.relation_target_chapter_id;
    } else {
      // Event-anchored (AI extraction) — re-anchor as an absolute day on save
      mode = "day";
      dayNumber = marker.calculated_start_day ?? 0;
      eventAnchoredWarning = true;
    }
  }

  async function loadPicker() {
    books = (await getBooks({ project_id: projectId })).sort((a, b) => a.id - b.id);
    // Resolve the target chapter's book so the picker opens on the right one
    if (targetChapterId !== null) {
      for (const book of books) {
        const chapters = await getChapters({ book_id: book.id });
        if (chapters.some((c) => c.id === targetChapterId)) {
          targetBookId = book.id;
          targetChapters = chapters;
          return;
        }
      }
    }
    targetBookId = targetBookId ?? bookId;
    targetChapters = await getChapters({ book_id: targetBookId });
  }

  $effect(() => {
    if (isOpen) {
      initFromMarker();
      void loadPicker();
    }
  });

  async function handleBookChange() {
    targetChapterId = null;
    targetChapters = targetBookId === null ? [] : await getChapters({ book_id: targetBookId });
  }

  const needsTarget = $derived(mode === "after" || mode === "before" || mode === "during");
  const canSave = $derived(!needsTarget || targetChapterId !== null);

  function summary(): string {
    const target = targetChapters.find((c) => c.id === targetChapterId);
    const book = books.find((b) => b.id === targetBookId);
    const targetName = target ? `${book ? book.title + " " : ""}ch ${target.sequence}` : "?";
    const offset = `${offsetValue} ${offsetUnit.toLowerCase()}`;
    const duration =
      durationValue !== null ? `; lasts ${durationValue} ${durationUnit.toLowerCase()}` : "";
    if (mode === "day") return `Starts on day ${dayNumber}${duration}`;
    if (mode === "after_previous") return `Starts ${offset} after the previous chapter${duration}`;
    if (mode === "after") return `Starts ${offset} after ${targetName}${duration}`;
    if (mode === "before") return `Starts ${offset} before ${targetName}${duration}`;
    return `During ${targetName}${duration}`;
  }

  function buildInput(): TemporalMarkerInput {
    const base: Omit<TemporalMarkerInput, "relation_type"> = {
      source: "user",
      temporal_relation: summary(),
      notes: notes.trim() || null,
      chapter_duration_value: durationValue,
      chapter_duration_unit: durationValue !== null ? durationUnit : null,
      clear_relation_target: !needsTarget,
    };
    if (mode === "day") {
      return {
        ...base,
        relation_type: "ABSOLUTE",
        duration_value: dayNumber,
        duration_unit: "DAYS",
      };
    }
    if (mode === "after_previous") {
      return {
        ...base,
        relation_type: "AFTER_PREVIOUS",
        duration_value: offsetValue,
        duration_unit: offsetUnit,
      };
    }
    const relationType =
      mode === "after" ? "AFTER_CHAPTER" : mode === "before" ? "FLASHBACK" : "CONCURRENT";
    return {
      ...base,
      relation_type: relationType,
      relation_target_chapter_id: targetChapterId,
      duration_value: mode === "during" ? null : offsetValue,
      duration_unit: mode === "during" ? null : offsetUnit,
    };
  }

  async function handleSave() {
    saving = true;
    saveError = null;
    try {
      const input = buildInput();
      if (marker) {
        await updateTemporalMarker(marker.id, input);
      } else {
        await createTemporalMarker(chapterId, input);
      }
      onSaved();
    } catch (err) {
      saveError = err instanceof Error ? err.message : "Failed to save timespan";
    } finally {
      saving = false;
    }
  }

  async function handleDelete() {
    if (!marker) return;
    saving = true;
    saveError = null;
    try {
      await deleteTemporalMarker(marker.id);
      onSaved();
    } catch (err) {
      saveError = err instanceof Error ? err.message : "Failed to remove timespan";
    } finally {
      saving = false;
    }
  }
</script>

<dialog bind:this={dialog} class="modal" onclose={onClose}>
  <div class="modal-box max-w-lg">
    <h3 class="font-bold text-lg mb-1">Timespan</h3>
    <p class="text-sm text-base-content/60 mb-4">{chapterLabel}</p>

    {#if eventAnchoredWarning}
      <div class="alert alert-warning text-sm mb-3 py-2">
        This chapter is currently anchored to a named event (from the AI extraction). Saving will
        re-anchor it using your choice below.
      </div>
    {/if}

    <!-- When does it start? -->
    <fieldset class="mb-4">
      <legend class="text-sm font-semibold mb-2">When does this chapter start?</legend>

      {#snippet offsetInputs()}
        <input
          type="number"
          class="input input-sm input-bordered w-20"
          min="0"
          bind:value={offsetValue}
        />
        <select class="select select-sm select-bordered" bind:value={offsetUnit}>
          {#each UNITS as unit (unit.value)}
            <option value={unit.value}>{unit.label}</option>
          {/each}
        </select>
      {/snippet}

      {#snippet referencePicker()}
        <div class="flex items-center gap-2 flex-wrap">
          <select
            class="select select-sm select-bordered max-w-40"
            bind:value={targetBookId}
            onchange={handleBookChange}
          >
            {#each books as book (book.id)}
              <option value={book.id}>{book.title}</option>
            {/each}
          </select>
          <select
            class="select select-sm select-bordered flex-1 min-w-40"
            bind:value={targetChapterId}
          >
            <option value={null} disabled>Pick a chapter…</option>
            {#each targetChapters.filter((c) => c.id !== chapterId) as chapter (chapter.id)}
              <option value={chapter.id}>Ch {chapter.sequence} — {chapter.title}</option>
            {/each}
          </select>
        </div>
      {/snippet}

      <div class="join join-vertical sm:join-horizontal flex-wrap mb-3">
        <button
          type="button"
          class={["join-item btn btn-sm", mode === "before" ? "btn-primary" : "btn-outline"]}
          onclick={() => (mode = "before")}
        >
          BEFORE
        </button>
        <button
          type="button"
          class={["join-item btn btn-sm", mode === "during" ? "btn-primary" : "btn-outline"]}
          onclick={() => (mode = "during")}
        >
          DURING
        </button>
        <button
          type="button"
          class={[
            "join-item btn btn-sm",
            mode === "after_previous" ? "btn-primary" : "btn-outline",
          ]}
          onclick={() => (mode = "after_previous")}
        >
          FOLLOWING
        </button>
        <button
          type="button"
          class={["join-item btn btn-sm", mode === "after" ? "btn-primary" : "btn-outline"]}
          onclick={() => (mode = "after")}
        >
          AFTER
        </button>
        <button
          type="button"
          class={["join-item btn btn-sm", mode === "day" ? "btn-primary" : "btn-outline"]}
          onclick={() => (mode = "day")}
        >
          ABSOLUTE
        </button>
      </div>

      <div class="bg-base-200/50 rounded-box p-3 space-y-2 text-sm">
        {#if mode === "before"}
          <p class="text-base-content/60">
            A flashback — happens before a specific chapter or event starts.
          </p>
          {@render referencePicker()}
          <div class="flex items-center gap-2 flex-wrap">
            <span>How long before:</span>
            {@render offsetInputs()}
          </div>
        {:else if mode === "during"}
          <p class="text-base-content/60">
            Starts the same day as a specific chapter or event begins.
          </p>
          {@render referencePicker()}
        {:else if mode === "after_previous"}
          <p class="text-base-content/60">
            Right after the previous chapter in this book — optionally with a gap.
          </p>
          <div class="flex items-center gap-2 flex-wrap">
            <span>Starts</span>
            {@render offsetInputs()}
            <span>after the <span class="font-medium">previous chapter</span> ends</span>
          </div>
        {:else if mode === "after"}
          <p class="text-base-content/60">After a specific chapter or event ends, with a gap.</p>
          {@render referencePicker()}
          <div class="flex items-center gap-2 flex-wrap">
            <span>Gap:</span>
            {@render offsetInputs()}
          </div>
        {:else if mode === "day"}
          <p class="text-base-content/60">Pin this chapter to a specific day number.</p>
          <div class="flex items-center gap-2 flex-wrap">
            <span>On day</span>
            <input
              type="number"
              class="input input-sm input-bordered w-24"
              bind:value={dayNumber}
            />
            <span class="text-base-content/50">(epoch — day 0 is the series anchor)</span>
          </div>
        {/if}
      </div>
    </fieldset>

    <!-- How long does it last? -->
    <fieldset class="mb-4">
      <legend class="text-sm font-semibold mb-2">How long does it last?</legend>
      <div class="flex items-center gap-2 text-sm">
        <input
          type="number"
          class="input input-sm input-bordered w-20"
          min="0"
          placeholder="—"
          bind:value={durationValue}
        />
        <select class="select select-sm select-bordered" bind:value={durationUnit}>
          {#each UNITS as unit (unit.value)}
            <option value={unit.value}>{unit.label}</option>
          {/each}
        </select>
        <span class="text-base-content/50">leave blank for “within the same day”</span>
      </div>
    </fieldset>

    <label class="block mb-4">
      <span class="text-sm font-semibold">Notes (optional)</span>
      <textarea
        class="textarea textarea-bordered textarea-sm w-full mt-1"
        rows="2"
        placeholder="e.g. training montage — must be long enough to be credible"
        bind:value={notes}
      ></textarea>
    </label>

    <div class="bg-base-200 rounded-box px-3 py-2 text-sm mb-4">
      {summary()}
    </div>

    {#if saveError}
      <div class="alert alert-error text-sm py-2 mb-3">{saveError}</div>
    {/if}

    <div class="modal-action justify-between">
      <div>
        {#if marker}
          <button class="btn btn-sm btn-ghost text-error" onclick={handleDelete} disabled={saving}>
            Remove timespan
          </button>
        {/if}
      </div>
      <div class="flex gap-2">
        <button class="btn btn-sm" onclick={onClose} disabled={saving}>Cancel</button>
        <button class="btn btn-sm btn-primary" onclick={handleSave} disabled={saving || !canSave}>
          {#if saving}<BookLoader size={20} />{/if}
          Save
        </button>
      </div>
    </div>
  </div>
  <form method="dialog" class="modal-backdrop">
    <button onclick={onClose}>close</button>
  </form>
</dialog>
