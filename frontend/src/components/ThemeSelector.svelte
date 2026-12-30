<script lang="ts">
  import { onMount, tick } from "svelte";
  import CONFIG from "../js/config.ts";
  import type { ThemeName } from "../types/index.js";

  const themes: ThemeName[] = [
    "light",
    "dim",
    "dark",
    "tokyonight",
    "claude",
    "nord",
    "norddark",
    "harbour",
    "harbour-light",
    "kestrel",
    "kestrel-light",
    "orchid",
    "orchid-light",
    "rhubarb",
    "rhubarb-light",
    "thistle",
    "thistle-light",
  ];

  let activeTheme = $state(CONFIG.DEFAULT_THEME);

  onMount(() => {
    activeTheme = localStorage.getItem(CONFIG.STORAGE_KEYS.THEME) || CONFIG.DEFAULT_THEME;
  });

  let themeButton = $state<HTMLButtonElement>();

  function applyTheme(theme: string): void {
    activeTheme = theme;
    document.documentElement.dataset.theme = theme;
    localStorage.setItem(CONFIG.STORAGE_KEYS.THEME, theme);
  }

  // The new theme sweeps out in a circle from the theme button. Browsers without
  // view transitions, and people who ask for reduced motion, just get the switch.
  function setTheme(theme: string): void {
    if (
      !themeButton ||
      !document.startViewTransition ||
      matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      applyTheme(theme);
      return;
    }

    // Close the dropdown so it isn't part of the snapshot.
    (document.activeElement as HTMLElement | null)?.blur();

    const root = document.documentElement;
    const box = themeButton.getBoundingClientRect();
    const x = box.x + box.width / 2;
    const y = box.y + box.height / 2;
    const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));

    root.classList.add("theme-sweep");
    const transition = document.startViewTransition(async () => {
      applyTheme(theme);
      await tick();
    });
    void transition.ready.then(() =>
      root.animate(
        { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
        { duration: 600, easing: "ease-in-out", pseudoElement: "::view-transition-new(root)" }
      )
    );
    void transition.finished.finally(() => root.classList.remove("theme-sweep"));
  }
</script>

<div title="Change Theme" class="dropdown dropdown-end">
  <button
    bind:this={themeButton}
    tabindex="0"
    class="btn btn-ghost btn-sm gap-1.5 px-1.5"
    aria-label="Change theme"
  >
    <div
      class="bg-base-100 border-base-content/10 grid shrink-0 grid-cols-2 gap-0.5 rounded-md border p-1"
    >
      <div class="bg-base-content size-1 rounded-full"></div>
      <div class="bg-primary size-1 rounded-full"></div>
      <div class="bg-secondary size-1 rounded-full"></div>
      <div class="bg-accent size-1 rounded-full"></div>
    </div>
    <svg
      width="12px"
      height="12px"
      class="hidden h-3 w-3 fill-current opacity-60 sm:inline-block"
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 2048 2048"
    >
      <path d="M1799 349l242 241-1017 1017L7 590l242-241 775 775 775-775z"></path>
    </svg>
  </button>
  <div
    class="dropdown-content bg-base-200 text-base-content rounded-box top-px max-h-96 overflow-y-auto shadow-2xl mt-16"
  >
    <ul class="menu w-56 p-2">
      <li class="menu-title text-xs">Theme</li>
      {#each themes as theme (theme)}
        <li>
          <button class="theme-option gap-3 px-2" onclick={() => setTheme(theme)}>
            <div
              data-theme={theme}
              class="bg-base-100 grid shrink-0 grid-cols-2 gap-0.5 rounded-md p-1 shadow-xs"
            >
              <div class="bg-base-content size-1 rounded-full"></div>
              <div class="bg-primary size-1 rounded-full"></div>
              <div class="bg-secondary size-1 rounded-full"></div>
              <div class="bg-accent size-1 rounded-full"></div>
            </div>
            <div class="w-32 truncate">{theme}</div>
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="currentColor"
              class={["h-3 w-3 shrink-0", { invisible: activeTheme !== theme }]}
            >
              <path d="M20.285 2l-11.285 11.567-5.286-5.011-3.714 3.716 9 8.728 15-15.285z"></path>
            </svg>
          </button>
        </li>
      {/each}
    </ul>
  </div>
</div>
