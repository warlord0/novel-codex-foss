<script lang="ts">
  import type { ImportConflict, ConflictResolution, ResolvedConflict } from "../types";

  const {
    isOpen = false,
    conflicts = [],
    onResolve,
    onCancel,
  }: {
    isOpen?: boolean;
    conflicts?: ImportConflict[];
    onResolve: (resolved: ResolvedConflict[]) => void;
    onCancel: () => void;
  } = $props();

  let dialog: HTMLDialogElement;

  // Writable derived: re-seeds whenever a new batch of conflicts arrives
  // (identical-content files default to skip); user choices reassign it
  let resolutions: Record<number, ConflictResolution> = $derived.by(() => {
    const initial: Record<number, ConflictResolution> = {};
    conflicts.forEach((conflict, i) => {
      if (conflict.identicalContent) {
        initial[i] = "skip";
      }
    });
    return initial;
  });

  $effect(() => {
    if (dialog) {
      if (isOpen) {
        dialog.showModal();
      } else {
        if (dialog.open) dialog.close();
      }
    }
  });

  const resolvedCount = $derived(Object.keys(resolutions).length);
  const allResolved = $derived(conflicts.length > 0 && resolvedCount === conflicts.length);
  const overwriteCount = $derived(
    Object.values(resolutions).filter((r) => r === "overwrite").length
  );
  const skipCount = $derived(Object.values(resolutions).filter((r) => r === "skip").length);
  const createCount = $derived(Object.values(resolutions).filter((r) => r === "create_new").length);

  function setResolution(index: number, resolution: ConflictResolution) {
    resolutions = { ...resolutions, [index]: resolution };
  }

  function applyToAll(resolution: ConflictResolution) {
    const updated: Record<number, ConflictResolution> = {};
    conflicts.forEach((_, i) => {
      updated[i] = resolution;
    });
    resolutions = updated;
  }

  function handleConfirm() {
    const resolved: ResolvedConflict[] = conflicts.map((conflict, i) => ({
      conflict,
      resolution: resolutions[i] || "create_new",
    }));
    onResolve(resolved);
  }

  function handleCancel() {
    onCancel();
  }

  function conflictLabel(conflict: ImportConflict): string {
    return conflict.conflictType === "sequence"
      ? `Sequence #${conflict.existingChapterSequence} match`
      : "Title match";
  }
</script>

<dialog bind:this={dialog} class="modal" onclose={handleCancel}>
  <div class="modal-box max-w-3xl w-full flex flex-col max-h-[90vh]">
    <!-- Header -->
    <div class="flex items-start justify-between mb-4">
      <div>
        <h3 class="font-bold text-lg">Import Conflicts</h3>
        <p class="text-sm text-base-content/60 mt-0.5">
          {conflicts.length} file{conflicts.length !== 1 ? "s" : ""} conflict with existing chapters.
          Choose how to resolve each.
        </p>
      </div>
      <button class="btn btn-sm btn-ghost btn-circle ml-4 shrink-0" onclick={handleCancel}>✕</button
      >
    </div>

    <!-- Bulk actions -->
    <div class="flex items-center gap-2 mb-3 flex-wrap">
      <span class="text-xs font-medium text-base-content/70">Apply to all:</span>
      <button class="btn btn-xs btn-error btn-outline" onclick={() => applyToAll("overwrite")}
        >Overwrite</button
      >
      <button class="btn btn-xs btn-warning btn-outline" onclick={() => applyToAll("skip")}
        >Skip</button
      >
      <button class="btn btn-xs btn-success btn-outline" onclick={() => applyToAll("create_new")}
        >Create New</button
      >
    </div>

    <!-- Conflict list -->
    <div class="flex-1 overflow-y-auto space-y-2 pr-1">
      {#each conflicts as conflict, i (conflict.filename)}
        {@const resolution = resolutions[i]}
        <div
          class={[
            "border rounded-lg p-3 bg-base-200 transition-colors",
            {
              "border-error": resolution === "overwrite",
              "border-warning": resolution === "skip",
              "border-success": resolution === "create_new",
              "border-base-300": !resolution,
              "opacity-60": resolution === "skip",
            },
          ]}
        >
          <div class="flex gap-3 items-start">
            <!-- Sequence badge -->
            <div
              class="shrink-0 w-9 h-9 rounded-lg bg-base-300 flex items-center justify-center mt-0.5"
            >
              <span class="text-xs font-bold text-base-content/60">
                {conflict.sequence !== null ? `#${conflict.sequence}` : "?"}
              </span>
            </div>

            <div class="flex-1 min-w-0">
              <!-- File name + word count -->
              <div class="flex items-baseline gap-2 flex-wrap mb-1">
                <span class="font-semibold text-sm truncate">{conflict.title}</span>
                <span class="text-xs text-base-content/40 shrink-0">{conflict.filename}</span>
              </div>
              <div class="text-xs text-base-content/50 mb-2">
                {conflict.wordCount.toLocaleString()} words
                {#if conflict.sequence !== null}&middot; Seq #{conflict.sequence}{/if}
              </div>

              <!-- Conflict info -->
              <div class="flex items-center gap-1.5 flex-wrap mb-3">
                <span class="badge badge-sm badge-ghost">{conflictLabel(conflict)}</span>
                <span class="text-xs text-base-content/50"
                  >→ "{conflict.existingChapterTitle}" (#{conflict.existingChapterSequence})</span
                >
                {#if conflict.identicalContent}
                  <span class="badge badge-sm badge-success badge-outline">Identical content</span>
                {/if}
              </div>

              <!-- Action buttons -->
              <div class="join">
                <button
                  class={[
                    "join-item btn btn-xs",
                    {
                      "btn-error": resolution === "overwrite",
                      "btn-outline": resolution !== "overwrite",
                    },
                  ]}
                  onclick={() => setResolution(i, "overwrite")}
                  title="Replace existing chapter content with this file">Overwrite</button
                >
                <button
                  class={[
                    "join-item btn btn-xs",
                    { "btn-warning": resolution === "skip", "btn-outline": resolution !== "skip" },
                  ]}
                  onclick={() => setResolution(i, "skip")}
                  title="Skip this file, keep existing chapter">Skip</button
                >
                <button
                  class={[
                    "join-item btn btn-xs",
                    {
                      "btn-success": resolution === "create_new",
                      "btn-outline": resolution !== "create_new",
                    },
                  ]}
                  onclick={() => setResolution(i, "create_new")}
                  title="Add as a new chapter with the next available sequence number"
                  >Create New</button
                >
              </div>
            </div>
          </div>
        </div>
      {/each}
    </div>

    <!-- Footer -->
    <div class="mt-4 pt-4 border-t border-base-300">
      <!-- Summary badges -->
      <div class="flex gap-2 flex-wrap mb-4 text-xs">
        {#if overwriteCount > 0}
          <span class="badge badge-error">{overwriteCount} overwrite</span>
        {/if}
        {#if createCount > 0}
          <span class="badge badge-success">{createCount} create new</span>
        {/if}
        {#if skipCount > 0}
          <span class="badge badge-ghost">{skipCount} skip</span>
        {/if}
        {#if resolvedCount < conflicts.length}
          <span class="text-base-content/40 italic">
            {conflicts.length - resolvedCount} unresolved
          </span>
        {/if}
      </div>

      <div class="flex justify-end gap-2">
        <button class="btn btn-ghost btn-sm" onclick={handleCancel}>Cancel</button>
        <button class="btn btn-primary btn-sm" disabled={!allResolved} onclick={handleConfirm}>
          Apply Resolutions
        </button>
      </div>
    </div>
  </div>

  <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
  <form method="dialog" class="modal-backdrop" onkeydown={() => {}}>
    <button onclick={handleCancel}>close</button>
  </form>
</dialog>
