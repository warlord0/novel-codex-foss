<script lang="ts">
  import { showNotification } from "../js/utils/notifications.ts";
  import type { Series, Project } from "../types/index.js";
  import { createSeries, updateSeries, uploadSeriesCover, deleteSeries } from "../js/api/series.ts";
  import { APIError } from "../js/api/client.ts";
  import { getProjects } from "../js/api/projects.ts";
  import ConfirmModal from "./ConfirmModal.svelte";
  import CONFIG from "../js/config.ts";

  const {
    isOpen = false,
    series = null,
    defaultProjectId = null,
    onSave,
    onClose,
  }: {
    isOpen?: boolean;
    series?: Series | null;
    defaultProjectId?: number | null;
    onSave: () => void;
    onClose: () => void;
  } = $props();

  let dialog: HTMLDialogElement;
  let form: HTMLFormElement;

  // Writable deriveds: reset whenever the `series` prop changes; user edits
  // (bind:value) reassign them freely in the meantime
  let title = $derived(series?.title ?? "");
  let description = $derived(series?.description ?? "");
  let genres = $derived(series?.genres ?? "");

  let projects = $state.raw<Project[]>([]);
  let selectedProjectId = $state<number | null>(null);

  let isConfirmOpen = $state(false);

  let fileInput: HTMLInputElement;
  let pendingCoverFile = $state<File | null>(null);
  let previewUrl = $state<string | null>(null);
  let isDragging = $state(false);

  const coverImageUrl = $derived(
    previewUrl
      ? previewUrl
      : series?.cover_image
        ? `${CONFIG.API_BASE_URL.replace("/api/v1", "")}/${series.cover_image}`
        : null
  );

  // Intentional effect: dialog open/close sync plus create-mode reset
  // (a reopened create form must not keep a cancelled draft; the `series`
  // prop doesn't change in that flow so the deriveds above can't reset it)
  $effect(() => {
    if (dialog) {
      if (isOpen) {
        dialog.showModal();
        if (!series) {
          title = "";
          description = "";
          genres = "";
          selectedProjectId = defaultProjectId;
          pendingCoverFile = null;
          if (previewUrl) {
            URL.revokeObjectURL(previewUrl);
            previewUrl = null;
          }
          getProjects()
            .then((p) => {
              projects = p;
            })
            .catch(() => {});
        }
      } else {
        dialog.close();
      }
    }
  });

  function handleKeydown(e: KeyboardEvent) {
    if (e.key === "s" && (e.ctrlKey || e.metaKey) && isOpen) {
      e.preventDefault();
      handleSubmit();
    }
  }

  function close() {
    pendingCoverFile = null;
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      previewUrl = null;
    }
    isDragging = false;
    onClose();
  }

  const ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

  function handleFile(file: File) {
    if (!ALLOWED_IMAGE_TYPES.includes(file.type)) {
      showNotification("Please select a JPEG, PNG, or WebP image", "error");
      return;
    }
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    pendingCoverFile = file;
    previewUrl = URL.createObjectURL(file);
  }

  function handleDrop(event: DragEvent) {
    event.preventDefault();
    isDragging = false;
    const file = event.dataTransfer?.files[0];
    if (file) handleFile(file);
  }

  function handleDragOver(event: DragEvent) {
    event.preventDefault();
    isDragging = true;
  }

  function handleFileSelect(event: Event) {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (file) handleFile(file);
  }

  async function executeDelete() {
    if (!series) return;
    try {
      await deleteSeries(series.id);
      showNotification("Series deleted successfully", "success");
      onSave();
      close();
    } catch (error) {
      console.error("Error deleting series:", error);
      showNotification("Failed to delete series", "error");
    } finally {
      isConfirmOpen = false;
    }
  }

  async function handleSubmit() {
    if (!form.reportValidity()) return;

    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      showNotification("Series name cannot be empty", "error");
      return;
    }

    if (!series) {
      // Create mode
      try {
        const newSeries = await createSeries({
          title: trimmedTitle,
          project_id: selectedProjectId ?? undefined,
          description: description.trim() || null,
          genres: genres.trim() || null,
        });
        if (pendingCoverFile) {
          try {
            await uploadSeriesCover(newSeries.id, pendingCoverFile);
          } catch (coverError) {
            const msg = coverError instanceof APIError ? coverError.message : "Cover upload failed";
            showNotification(`Series created but cover not saved: ${msg}`, "warning");
          }
        }
        showNotification("Series created successfully", "success");
        onSave();
        close();
      } catch (error) {
        console.error("Error creating series:", error);
        showNotification("Failed to create series", "error");
      }
      return;
    }

    // Edit mode
    try {
      await updateSeries(series.id, {
        title: trimmedTitle,
        description: description.trim() || null,
        genres: genres.trim() || null,
      });

      if (pendingCoverFile) {
        try {
          await uploadSeriesCover(series.id, pendingCoverFile);
        } catch (coverError) {
          const msg = coverError instanceof APIError ? coverError.message : "Cover upload failed";
          showNotification(`Series saved but cover not uploaded: ${msg}`, "warning");
          return;
        }
      }

      showNotification("Series updated successfully", "success");
      onSave();
      close();
    } catch (error) {
      console.error("Error updating series:", error);
      showNotification("Failed to update series", "error");
    }
  }
</script>

<svelte:window onkeydown={handleKeydown} />

<ConfirmModal
  isOpen={isConfirmOpen}
  title="Delete Series"
  message={`Are you sure you want to delete "${series?.title}"? Books in this series will become standalone. This action cannot be undone.`}
  confirmText="Delete"
  confirmClass="btn-error"
  onConfirm={executeDelete}
  onCancel={() => {
    isConfirmOpen = false;
  }}
/>

<dialog bind:this={dialog} class="modal" onclose={close}>
  <div class="modal-box max-w-3xl">
    <h3 class="font-bold text-lg mb-4">{series ? "Edit Series" : "Create Series"}</h3>

    <form
      bind:this={form}
      onsubmit={(e) => {
        e.preventDefault();
        handleSubmit();
      }}
      class="space-y-4"
    >
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <!-- Left column -->
        <div class="space-y-4">
          <!-- Cover image -->
          <div class="form-control">
            <!-- svelte-ignore a11y_label_has_associated_control -->
            <label class="label"><span class="label-text">Cover Image</span></label>
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              class="hidden"
              bind:this={fileInput}
              onchange={handleFileSelect}
            />
            <div
              class={[
                "h-48 bg-base-200 rounded-lg flex items-center justify-center text-center p-4 relative overflow-hidden cursor-pointer border-2 border-dashed transition-colors",
                { "border-primary": isDragging, "border-transparent": !isDragging },
              ]}
              onclick={() => fileInput?.click()}
              ondrop={handleDrop}
              ondragover={handleDragOver}
              ondragleave={() => (isDragging = false)}
              role="button"
              tabindex="0"
              onkeydown={(e) => e.key === "Enter" && fileInput?.click()}
            >
              {#if coverImageUrl}
                <img
                  src={coverImageUrl}
                  alt={series?.title || "Series cover"}
                  class="w-full h-full object-cover rounded-lg"
                />
                <div
                  class="absolute inset-0 bg-black/0 hover:bg-black/50 transition-colors flex items-center justify-center opacity-0 hover:opacity-100"
                >
                  <p class="text-white text-sm font-medium">Drop image to change cover</p>
                </div>
              {:else}
                <div class="flex flex-col items-center justify-center h-full">
                  <svg
                    class="w-16 h-16 text-base-content/20"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l-1.586-1.586a2 2 0 00-2.828 0L6 14m6-6l.01.01"
                    />
                  </svg>
                  <p class="text-base-content/60 mt-2">Drop image or click to upload</p>
                </div>
              {/if}
              {#if isDragging}
                <div class="absolute inset-0 bg-primary/20 flex items-center justify-center">
                  <p class="text-primary font-medium">Drop image here</p>
                </div>
              {/if}
            </div>
          </div>

          {#if !series}
            <!-- Project selector (create mode only) -->
            <div class="form-control">
              <label for="series-project" class="label"
                ><span class="label-text">Project</span></label
              >
              <select
                id="series-project"
                bind:value={selectedProjectId}
                class="select select-bordered"
              >
                <option value={null}>No project</option>
                {#each projects as project (project.id)}
                  <option value={project.id}>{project.title}</option>
                {/each}
              </select>
            </div>
          {/if}

          <!-- Title -->
          <div class="form-control">
            <label for="series-title" class="label"
              ><span class="label-text">Series Title</span></label
            >
            <input
              id="series-title"
              type="text"
              placeholder="Enter series title"
              class="input input-bordered"
              required
              bind:value={title}
            />
          </div>

          <!-- Genres -->
          <div class="form-control">
            <label for="series-genres" class="label"><span class="label-text">Genres</span></label>
            <input
              id="series-genres"
              type="text"
              placeholder="e.g., Horror, Supernatural, Thriller"
              class="input input-bordered"
              bind:value={genres}
            />
          </div>
        </div>

        <!-- Right column -->
        <div class="space-y-4">
          <div class="form-control">
            <label for="series-description" class="label"
              ><span class="label-text">Description</span></label
            >
            <textarea
              id="series-description"
              placeholder="A description of the series"
              class="textarea textarea-bordered h-80"
              rows="12"
              bind:value={description}
            ></textarea>
          </div>
        </div>
      </div>

      <div class="modal-action">
        {#if series}
          <button
            type="button"
            class="btn btn-error btn-outline mr-auto"
            onclick={() => (isConfirmOpen = true)}>Delete Series</button
          >
        {/if}
        <button type="button" class="btn" onclick={close}>Cancel</button>
        <button type="submit" class="btn btn-primary"
          >{series ? "Save Changes" : "Create Series"}</button
        >
      </div>
    </form>
  </div>
  <form method="dialog" class="modal-backdrop">
    <button onclick={close}>close</button>
  </form>
</dialog>
