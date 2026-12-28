<script lang="ts">
  import BookLoader from "../BookLoader.svelte";

  const sizes = [24, 32, 48, 64, 96, 128];
  const surfaces = [
    { name: "base-100", class: "bg-base-100 text-base-content" },
    { name: "base-200", class: "bg-base-200 text-base-content" },
    { name: "base-300", class: "bg-base-300 text-base-content" },
    { name: "neutral", class: "bg-neutral text-neutral-content" },
  ];
</script>

<div class="container mx-auto px-4 py-6 max-w-screen-lg">
  <div class="flex flex-wrap items-center gap-3 mb-6">
    <a href="#/projects" class="btn btn-ghost btn-sm gap-1" title="Back to projects">
      <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
      </svg>
      Projects
    </a>
    <h1 class="text-2xl font-bold flex-1">Book loader demo</h1>
    <span class="text-sm text-base-content/50">
      Switch themes from the selector in the header — the loader recolors live.
    </span>
  </div>

  <div class="card bg-base-200 mb-6">
    <div class="card-body p-4">
      <h2 class="font-semibold mb-3">Sizes</h2>
      <div class="flex flex-wrap items-end gap-8">
        {#each sizes as size (size)}
          <div class="flex flex-col items-center gap-2">
            <BookLoader {size} />
            <span class="text-xs text-base-content/50">{size}px</span>
          </div>
        {/each}
      </div>
    </div>
  </div>

  <div class="card bg-base-200">
    <div class="card-body p-4">
      <h2 class="font-semibold mb-3">On different surfaces</h2>
      <div class="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {#each surfaces as surface (surface.name)}
          <div class="{surface.class} rounded-box flex flex-col items-center gap-2 p-6">
            <BookLoader size={64} />
            <span class="text-xs opacity-60">{surface.name}</span>
          </div>
        {/each}
      </div>
    </div>
  </div>
</div>
