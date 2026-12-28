<script lang="ts">
  import { onMount } from "svelte";

  let {
    value = $bindable(""),
    placeholder = "Folder name...",
    class: className = "",
    onSave,
    onCancel,
  }: {
    value?: string;
    placeholder?: string;
    class?: string;
    onSave: () => void;
    onCancel: () => void;
  } = $props();

  let inputEl: HTMLInputElement;
  onMount(() => {
    inputEl.focus();
    inputEl.select();
  });

  function handleKeydown(e: KeyboardEvent) {
    if (e.key === "Enter") {
      onSave();
    } else if (e.key === "Escape") {
      onCancel();
    }
  }
</script>

<!-- A direct child of a menu <li>, so daisyUI gives it the same box as a folder row.
     The bg and text classes keep it from turning dark while clicked. -->
<div
  class={[
    "grid-cols-[minmax(0,1fr)_auto_auto] cursor-auto bg-base-300 text-base-content",
    className,
  ]}
>
  <input
    type="text"
    class="w-full min-w-0 outline-none"
    aria-label="Folder name"
    {placeholder}
    bind:this={inputEl}
    bind:value
    onkeydown={handleKeydown}
  />

  <!-- h-[1lh] keeps the buttons from making the row taller -->
  <button class="btn btn-ghost btn-xs btn-square h-[1lh] min-h-0" onclick={onSave} title="Save">
    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
    </svg>
  </button>
  <button class="btn btn-ghost btn-xs btn-square h-[1lh] min-h-0" onclick={onCancel} title="Cancel">
    <svg class="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path
        stroke-linecap="round"
        stroke-linejoin="round"
        stroke-width="2"
        d="M6 18L18 6M6 6l12 12"
      />
    </svg>
  </button>
</div>
