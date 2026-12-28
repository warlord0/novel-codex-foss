<script lang="ts">
  import { getNameRegistry, setNameRegistryIgnored } from "../../js/api/name-registry.ts";
  import { getProject } from "../../js/api/projects.ts";
  import { showError } from "../../js/utils/notifications.ts";
  import BookLoader from "../BookLoader.svelte";
  import type { NameRegistryEntry, Project } from "../../types";

  const { projectId }: { projectId: number } = $props();

  let project = $state.raw<Project | null>(null);
  let entries = $state<NameRegistryEntry[]>([]);
  let loading = $state(true);
  let loadError = $state<string | null>(null);
  let showIgnored = $state(false);
  let highlightedIndex = $state(0);
  const rowElements: (HTMLTableRowElement | null)[] = [];

  const visibleEntries = $derived(showIgnored ? entries : entries.filter((e) => !e.ignored));

  async function loadAll() {
    loading = true;
    loadError = null;
    try {
      const [proj, entryList] = await Promise.all([
        getProject(projectId),
        getNameRegistry(projectId, true),
      ]);
      project = proj;
      entries = entryList;
    } catch (err) {
      loadError = err instanceof Error ? err.message : "Failed to load the name registry";
    } finally {
      loading = false;
    }
  }

  void loadAll();

  // Keep the highlight in range whenever the visible list changes (toggling
  // "show ignored", or a row dropping out after being ignored).
  $effect(() => {
    if (highlightedIndex > visibleEntries.length - 1) {
      highlightedIndex = Math.max(0, visibleEntries.length - 1);
    }
  });

  $effect(() => {
    const row = rowElements[highlightedIndex];
    row?.scrollIntoView({ block: "nearest" });
  });

  async function toggleIgnored(entry: NameRegistryEntry) {
    const next = !entry.ignored;
    entry.ignored = next; // optimistic
    try {
      await setNameRegistryIgnored(entry.id, next);
    } catch (err) {
      entry.ignored = !next; // rollback
      showError(err instanceof Error ? err.message : "Failed to update the entry");
    }
  }

  function isTypingTarget(target: EventTarget | null): boolean {
    if (!(target instanceof HTMLElement)) return false;
    return ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
  }

  function handleKeydown(e: KeyboardEvent) {
    if (isTypingTarget(e.target) || visibleEntries.length === 0) return;

    if (e.key === "ArrowDown" || e.key === "j") {
      e.preventDefault();
      highlightedIndex = Math.min(highlightedIndex + 1, visibleEntries.length - 1);
    } else if (e.key === "ArrowUp" || e.key === "k") {
      e.preventDefault();
      highlightedIndex = Math.max(highlightedIndex - 1, 0);
    } else if (e.key === "i" || e.key === "I") {
      e.preventDefault();
      const entry = visibleEntries[highlightedIndex];
      if (entry) void toggleIgnored(entry);
    }
  }

  const STATUS_BADGE: Record<NameRegistryEntry["status"], string> = {
    known: "badge-info",
    "same-forename": "badge-warning",
    new: "badge-ghost",
  };
</script>

<svelte:window onkeydown={handleKeydown} />

<div class="container mx-auto px-4 py-6 max-w-screen-lg">
  <div class="flex flex-wrap items-center gap-3 mb-4">
    <a href="#/projects" class="btn btn-ghost btn-sm gap-1" title="Back to projects">
      <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
      </svg>
      Projects
    </a>
    <h1 class="text-2xl font-bold flex-1">
      Name Registry{project ? ` — ${project.title}` : ""}
    </h1>
    <label class="label cursor-pointer gap-2">
      <span class="label-text">Show ignored</span>
      <input type="checkbox" class="toggle toggle-sm" bind:checked={showIgnored} />
    </label>
  </div>

  <p class="text-sm text-base-content/60 mb-4">
    <kbd class="kbd kbd-xs">↑</kbd> <kbd class="kbd kbd-xs">↓</kbd> move ·
    <kbd class="kbd kbd-xs">i</kbd> toggle ignore — names scanned from chapter prose,
    cross-referenced against registered characters. Re-run
    <code>scripts/scan_character_names.py</code> after new chapters to refresh this list.
  </p>

  {#if loading}
    <div class="flex items-center justify-center py-16">
      <BookLoader size={64} />
    </div>
  {:else if loadError}
    <div class="alert alert-error">{loadError}</div>
  {:else if visibleEntries.length === 0}
    <div class="alert alert-info">
      No {showIgnored ? "" : "un-ignored "}entries yet. Run
      <code>scripts/scan_character_names.py --project-id {projectId}</code> inside the API container
      to populate the registry.
    </div>
  {:else}
    <div class="overflow-x-auto rounded-box border border-base-300">
      <table class="table table-sm">
        <thead>
          <tr>
            <th>Name</th>
            <th>Occurrences</th>
            <th>Status</th>
            <th>Matched to</th>
            <th>First seen</th>
            <th class="text-right">Ignored</th>
          </tr>
        </thead>
        <tbody>
          {#each visibleEntries as entry, i (entry.id)}
            <tr
              bind:this={rowElements[i]}
              class={[
                "cursor-pointer",
                i === highlightedIndex && "bg-base-200",
                entry.ignored && "opacity-50",
              ]}
              onclick={() => (highlightedIndex = i)}
              ondblclick={() => toggleIgnored(entry)}
            >
              <td class="font-medium">{entry.name}</td>
              <td>{entry.occurrences}</td>
              <td
                ><span class={["badge badge-sm", STATUS_BADGE[entry.status]]}>{entry.status}</span
                ></td
              >
              <td class="text-base-content/70">{entry.matched_character_name ?? ""}</td>
              <td class="text-base-content/60 text-xs">{entry.first_seen ?? ""}</td>
              <td class="text-right">
                <input
                  type="checkbox"
                  class="checkbox checkbox-sm"
                  checked={entry.ignored}
                  onclick={(e) => {
                    e.stopPropagation();
                    void toggleIgnored(entry);
                  }}
                />
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</div>
