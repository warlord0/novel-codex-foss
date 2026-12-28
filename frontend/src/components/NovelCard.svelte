<script lang="ts">
  import type { Book } from "../types/index.js";
  import CONFIG from "../js/config.js";
  import { formatWordCount } from "../utils/formatting.js";

  const {
    book,
    onEdit,
    onDelete,
    onNavigate,
  }: {
    book: Book;
    onEdit: (bookId: number) => void;
    onDelete: (bookId: number) => void;
    onNavigate: (bookId: number) => void;
  } = $props();

  const coverImageUrl = $derived(
    (book.cover_image_thumbnail ?? book.cover_image)
      ? `${CONFIG.API_BASE_URL.replace("/api/v1", "")}/${book.cover_image_thumbnail ?? book.cover_image}`
      : null
  );

  const hasSeriesNumber = $derived(book.series_number !== null && book.series_number !== undefined);

  function handleCardClick() {
    onNavigate(book.id);
  }

  function handleEdit(event: MouseEvent) {
    event.stopPropagation();
    onEdit(book.id);
  }

  function handleDelete(event: MouseEvent) {
    event.stopPropagation();
    onDelete(book.id);
  }
</script>

<div
  role="button"
  tabindex="0"
  class="card bg-base-100 border border-transparent shadow-lg hover:shadow-xl card-lift cursor-pointer group"
  onclick={handleCardClick}
  onkeydown={(e) => {
    if (e.key === "Enter" || e.key === " ") {
      handleCardClick();
    }
  }}
>
  <!-- Cover Image -->
  <figure
    class="book-cover bg-linear-to-br from-primary/20 to-secondary/20 relative overflow-hidden"
  >
    {#if coverImageUrl}
      <img
        src={coverImageUrl}
        alt={book.title}
        class="book-cover-img"
        style="object-position: {book.cover_x ?? 50}% {book.cover_y ??
          50}%; transform: scale({book.cover_zoom ?? 1}); transform-origin: {book.cover_x ??
          50}% {book.cover_y ?? 50}%;"
      />
    {:else}
      <div class="absolute inset-0 flex items-center justify-center">
        <svg
          class="w-20 h-20 text-base-content/10"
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
      </div>
    {/if}
  </figure>

  <!-- Card Body -->
  <div class="card-body p-4">
    <!-- Series Badge -->
    {#if hasSeriesNumber}
      <div class="badge badge-sm badge-primary mb-2">Book {book.series_number}</div>
    {/if}

    <!-- Title -->
    <h2 class="card-title text-base">{book.title}</h2>

    <!-- Word Count -->
    <p class="text-sm text-base-content/70">{formatWordCount(book.word_count || 0)}</p>

    <!-- Actions: hidden until the card is hovered/focused, so the grid reads
         as covers rather than a wall of buttons -->
    <div
      class="card-actions justify-end mt-2 opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity"
    >
      <button
        class="btn btn-xs btn-ghost"
        onclick={handleEdit}
        title="Edit"
        aria-label="Edit {book.title}"
      >
        <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931zm0 0L19.5 7.125M18 14v4.75A2.25 2.25 0 0115.75 21H5.25A2.25 2.25 0 013 18.75V8.25A2.25 2.25 0 015.25 6H10"
          />
        </svg>
      </button>

      <button
        class="btn btn-xs btn-ghost text-error"
        onclick={handleDelete}
        title="Delete"
        aria-label="Delete {book.title}"
      >
        <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M14.74 9l-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 01-2.244 2.077H8.084a2.25 2.25 0 01-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 00-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 013.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 00-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 00-7.5 0"
          />
        </svg>
      </button>
    </div>
  </div>
</div>

<style>
  .book-cover {
    aspect-ratio: 3 / 4;
  }

  .book-cover-img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
</style>
