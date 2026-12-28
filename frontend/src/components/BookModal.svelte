<script lang="ts">
  import { showNotification } from "../js/utils/notifications.ts";
  import CONFIG from "../js/config.ts";
  import type { Book, Project, Series } from "../types/index.js";

  import { getProjects, createProject } from "../js/api/projects.ts";
  import { getSeries, createSeries } from "../js/api/series.ts";
  import { getBook, updateBook, createBook, uploadCover, deleteCover } from "../js/api/books.ts";
  import { APIError } from "../js/api/client.ts";

  const {
    isOpen = false,
    bookId = null,
    defaultSeriesId = null,
    onSave,
    onClose,
  }: {
    isOpen?: boolean;
    bookId?: number | null;
    defaultSeriesId?: number | null;
    onSave: () => void;
    onClose: () => void;
  } = $props();

  let dialog: HTMLDialogElement;
  let form: HTMLFormElement;

  let projects = $state.raw<Project[]>([]);
  let series = $state.raw<Series[]>([]);

  let bookData = $state<Partial<Book>>({});

  // Date formatting helper - HTML date inputs need YYYY-MM-DD format
  function formatDateForInput(dateStr: string | null | undefined): string {
    if (!dateStr) return "";
    // Handle both "2024-01-15" and "2024-01-15T00:00:00" formats
    return dateStr.split("T")[0] ?? "";
  }

  let showNewProjectInput = $state(false);
  let newProjectName = $state("");
  let showNewSeriesInput = $state(false);
  let newSeriesName = $state("");

  let pendingCoverFile = $state<File | null>(null);
  let previewUrl = $state<string | null>(null);
  let coverDragCounter = $state(0);
  let coverPreviewEl: HTMLDivElement;
  let coverFileInput: HTMLInputElement;

  function onCoverClick(e: MouseEvent) {
    // Don't open file dialog if the user was panning the image
    if (panMoved) {
      panMoved = false;
      return;
    }
    // Don't open if the remove button was clicked
    const target = e.target as HTMLElement;
    if (target.closest("button")) return;
    coverFileInput.click();
  }

  function onCoverFileChange(e: Event) {
    const file = (e.target as HTMLInputElement).files?.[0];
    if (file) handleFile(file);
    // Reset so the same file can be re-selected
    coverFileInput.value = "";
  }

  let coverX = $state(50);
  let coverY = $state(50);
  let coverZoom = $state(1.0);

  let panDragging = $state(false);
  let panMoved = $state(false);
  let panStartX = $state(0);
  let panStartY = $state(0);
  let panOriginX = $state(50);
  let panOriginY = $state(50);

  const coverDragOver = $derived(coverDragCounter > 0);
  const coverImageUrl = $derived(
    previewUrl
      ? previewUrl
      : bookData.cover_image
        ? `${CONFIG.API_BASE_URL.replace("/api/v1", "")}/${bookData.cover_image}`
        : null
  );

  function onCoverMouseDown(e: MouseEvent) {
    if (!coverImageUrl) return;
    panDragging = true;
    panMoved = false;
    panStartX = e.clientX;
    panStartY = e.clientY;
    panOriginX = coverX;
    panOriginY = coverY;
    e.preventDefault();
  }

  function onCoverMouseMove(e: MouseEvent) {
    if (!panDragging || !coverPreviewEl) return;
    const dx = e.clientX - panStartX;
    const dy = e.clientY - panStartY;
    if (Math.abs(dx) > 3 || Math.abs(dy) > 3) panMoved = true;
    const rect = coverPreviewEl.getBoundingClientRect();
    coverX = Math.max(0, Math.min(100, panOriginX - (dx / rect.width) * 100));
    coverY = Math.max(0, Math.min(100, panOriginY - (dy / rect.height) * 100));
  }

  function onCoverMouseUp() {
    panDragging = false;
  }

  function onCoverDragEnter(e: DragEvent) {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault();
    coverDragCounter++;
  }

  function onCoverDragOver(e: DragEvent) {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
  }

  function onCoverDragLeave() {
    coverDragCounter = Math.max(0, coverDragCounter - 1);
  }

  function onCoverDrop(e: DragEvent) {
    e.preventDefault();
    coverDragCounter = 0;
    const file = e.dataTransfer?.files?.[0];
    if (file) handleFile(file);
  }

  async function handleRemoveCover() {
    if (pendingCoverFile) {
      pendingCoverFile = null;
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
        previewUrl = null;
      }
      return;
    }
    if (bookId && bookData.cover_image) {
      try {
        await deleteCover(bookId);
        bookData.cover_image = null;
      } catch {
        showNotification("Failed to remove cover", "error");
      }
    }
  }

  $effect(() => {
    if (dialog) {
      if (isOpen) {
        dialog.showModal();
        loadDataForModal();
      } else {
        dialog.close();
      }
    }
  });

  async function loadDataForModal() {
    try {
      const [allProjects, allSeries] = await Promise.all([getProjects(), getSeries()]);
      projects = allProjects;
      series = allSeries;

      if (bookId) {
        const book = await getBook(bookId);
        bookData = {
          ...book,
          // Format the date for HTML date input (needs YYYY-MM-DD)
          published_date: formatDateForInput(book.published_date),
        };
        coverX = book.cover_x ?? 50;
        coverY = book.cover_y ?? 50;
        coverZoom = book.cover_zoom ?? 1.0;
      } else {
        bookData = { title: "", synopsis: "", dedication: "" };
        coverX = 50;
        coverY = 50;
        coverZoom = 1.0;
        if (defaultSeriesId) {
          const defaultSeries = series.find((s) => s.id === defaultSeriesId);
          bookData.series_id = defaultSeriesId;
          if (defaultSeries?.project_id) {
            bookData.project_id = defaultSeries.project_id;
          }
        }
      }
    } catch (error) {
      console.error("Error loading modal data:", error);
      showNotification("Failed to load data for the modal.", "error");
      close();
    }
  }

  function close() {
    showNewProjectInput = false;
    showNewSeriesInput = false;
    newProjectName = "";
    newSeriesName = "";
    pendingCoverFile = null;
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      previewUrl = null;
    }
    coverDragCounter = 0;
    panDragging = false;
    coverX = 50;
    coverY = 50;
    coverZoom = 1.0;
    onClose();
  }

  const ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

  function handleFile(file: File) {
    if (!ALLOWED_IMAGE_TYPES.includes(file.type)) {
      showNotification("Please select a JPEG, PNG, or WebP image", "error");
      return;
    }

    // Revoke previous preview URL if exists
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }

    pendingCoverFile = file;
    previewUrl = URL.createObjectURL(file);
  }

  async function handleCreateProject() {
    const title = newProjectName.trim();
    if (!title) {
      showNotification("Project name cannot be empty", "error");
      return;
    }

    try {
      const newProject = await createProject({ title });
      projects = [...projects, newProject];
      bookData.project_id = newProject.id;
      showNotification("Project created successfully", "success");
      showNewProjectInput = false;
      newProjectName = "";
    } catch (error) {
      console.error("Error creating project:", error);
      showNotification("Failed to create project", "error");
    }
  }

  async function handleCreateSeries() {
    const title = newSeriesName.trim();
    if (!title) {
      showNotification("Series name cannot be empty", "error");
      return;
    }

    if (!bookData.project_id) {
      showNotification("Please select a project first", "error");
      return;
    }

    try {
      const newSeries = await createSeries({ title, project_id: bookData.project_id });
      series = [...series, newSeries];
      bookData.series_id = newSeries.id;
      showNotification("Series created successfully", "success");
      showNewSeriesInput = false;
      newSeriesName = "";
    } catch (error) {
      console.error("Error creating series:", error);
      showNotification("Failed to create series", "error");
    }
  }

  function handleKeydown(e: KeyboardEvent) {
    if (e.key === "s" && (e.ctrlKey || e.metaKey) && isOpen) {
      e.preventDefault();
      handleSubmit();
    }
  }

  async function handleSubmit() {
    if (!form.reportValidity()) {
      return;
    }

    const formData = new FormData(form);
    const data: Partial<Book> = {
      title: formData.get("title") as string,
      synopsis: (formData.get("synopsis") as string) || null,
      dedication: (formData.get("dedication") as string) || null,
      project_id: Number(formData.get("project_id")),
      series_id: formData.get("series_id") ? Number(formData.get("series_id")) : null,
      series_number: formData.get("series_number") ? Number(formData.get("series_number")) : null,
      isbn: (formData.get("isbn") as string) || null,
      asin: (formData.get("asin") as string) || null,
      goodreads_id: (formData.get("goodreads_id") as string) || null,
      published_date: (formData.get("published_date") as string) || null,
      publish_to_web: bookData.publish_to_web || false,
      age_rating: (formData.get("age_rating") as string) || null,
      genres: (formData.get("genres") as string) || null,
      cover_x: coverX,
      cover_y: coverY,
      cover_zoom: coverZoom,
    };

    try {
      let savedBookId: number;

      if (bookId) {
        await updateBook(bookId, data);
        savedBookId = bookId;
      } else {
        const newBook = await createBook(data);
        savedBookId = newBook.id;
      }

      // Upload cover if there's a pending file
      if (pendingCoverFile) {
        try {
          await uploadCover(savedBookId, pendingCoverFile);
        } catch (coverError) {
          const msg = coverError instanceof APIError ? coverError.message : "Cover upload failed";
          showNotification(`Novel saved but cover not uploaded: ${msg}`, "warning");
          return;
        }
      }

      showNotification(`Novel ${bookId ? "updated" : "created"} successfully!`, "success");
      onSave();
      close();
    } catch (error) {
      console.error("Error saving book:", error);
      showNotification("Failed to save novel.", "error");
    }
  }
</script>

<svelte:window
  onmousemove={onCoverMouseMove}
  onmouseup={onCoverMouseUp}
  onkeydown={handleKeydown}
/>

<dialog bind:this={dialog} class="modal" onclose={close}>
  <div class="modal-box max-w-4xl">
    <h3 class="font-bold text-lg mb-4">{bookId ? "Edit Novel" : "Create New Novel"}</h3>
    <form
      bind:this={form}
      onsubmit={(e) => {
        e.preventDefault();
        handleSubmit();
      }}
      class="space-y-4"
    >
      <input type="hidden" name="book_id" value={bookId || ""} />

      <!-- Two-column layout -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        <!-- Left column -->
        <div class="space-y-4">
          <div class="form-control">
            <!-- svelte-ignore a11y_label_has_associated_control -->
            <label class="label"><span class="label-text">Cover Image</span></label>
            <input
              bind:this={coverFileInput}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              class="hidden"
              onchange={onCoverFileChange}
            />
            <div class="flex justify-center">
              <div
                bind:this={coverPreviewEl}
                class={[
                  "cover-preview relative rounded-lg overflow-hidden bg-base-200 border-2 border-dashed transition-colors",
                  {
                    "border-primary": coverDragOver,
                    "border-base-300": !coverDragOver,
                    "cursor-pointer": !coverImageUrl,
                    "cursor-grab": !!coverImageUrl && !panDragging,
                    "cursor-grabbing": panDragging,
                  },
                ]}
                onclick={onCoverClick}
                onkeydown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    coverFileInput.click();
                  }
                }}
                onmousedown={onCoverMouseDown}
                ondragenter={onCoverDragEnter}
                ondragover={onCoverDragOver}
                ondragleave={onCoverDragLeave}
                ondrop={onCoverDrop}
                role="button"
                tabindex="0"
                aria-label={coverImageUrl ? "Replace book cover" : "Upload book cover"}
              >
                {#if coverImageUrl}
                  <img
                    src={coverImageUrl}
                    alt={bookData.title || "Book cover"}
                    class="cover-preview-img"
                    style="object-position: {coverX}% {coverY}%; transform: scale({coverZoom}); transform-origin: {coverX}% {coverY}%;"
                    draggable="false"
                  />
                  <button
                    type="button"
                    class="absolute top-1 right-1 btn btn-circle btn-xs btn-neutral opacity-80 hover:opacity-100 z-10"
                    onclick={(e) => {
                      e.stopPropagation();
                      handleRemoveCover();
                    }}
                    title="Remove cover">✕</button
                  >
                  {#if !coverDragOver}
                    <div
                      class="absolute bottom-0 left-0 right-0 text-center text-xs text-base-content/70 bg-base-100/60 py-1 pointer-events-none select-none"
                    >
                      drag to reposition · click to replace
                    </div>
                  {/if}
                {:else}
                  <div class="flex flex-col items-center justify-center h-full p-4">
                    <svg
                      class="w-12 h-12 text-base-content/20"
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
                    <p class="text-base-content/60 text-xs mt-2 text-center">
                      Click or drop image<br />to add cover
                    </p>
                  </div>
                {/if}
                {#if coverDragOver}
                  <div
                    class="absolute inset-0 bg-primary/20 flex items-center justify-center pointer-events-none"
                  >
                    <p class="text-primary font-medium text-sm">Drop image here</p>
                  </div>
                {/if}
              </div>
            </div>
            {#if coverImageUrl}
              <div class="mt-2">
                <label for="book-cover-zoom" class="label py-0"
                  ><span class="label-text text-xs">Zoom</span></label
                >
                <input
                  id="book-cover-zoom"
                  type="range"
                  min="1"
                  max="3"
                  step="0.05"
                  bind:value={coverZoom}
                  class="range range-xs range-primary"
                />
              </div>
            {/if}
          </div>
          <div class="form-control">
            <label for="book-title" class="label"><span class="label-text">Novel Title</span></label
            >
            <input
              id="book-title"
              type="text"
              name="title"
              placeholder="Enter novel title"
              class="input input-bordered"
              required
              bind:value={bookData.title}
            />
          </div>
          <div class="form-control">
            <!-- svelte-ignore a11y_label_has_associated_control -->
            <label class="label"><span class="label-text">Project</span></label>
            {#if showNewProjectInput}
              <div class="flex gap-2">
                <input
                  type="text"
                  bind:value={newProjectName}
                  placeholder="New project name"
                  class="input input-bordered flex-1"
                  onkeydown={(e) =>
                    e.key === "Enter" && (e.preventDefault(), handleCreateProject())}
                />
                <button
                  type="button"
                  class="btn btn-square btn-success"
                  onclick={handleCreateProject}
                  title="Confirm"
                >
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M5 13l4 4L19 7"
                    />
                  </svg>
                </button>
                <button
                  type="button"
                  class="btn btn-square btn-ghost"
                  onclick={() => {
                    showNewProjectInput = false;
                    newProjectName = "";
                  }}
                  title="Cancel"
                >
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
            {:else}
              <div class="flex gap-2">
                <select
                  name="project_id"
                  class="select select-bordered flex-1"
                  required
                  bind:value={bookData.project_id}
                >
                  <option value={null}>Select a project...</option>
                  {#each projects as project (project.id)}
                    <option value={project.id}>{project.title}</option>
                  {/each}
                </select>
                <button
                  type="button"
                  class="btn btn-square btn-ghost"
                  onclick={() => (showNewProjectInput = true)}
                  title="Create new project"
                >
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M12 4v16m8-8H4"
                    />
                  </svg>
                </button>
              </div>
            {/if}
          </div>
          <div class="form-control">
            <label for="book-isbn" class="label"><span class="label-text">ISBN</span></label>
            <input
              id="book-isbn"
              type="text"
              name="isbn"
              placeholder="978-0-123456-78-9"
              class="input input-bordered"
              bind:value={bookData.isbn}
            />
          </div>
          <div class="form-control">
            <label for="book-asin" class="label"><span class="label-text">Amazon ASIN</span></label>
            <input
              id="book-asin"
              type="text"
              name="asin"
              placeholder="B08N5WRWNW"
              class="input input-bordered"
              bind:value={bookData.asin}
            />
          </div>
          <div class="form-control">
            <label for="book-goodreads-id" class="label"
              ><span class="label-text">Goodreads ID</span></label
            >
            <input
              id="book-goodreads-id"
              type="text"
              name="goodreads_id"
              placeholder="12345678"
              class="input input-bordered"
              bind:value={bookData.goodreads_id}
            />
          </div>
        </div>

        <!-- Right column -->
        <div class="space-y-4">
          <div class="form-control">
            <label for="book-synopsis" class="label"
              ><span class="label-text">Synopsis (Optional)</span></label
            >
            <textarea
              id="book-synopsis"
              name="synopsis"
              placeholder="A brief description of the novel"
              class="textarea textarea-bordered h-48"
              rows="8"
              bind:value={bookData.synopsis}
            ></textarea>
          </div>
          <div class="form-control">
            <label for="book-dedication" class="label"
              ><span class="label-text">Dedication (Optional)</span></label
            >
            <textarea
              id="book-dedication"
              name="dedication"
              placeholder="For my mother.

*In loving memory.*"
              class="textarea textarea-bordered h-24"
              rows="4"
              bind:value={bookData.dedication}
            ></textarea>
            <label class="label" for="book-dedication">
              <span class="label-text-alt"
                >Shown on its own centred page before chapter 1. Use *italics* for an attribution
                line.</span
              >
            </label>
          </div>
          <div class="form-control">
            <!-- svelte-ignore a11y_label_has_associated_control -->
            <label class="label"><span class="label-text">Series (Optional)</span></label>
            {#if showNewSeriesInput}
              <div class="flex gap-2">
                <input
                  type="text"
                  bind:value={newSeriesName}
                  placeholder="New series name"
                  class="input input-bordered flex-1"
                  onkeydown={(e) => e.key === "Enter" && (e.preventDefault(), handleCreateSeries())}
                />
                <button
                  type="button"
                  class="btn btn-square btn-success"
                  onclick={handleCreateSeries}
                  title="Confirm"
                >
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M5 13l4 4L19 7"
                    />
                  </svg>
                </button>
                <button
                  type="button"
                  class="btn btn-square btn-ghost"
                  onclick={() => {
                    showNewSeriesInput = false;
                    newSeriesName = "";
                  }}
                  title="Cancel"
                >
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
            {:else}
              <div class="flex gap-2">
                <select
                  name="series_id"
                  class="select select-bordered flex-1"
                  bind:value={bookData.series_id}
                >
                  <option value={null}>Not part of a series</option>
                  {#each series.filter( (s) => (bookData.project_id ? s.project_id === bookData.project_id : true) ) as s (s.id)}
                    <option value={s.id}>{s.title}</option>
                  {/each}
                </select>
                <button
                  type="button"
                  class="btn btn-square btn-ghost"
                  onclick={() => (showNewSeriesInput = true)}
                  title="Create new series"
                >
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M12 4v16m8-8H4"
                    />
                  </svg>
                </button>
              </div>
            {/if}
          </div>
          <div class="form-control">
            <label for="book-series-number" class="label"
              ><span class="label-text">Book Number in Series</span></label
            >
            <input
              id="book-series-number"
              type="number"
              name="series_number"
              min="0"
              placeholder="e.g., 1 (0 = not numbered in series)"
              class="input input-bordered"
              disabled={!bookData.series_id}
              required={!!bookData.series_id}
              bind:value={bookData.series_number}
            />
          </div>

          <div class="form-control">
            <label for="book-age-rating" class="label"
              ><span class="label-text">Age Rating</span></label
            >
            <select
              id="book-age-rating"
              name="age_rating"
              class="select select-bordered"
              bind:value={bookData.age_rating}
            >
              <option value={null}>Not specified</option>
              <option value="0-2">Ages 0–2 (Baby/Toddler)</option>
              <option value="3-5">Ages 3–5 (Picture Books)</option>
              <option value="6-8">Ages 6–8 (Early Readers)</option>
              <option value="9-12">Ages 9–12 (Middle Grade)</option>
              <option value="13-17">Ages 13–17 (Teen / YA)</option>
              <option value="18+">18+ (Adults Only)</option>
            </select>
          </div>
          <div class="form-control">
            <label for="book-genres" class="label"><span class="label-text">Genres</span></label>
            <input
              id="book-genres"
              type="text"
              name="genres"
              placeholder="e.g., Fantasy, Adventure, Romance"
              class="input input-bordered"
              bind:value={bookData.genres}
            />
            <span class="text-xs text-base-content/60 mt-1">Comma-separated list of genres</span>
          </div>
          <div class="form-control">
            <label for="book-published-date" class="label"
              ><span class="label-text">Published Date</span></label
            >
            <input
              id="book-published-date"
              type="date"
              name="published_date"
              class="input input-bordered"
              bind:value={bookData.published_date}
            />
          </div>
          <div class="form-control">
            <label class="label cursor-pointer justify-start gap-3">
              <input
                type="checkbox"
                name="publish_to_web"
                class="checkbox checkbox-primary"
                bind:checked={bookData.publish_to_web}
              />
              <span class="label-text">Publish to website</span>
            </label>
            <span class="text-xs text-base-content/60 ml-9"
              >Include this book when running the publish export</span
            >
          </div>
        </div>
      </div>

      <div class="modal-action">
        <button type="button" class="btn" onclick={close}>Cancel</button>
        <button type="submit" class="btn btn-primary"
          >{bookId ? "Save Changes" : "Create Novel"}</button
        >
      </div>
    </form>
  </div>
  <form method="dialog" class="modal-backdrop">
    <button onclick={close}>close</button>
  </form>
</dialog>

<style>
  .cover-preview {
    width: 160px;
    aspect-ratio: 3 / 4;
  }

  .cover-preview-img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    user-select: none;
    -webkit-user-drag: none;
  }
</style>
