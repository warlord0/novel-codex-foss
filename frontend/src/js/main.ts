// src/js/main.ts - Application entry point

// Import CSS for Vite to process
import "../css/main.css";

import { mount } from "svelte";
import { router } from "./router.ts";
import CONFIG from "./config.ts";
import { showError } from "./utils/notifications.ts";
import ThemeSelector from "../components/ThemeSelector.svelte";
import SearchPalette from "../components/SearchPalette.svelte";
import AccountModal from "../components/AccountModal.svelte";
import LoginGate from "../components/LoginGate.svelte";
import { appState } from "./state/app-state.svelte.ts";

/**
 * Hide the navbar when scrolling down, reveal when scrolling up.
 */
function initScrollBehavior(): void {
  const nav = document.querySelector("nav.navbar") as HTMLElement | null;
  if (!nav) return;

  let lastScrollY = window.scrollY;

  window.addEventListener(
    "scroll",
    () => {
      const currentScrollY = window.scrollY;
      if (currentScrollY > lastScrollY && currentScrollY > 60) {
        nav.classList.add("nav-hidden");
      } else if (currentScrollY < lastScrollY) {
        nav.classList.remove("nav-hidden");
      }
      lastScrollY = currentScrollY;
    },
    { passive: true }
  );
}

/**
 * Initialize application
 */
function init(): void {
  console.log("🚀 Novel Codex initializing...");

  // Mount theme selector Svelte component
  const themeSelectorContainer = document.getElementById("theme-selector-container");
  if (themeSelectorContainer) {
    mount(ThemeSelector, { target: themeSelectorContainer });
  }

  const accountContainer = document.getElementById("account-container");
  if (accountContainer) {
    mount(AccountModal, { target: accountContainer });
  }

  // Covers the app with a login form whenever there is no valid session
  mount(LoginGate, { target: document.body });

  // Mount the global search palette (Ctrl+K) at body level so it overlays any page
  mount(SearchPalette, { target: document.body });

  initScrollBehavior();

  // Suppress ResizeObserver errors (benign errors from rapid DOM changes)
  const resizeObserverErrFilter = (err: Error | string) => {
    const errMsg = typeof err === "string" ? err : err.message;
    return errMsg?.includes("ResizeObserver") ?? false;
  };

  // Override console.error to filter ResizeObserver errors
  const originalConsoleError = console.error;
  console.error = (...args: unknown[]) => {
    const first = args[0];
    if ((typeof first === "string" || first instanceof Error) && resizeObserverErrFilter(first)) {
      return; // Suppress ResizeObserver errors
    }
    originalConsoleError.apply(console, args);
  };

  // Set up global error handler
  globalThis.addEventListener("error", (event) => {
    // Suppress benign ResizeObserver errors
    if (event.message?.includes("ResizeObserver loop")) {
      event.preventDefault();
      return;
    }

    console.error("Global error:", {
      error: event.error,
      message: event.message,
      filename: event.filename,
      lineno: event.lineno,
      colno: event.colno,
      stack: event.error?.stack,
    });

    // Show user-friendly notification
    const errorMessage = event.error?.message || event.message || "An unexpected error occurred";
    showError(`Error: ${errorMessage}`, 10000);

    // Don't prevent default for critical errors
    // event.preventDefault();
  });

  globalThis.addEventListener("unhandledrejection", (event) => {
    console.error("Unhandled promise rejection:", {
      reason: event.reason,
      promise: event.promise,
      stack: event.reason?.stack,
    });

    // Show user-friendly notification
    const errorMessage =
      event.reason?.message || String(event.reason) || "An unexpected error occurred";
    showError(`Promise Error: ${errorMessage}`, 10000);

    // Prevent default browser unhandled rejection warning
    event.preventDefault();
  });

  // Initial view will be rendered by router
  console.log("✅ Application initialized");

  // Development mode information
  if (import.meta.env.DEV) {
    console.log("🔧 Development mode enabled");
    console.log("🛠️  Vite Inspector enabled:");
    console.log("   • Visit http://localhost:5173/__inspect/ to inspect component transforms");
    console.log("   • Hold Shift and click any element to open its component source");
    console.log("");
    console.log("📝 Note: Official Svelte DevTools don't support Svelte 5 yet");
    console.log("   Issue: https://github.com/sveltejs/svelte-devtools/issues/193");
  }

  // HMR support for Vite
  if (import.meta.hot) {
    import.meta.hot.accept(() => {
      console.log("🔥 HMR update");
    });
  }
}

// Start application when DOM is ready
if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}

// Export for debugging in console
declare global {
  var APP: Record<string, unknown>;
}
globalThis.APP = {
  appState,
  router,
  config: CONFIG,
};
