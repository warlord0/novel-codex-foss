<script lang="ts">
  import type { Character } from "../types/index.js";
  import { stripMarkdown } from "../utils/formatting.js";
  import { uploadCharacterPortrait } from "../js/api/characters.ts";
  import { showNotification } from "../js/utils/notifications.ts";
  import CONFIG from "../js/config.ts";
  import BookLoader from "./BookLoader.svelte";

  const {
    character,
    role = "other",
    isFavourite = false,
    showPortraits = true,
    isInBook = true,
    showAllCharacters = false,
    onView,
    onEdit,
    onRemove,
    onDelete,
    onDescriptionClick,
    onRoleChange,
  }: {
    character: Character;
    role?: string;
    isFavourite?: boolean;
    showPortraits?: boolean;
    isInBook?: boolean;
    showAllCharacters?: boolean;
    onView: (characterId: number) => void;
    onEdit: (characterId: number) => void;
    onRemove: (characterId: number) => void;
    onDelete: (characterId: number) => void;
    onDescriptionClick: (characterId: number) => void;
    onRoleChange: (characterId: number, newRole: string) => void;
  } = $props();

  // Local portrait override — set after a successful drop upload so the card
  // updates immediately without waiting for the parent to refresh.
  let uploadedPortraitImage = $state<string | null>(null);
  let portraitUploading = $state(false);
  let dragCounter = $state(0);

  const displayPortraitImage = $derived(uploadedPortraitImage ?? character.portrait_image);
  const portraitUrl = $derived(
    displayPortraitImage
      ? `${CONFIG.API_BASE_URL.replace("/api/v1", "")}/${displayPortraitImage}`
      : null
  );
  const portraitX = $derived(character.portrait_x ?? 50);
  const portraitY = $derived(character.portrait_y ?? 20);
  const portraitZoom = $derived(character.portrait_zoom ?? 1.0);
  const isDragOver = $derived(dragCounter > 0);

  // Common titles to remove
  const titles = [
    "Dr.",
    "Mr.",
    "Mrs.",
    "Ms.",
    "Miss",
    "Sir",
    "Lord",
    "Lady",
    "Colonel",
    "Captain",
    "Major",
    "General",
    "Professor",
    "Prof.",
    "Rev.",
    "Father",
    "Sister",
    "Brother",
  ];

  function getInitials(name: string): string {
    if (name.includes(",")) {
      const parts: string[] = name.split(",").map((p) => p.trim());
      if (parts.length >= 2) {
        const surname: string = parts[0] ?? "";
        const forenames: string[] = parts[1]?.split(/\s+/)?.filter((p) => p.length > 0) ?? ["?"];
        if (surname.length > 0 && forenames.length > 0) {
          let forename: string = forenames[0] ?? "";
          for (const title of titles) {
            const regex = new RegExp(`^${title}$`, "i");
            if (regex.test(forename) && forenames.length > 1) {
              forename = forenames[1] ?? "?";
              break;
            }
          }
          return ((surname[0] ?? "") + (forename[0] ?? "")).toUpperCase();
        }
      }
    }

    let cleanName = name;
    for (const title of titles) {
      const regex = new RegExp(`^${title}\\s+`, "i");
      cleanName = cleanName.replace(regex, "");
    }

    const parts = cleanName
      .trim()
      .split(/\s+/)
      .filter((p) => p.length > 0);

    if (parts.length === 0) {
      return "??";
    } else if (parts.length === 1) {
      return parts[0]?.substring(0, 2).toUpperCase() ?? "?";
    } else {
      const surname: string = parts[parts.length - 1] ?? "";
      const forename: string = parts[0] ?? "";
      return ((surname[0] ?? "") + (forename[0] ?? "")).toUpperCase();
    }
  }

  const initials = $derived(getInitials(character.name));
  const roleAvatarClass = $derived(getRoleAvatarClass(role));
  const roleBadgeClass = $derived(getRoleBadgeClass(role));
  const hasDescription = $derived(character.description && character.description.trim());

  function getRoleAvatarClass(role: string): string {
    switch (role.toLowerCase()) {
      case "protagonist":
        return "bg-success text-success-content";
      case "antagonist":
        return "bg-error text-error-content";
      case "supporting":
        return "bg-secondary text-secondary-content";
      default:
        return "bg-neutral text-neutral-content";
    }
  }

  function getRoleBadgeClass(role: string): string {
    switch (role.toLowerCase()) {
      case "protagonist":
        return "badge-success";
      case "antagonist":
        return "badge-error";
      case "supporting":
        return "badge-secondary";
      default:
        return "badge-ghost";
    }
  }

  function handleRoleChange(newRole: string) {
    if (newRole !== role) {
      onRoleChange(character.id, newRole);
    }
  }

  function onDragEnter(e: DragEvent) {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault();
    dragCounter++;
  }

  function onDragOver(e: DragEvent) {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
  }

  function onDragLeave() {
    dragCounter = Math.max(0, dragCounter - 1);
  }

  async function onDrop(e: DragEvent) {
    e.preventDefault();
    dragCounter = 0;

    const file = e.dataTransfer?.files?.[0];
    if (!file || !["image/jpeg", "image/png", "image/webp"].includes(file.type)) return;

    portraitUploading = true;
    try {
      const result = await uploadCharacterPortrait(character.id, file);
      uploadedPortraitImage = result.portrait_image;
    } catch {
      showNotification("Failed to upload portrait", "error");
    } finally {
      portraitUploading = false;
    }
  }
</script>

<div
  role="article"
  class={[
    "card bg-base-100 border shadow-xs hover:shadow-md card-lift character-drop-zone",
    {
      "border-primary": isDragOver,
      "ring-2": isDragOver,
      "ring-primary": isDragOver,
      "border-primary/40": !isDragOver && showAllCharacters && isInBook,
      "border-base-300": !isDragOver && !(showAllCharacters && isInBook),
    },
  ]}
  data-character-id={character.id}
  ondragenter={onDragEnter}
  ondragover={onDragOver}
  ondragleave={onDragLeave}
  ondrop={onDrop}
>
  <!-- Portrait image -->
  {#if showPortraits && (portraitUrl || isDragOver)}
    <div class="portrait-container rounded-t-box overflow-hidden relative">
      {#if portraitUrl}
        <img
          src={portraitUrl}
          alt={character.name}
          class="portrait-img"
          style="object-position: {portraitX}% {portraitY}%; transform: scale({portraitZoom}); transform-origin: {portraitX}% {portraitY}%;"
        />
      {:else}
        <div class="w-full h-full bg-base-200"></div>
      {/if}

      <!-- Drop overlay -->
      {#if isDragOver}
        <div class="absolute inset-0 bg-primary/20 flex items-center justify-center">
          <div
            class="bg-base-100/90 rounded-lg px-3 py-2 text-sm font-medium text-primary flex items-center gap-2"
          >
            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                stroke-linecap="round"
                stroke-linejoin="round"
                stroke-width="2"
                d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12"
              />
            </svg>
            Drop to set portrait
          </div>
        </div>
      {/if}

      <!-- Upload spinner -->
      {#if portraitUploading}
        <div class="absolute inset-0 bg-base-100/60 flex items-center justify-center">
          <BookLoader size={40} />
        </div>
      {/if}
    </div>
  {/if}

  <div class="card-body p-4">
    <!-- Header: avatar (no portrait) | name | actions -->
    <div class="flex items-center gap-2 mb-2">
      {#if !showPortraits || !portraitUrl}
        <div class="avatar avatar-placeholder shrink-0">
          <div class="{roleAvatarClass} rounded-full w-10 h-10">
            <span class="text-sm">{initials}</span>
          </div>
        </div>
      {/if}

      <div class="flex-1 min-w-0">
        <h3 class="font-semibold text-base truncate">
          {#if isFavourite}
            <svg
              class="w-3.5 h-3.5 inline-block text-warning mr-0.5 mb-0.5"
              fill="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"
              />
            </svg>
          {/if}
          {character.name}
        </h3>
      </div>

      <!-- Actions dropdown -->
      <div class="dropdown dropdown-end shrink-0">
        <button tabindex="0" class="btn btn-xs btn-ghost btn-square" title="Actions">
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M12 6.75a.75.75 0 110-1.5.75.75 0 010 1.5zM12 12.75a.75.75 0 110-1.5.75.75 0 010 1.5zM12 18.75a.75.75 0 110-1.5.75.75 0 010 1.5z"
            />
          </svg>
        </button>
        <ul class="dropdown-content z-[1] menu p-2 shadow-lg bg-base-200 rounded-box w-52">
          <li>
            <button onclick={() => onView(character.id)}>
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z"
                />
              </svg>
              View Character
            </button>
          </li>
          <li>
            <button onclick={() => onEdit(character.id)}>
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931zm0 0L19.5 7.125M18 14v4.75A2.25 2.25 0 0115.75 21H5.25A2.25 2.25 0 013 18.75V8.25A2.25 2.25 0 015.25 6H10"
                />
              </svg>
              Edit Character
            </button>
          </li>
          {#if isInBook}
            <li class="divider my-1"></li>
            <li class="menu-title"><span class="text-xs">Change Role</span></li>
            <li>
              <button
                onclick={() => handleRoleChange("protagonist")}
                class={{ "font-semibold": role === "protagonist" }}
              >
                <span class="badge badge-xs badge-success"></span>
                Protagonist
                {#if role === "protagonist"}<span class="ml-auto">✓</span>{/if}
              </button>
            </li>
            <li>
              <button
                onclick={() => handleRoleChange("antagonist")}
                class={{ "font-semibold": role === "antagonist" }}
              >
                <span class="badge badge-xs badge-error"></span>
                Antagonist
                {#if role === "antagonist"}<span class="ml-auto">✓</span>{/if}
              </button>
            </li>
            <li>
              <button
                onclick={() => handleRoleChange("supporting")}
                class={{ "font-semibold": role === "supporting" }}
              >
                <span class="badge badge-xs badge-secondary"></span>
                Supporting
                {#if role === "supporting"}<span class="ml-auto">✓</span>{/if}
              </button>
            </li>
            <li>
              <button
                onclick={() => handleRoleChange("minor")}
                class={{ "font-semibold": role === "minor" }}
              >
                <span class="badge badge-xs badge-ghost"></span>
                Minor
                {#if role === "minor"}<span class="ml-auto">✓</span>{/if}
              </button>
            </li>
            <li>
              <button
                onclick={() => handleRoleChange("character")}
                class={{ "font-semibold": role === "character" }}
              >
                <span class="badge badge-xs badge-ghost"></span>
                Character
                {#if role === "character"}<span class="ml-auto">✓</span>{/if}
              </button>
            </li>
            <li class="divider my-1"></li>
            <li>
              <button onclick={() => onRemove(character.id)}>
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M6 18L18 6M6 6l12 12"
                  />
                </svg>
                Remove from Book
              </button>
            </li>
          {/if}
          <li>
            <button class="text-error" onclick={() => onDelete(character.id)}>
              <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M14.74 9l-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 01-2.244 2.077H8.084a2.25 2.25 0 01-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 00-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 013.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 00-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 00-7.5 0"
                />
              </svg>
              Delete Permanently
            </button>
          </li>
        </ul>
      </div>
    </div>

    <!-- Role -->
    <div class="flex flex-wrap gap-1 mb-2">
      <span class="badge badge-sm {roleBadgeClass}">{role}</span>
    </div>

    <!-- Description -->
    <div
      role="button"
      tabindex="0"
      class="text-sm text-base-content/70 line-clamp-3 cursor-pointer hover:text-base-content transition-colors"
      onclick={() => onDescriptionClick(character.id)}
      onkeydown={(e) => {
        if (e.key === "Enter" || e.key === " ") onDescriptionClick(character.id);
      }}
    >
      {#if hasDescription}
        {stripMarkdown(character.description || "")}
      {:else}
        <span class="italic">No description</span>
      {/if}
    </div>
  </div>
</div>

<style>
  .portrait-container {
    position: relative;
    width: 100%;
    aspect-ratio: 3 / 4;
  }

  .portrait-img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }

  .drop-hint {
    font-size: 0.65rem;
  }
</style>
