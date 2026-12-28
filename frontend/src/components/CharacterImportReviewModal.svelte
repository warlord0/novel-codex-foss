<script lang="ts">
  import { tick } from "svelte";
  import type {
    Character,
    ParsedCharacterEntry,
    CharacterImportDecision,
    CharacterImportAction,
  } from "../types";
  import { findBestMatch } from "../utils/characterImport.ts";
  import { getInitials } from "../utils/characterHelpers.ts";

  // ── Props ──────────────────────────────────────────────────────────────────
  const {
    isOpen = false,
    parsedEntries = [],
    projectCharacters = [],
    onConfirm,
    onCancel,
  }: {
    isOpen?: boolean;
    parsedEntries?: ParsedCharacterEntry[];
    projectCharacters?: Character[];
    onConfirm: (decisions: CharacterImportDecision[]) => void;
    onCancel: () => void;
  } = $props();

  // ── Row state ──────────────────────────────────────────────────────────────
  interface RowState {
    action: CharacterImportAction;
    targetCharacterId: number | null;
    pickerQuery: string;
    showPicker: boolean;
  }

  // Writable derived: re-seeds whenever a new batch of parsed entries arrives
  // (each file drop creates a fresh array). The inner $state keeps rows deeply
  // reactive so `rows[i] = …` and `bind:value` on pickerQuery keep working.
  let rows: RowState[] = $derived.by(() => {
    const seeded: RowState[] = $state(
      parsedEntries.map((entry) => {
        const match = findBestMatch(entry.name, projectCharacters);
        const defaultAction: CharacterImportAction =
          match && match.score >= 85 ? "update" : "create";
        return {
          action: defaultAction,
          targetCharacterId: match?.character.id ?? null,
          pickerQuery: "",
          showPicker: false,
        };
      })
    );
    return seeded;
  });
  let dialog: HTMLDialogElement;

  $effect(() => {
    if (dialog) {
      if (isOpen) {
        dialog.showModal();
      } else {
        if (dialog.open) dialog.close();
      }
    }
  });

  // ── Derived counts ─────────────────────────────────────────────────────────
  const createCount = $derived(rows.filter((r) => r.action === "create").length);
  const updateCount = $derived(rows.filter((r) => r.action === "update").length);
  const skipCount = $derived(rows.filter((r) => r.action === "skip").length);

  // ── Helpers ────────────────────────────────────────────────────────────────
  function matchBadgeClass(score: number): string {
    if (score >= 90) return "badge-success";
    if (score >= 70) return "badge-warning";
    return "badge-ghost";
  }

  function matchLabel(type: string, score: number): string {
    const pct = `${score}%`;
    switch (type) {
      case "exact":
        return "Exact match";
      case "forename_surname":
        return `Name match (${pct})`;
      case "alias":
        return `Alias match (${pct})`;
      case "surname":
        return `Surname match (${pct})`;
      case "forename":
        return `Forename match (${pct})`;
      default:
        return `Match (${pct})`;
    }
  }

  function targetCharacterName(row: RowState): string {
    if (!row.targetCharacterId) return "";
    return projectCharacters.find((c) => c.id === row.targetCharacterId)?.name ?? "";
  }

  function filteredPickerChars(query: string): Character[] {
    if (!query.trim()) return projectCharacters;
    const q = query.toLowerCase();
    return projectCharacters.filter((c) => c.name.toLowerCase().includes(q));
  }

  async function openPicker(index: number) {
    rows = rows.map((r, i) => ({
      ...r,
      showPicker: i === index ? !r.showPicker : false,
      pickerQuery: i === index ? r.pickerQuery : "",
    }));
    await tick();
  }

  function selectTarget(index: number, charId: number) {
    rows = rows.map((r, i) =>
      i === index ? { ...r, targetCharacterId: charId, showPicker: false, action: "update" } : r
    );
  }

  // ── Submit ─────────────────────────────────────────────────────────────────
  function handleConfirm() {
    const decisions: CharacterImportDecision[] = parsedEntries.map((entry, i) => {
      const row = rows[i]!;
      return {
        parsed: entry,
        bestMatch: findBestMatch(entry.name, projectCharacters),
        action: row.action,
        targetCharacterId: row.targetCharacterId,
      };
    });
    onConfirm(decisions);
  }

  function handleCancel() {
    onCancel();
  }
</script>

<dialog bind:this={dialog} class="modal" onclose={handleCancel}>
  <div class="modal-box max-w-3xl w-full flex flex-col max-h-[90vh]">
    <!-- Header -->
    <div class="flex items-center justify-between mb-4">
      <div>
        <h3 class="font-bold text-lg">Import Characters</h3>
        <p class="text-sm text-base-content/60">
          {parsedEntries.length} character{parsedEntries.length !== 1 ? "s" : ""}
          found in {new Set(parsedEntries.map((e) => e.sourceFile)).size} file{new Set(
            parsedEntries.map((e) => e.sourceFile)
          ).size !== 1
            ? "s"
            : ""}. Review each action before importing.
        </p>
      </div>
      <button class="btn btn-sm btn-ghost btn-circle" onclick={handleCancel}>✕</button>
    </div>

    <!-- Bulk actions -->
    <div class="flex items-center gap-2 mb-3 flex-wrap">
      <span class="text-xs font-medium text-base-content/70">Set all:</span>
      <button
        class="btn btn-xs btn-outline btn-primary"
        onclick={() => {
          rows = rows.map((r) => ({ ...r, action: "create" }));
        }}>Create New</button
      >
      <button
        class="btn btn-xs btn-outline btn-warning"
        onclick={() => {
          rows = rows.map((r, i) => {
            const match = findBestMatch(parsedEntries[i]?.name ?? "", projectCharacters);
            return {
              ...r,
              action: "update",
              targetCharacterId: match?.character.id ?? r.targetCharacterId,
            };
          });
        }}>Update (auto-match)</button
      >
      <button
        class="btn btn-xs btn-outline"
        onclick={() => {
          rows = rows.map((r) => ({ ...r, action: "skip" }));
        }}>Skip All</button
      >
    </div>

    <!-- Entry list -->
    <div class="flex-1 overflow-y-auto space-y-2 pr-1">
      {#each parsedEntries as entry, i (entry)}
        {@const row = rows[i]}
        {@const match = findBestMatch(entry.name, projectCharacters)}
        {#if row}
          <div
            class={[
              "border rounded-lg p-3 bg-base-200 transition-colors",
              {
                "border-primary": row.action === "create",
                "border-warning": row.action === "update",
                "border-base-300": row.action === "skip",
                "opacity-50": row.action === "skip",
              },
            ]}
          >
            <div class="flex gap-3 items-start">
              <!-- Avatar placeholder -->
              <div class="avatar avatar-placeholder shrink-0 mt-0.5">
                <div class="bg-neutral text-neutral-content rounded-full w-9 h-9">
                  <span class="text-xs">{getInitials(entry.name)}</span>
                </div>
              </div>

              <div class="flex-1 min-w-0">
                <!-- Name row -->
                <div class="flex items-center gap-2 flex-wrap mb-1">
                  <span class="font-semibold text-sm">{entry.name}</span>
                  <span class="text-xs text-base-content/40">from {entry.sourceFile}</span>
                </div>

                <!-- Match badge -->
                {#if match}
                  <div class="flex items-center gap-1.5 mb-2">
                    <span class="badge badge-sm {matchBadgeClass(match.score)}">
                      {matchLabel(match.matchType, match.score)}
                    </span>
                    <span class="text-xs text-base-content/60">→ {match.character.name}</span>
                  </div>
                {:else}
                  <div class="mb-2">
                    <span class="badge badge-sm badge-ghost text-xs">No existing match</span>
                  </div>
                {/if}

                <!-- Description preview -->
                {#if entry.description}
                  <p class="text-xs text-base-content/60 line-clamp-2 mb-2">{entry.description}</p>
                {/if}

                <!-- Action controls -->
                <div class="flex items-center gap-2 flex-wrap">
                  <!-- Action selector -->
                  <div class="join">
                    <button
                      class={[
                        "join-item btn btn-xs",
                        {
                          "btn-primary": row.action === "create",
                          "btn-outline": row.action !== "create",
                        },
                      ]}
                      onclick={() => {
                        rows[i] = { ...row, action: "create" };
                      }}>Create New</button
                    >
                    <button
                      class={[
                        "join-item btn btn-xs",
                        {
                          "btn-warning": row.action === "update",
                          "btn-outline": row.action !== "update",
                        },
                      ]}
                      disabled={!match && !row.targetCharacterId}
                      onclick={() => {
                        rows[i] = {
                          ...row,
                          action: "update",
                          targetCharacterId: row.targetCharacterId ?? match?.character.id ?? null,
                        };
                      }}>Update</button
                    >
                    <button
                      class={[
                        "join-item btn btn-xs",
                        {
                          "btn-ghost": row.action === "skip",
                          "btn-outline": row.action !== "skip",
                        },
                      ]}
                      onclick={() => {
                        rows[i] = { ...row, action: "skip" };
                      }}>Skip</button
                    >
                  </div>

                  <!-- Update target selector -->
                  {#if row.action === "update"}
                    <div class="relative">
                      <button
                        class="btn btn-xs btn-ghost border border-base-300 max-w-[14rem] truncate"
                        onclick={(e) => {
                          e.stopPropagation();
                          openPicker(i);
                        }}
                        title="Change target character"
                      >
                        {#if row.targetCharacterId}
                          <span class="truncate">{targetCharacterName(row)}</span>
                          <svg
                            class="w-3 h-3 ml-1 shrink-0"
                            fill="none"
                            stroke="currentColor"
                            viewBox="0 0 24 24"
                          >
                            <path
                              stroke-linecap="round"
                              stroke-linejoin="round"
                              stroke-width="2"
                              d="M19 9l-7 7-7-7"
                            />
                          </svg>
                        {:else}
                          <span class="text-base-content/50">Pick character…</span>
                          <svg
                            class="w-3 h-3 ml-1 shrink-0"
                            fill="none"
                            stroke="currentColor"
                            viewBox="0 0 24 24"
                          >
                            <path
                              stroke-linecap="round"
                              stroke-linejoin="round"
                              stroke-width="2"
                              d="M19 9l-7 7-7-7"
                            />
                          </svg>
                        {/if}
                      </button>

                      {#if row.showPicker}
                        <div
                          role="menu"
                          tabindex="-1"
                          class="absolute z-50 top-full left-0 mt-1 w-64 bg-base-100 border border-base-300 rounded-lg shadow-xl"
                          onclick={(e) => e.stopPropagation()}
                          onkeydown={(e) => e.stopPropagation()}
                        >
                          <div class="p-2 border-b border-base-300">
                            <input
                              type="text"
                              class="input input-xs input-bordered w-full"
                              placeholder="Search characters…"
                              bind:value={rows[i]!.pickerQuery}
                              onclick={(e) => e.stopPropagation()}
                            />
                          </div>
                          <ul class="max-h-48 overflow-y-auto py-1">
                            {#each filteredPickerChars(row.pickerQuery) as char (char.id)}
                              <li>
                                <button
                                  class={[
                                    "w-full text-left px-3 py-1.5 text-sm hover:bg-base-200 flex items-center gap-2",
                                    { "font-semibold": char.id === row.targetCharacterId },
                                  ]}
                                  onclick={() => selectTarget(i, char.id)}
                                >
                                  <div class="avatar avatar-placeholder shrink-0">
                                    <div
                                      class="bg-neutral text-neutral-content rounded-full w-6 h-6"
                                    >
                                      <span class="text-xs" style="font-size:0.55rem"
                                        >{getInitials(char.name)}</span
                                      >
                                    </div>
                                  </div>
                                  <span class="truncate">{char.name}</span>
                                  {#if char.id === row.targetCharacterId}
                                    <svg
                                      class="w-3.5 h-3.5 ml-auto text-success shrink-0"
                                      fill="none"
                                      stroke="currentColor"
                                      viewBox="0 0 24 24"
                                    >
                                      <path
                                        stroke-linecap="round"
                                        stroke-linejoin="round"
                                        stroke-width="2.5"
                                        d="M5 13l4 4L19 7"
                                      />
                                    </svg>
                                  {/if}
                                </button>
                              </li>
                            {:else}
                              <li class="px-3 py-2 text-sm text-base-content/50">
                                No characters found
                              </li>
                            {/each}
                          </ul>
                        </div>
                      {/if}
                    </div>
                  {/if}
                </div>
              </div>
            </div>
          </div>
        {/if}
      {/each}
    </div>

    <!-- Summary + actions -->
    <div class="mt-4 pt-4 border-t border-base-300">
      <!-- Summary badges -->
      <div class="flex gap-2 flex-wrap mb-4 text-xs">
        {#if createCount > 0}
          <span class="badge badge-primary">{createCount} new</span>
        {/if}
        {#if updateCount > 0}
          <span class="badge badge-warning">{updateCount} update</span>
        {/if}
        {#if skipCount > 0}
          <span class="badge badge-ghost">{skipCount} skip</span>
        {/if}
        {#if createCount === 0 && updateCount === 0 && skipCount === 0}
          <span class="text-base-content/50 italic">No actions selected yet</span>
        {/if}
      </div>

      <div class="flex justify-end gap-2">
        <button class="btn btn-ghost btn-sm" onclick={handleCancel}>Cancel</button>
        <button
          class="btn btn-primary btn-sm"
          disabled={createCount + updateCount === 0}
          onclick={handleConfirm}
        >
          Import {createCount + updateCount} Character{createCount + updateCount !== 1 ? "s" : ""}
        </button>
      </div>
    </div>
  </div>

  <!-- Backdrop closes picker dropdowns -->
  <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
  <form
    method="dialog"
    class="modal-backdrop"
    onclick={() => {
      rows = rows.map((r) => ({ ...r, showPicker: false }));
    }}
    onkeydown={(e) => {
      if (e.key === "Escape") rows = rows.map((r) => ({ ...r, showPicker: false }));
    }}
  >
    <button onclick={handleCancel}>close</button>
  </form>
</dialog>
