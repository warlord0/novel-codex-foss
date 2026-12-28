// src/js/router.ts - Hash-based routing system

import { mount } from "svelte";
import ProjectsPage from "../components/pages/ProjectsPage.svelte";
import PlannerPage from "../components/pages/PlannerPage.svelte";
import TimelinePage from "../components/pages/TimelinePage.svelte";
import NameRegistryPage from "../components/pages/NameRegistryPage.svelte";
import BookLoaderDemoPage from "../components/pages/BookLoaderDemoPage.svelte";
import type { RouteHandler, RouteParams } from "../types";
import { appState } from "./state/app-state.svelte.ts";

interface RouteResult {
  component: Parameters<typeof mount>[0];
  props?: Record<string, unknown>;
}

function isRouteResult(result: unknown): result is RouteResult {
  return !!result && typeof result === "object" && "component" in result;
}

interface ParsedRoute {
  path: string;
  params: string[];
  query: Record<string, string>;
}

interface MatchedRoute {
  handler: RouteHandler;
  params: RouteParams;
}

type CleanupFunction = (() => void) | void | undefined;

class Router {
  private readonly routes: Map<string, RouteHandler>;
  private currentRoute: ParsedRoute | null;
  private currentPattern: string | null;
  private cleanup: CleanupFunction;
  private currentComponent: ReturnType<typeof mount> | null;

  constructor() {
    this.routes = new Map();
    this.currentRoute = null;
    this.currentPattern = null;
    this.cleanup = undefined;
    this.currentComponent = null;

    // Bind event listeners
    globalThis.addEventListener("hashchange", () => this.handleRouteChange());
    globalThis.addEventListener("load", () => this.handleRouteChange());
  }

  /**
   * Register a route
   */
  register(path: string, handler: RouteHandler): void {
    this.routes.set(path, handler);
  }

  /**
   * Parse the current hash and extract route and params
   */
  parseHash(): ParsedRoute {
    let hash = globalThis.location.hash.slice(1) || "";

    // Remove query string from hash
    const queryIndex = hash.indexOf("?");
    if (queryIndex !== -1) {
      hash = hash.substring(0, queryIndex);
    }

    const parts = hash.split("/").filter(Boolean);
    const path = parts[0] || "";
    const params = parts.slice(1);

    return {
      path,
      params,
      query: this.parseQuery(),
    };
  }

  /**
   * Parse query string from hash
   */
  parseQuery(): Record<string, string> {
    const hashParts = globalThis.location.hash.split("?");
    if (hashParts.length < 2) return {};

    const queryString = hashParts[1];
    const params = new URLSearchParams(queryString);
    const query: Record<string, string> = {};

    for (const [key, value] of params) {
      query[key] = value;
    }

    return query;
  }

  /**
   * Match current hash against registered routes
   */
  matchRoute(parsed: ParsedRoute): MatchedRoute | null {
    for (const [pattern, handler] of this.routes) {
      const match = this.matchPattern(pattern, parsed.path, parsed.params);
      if (match) {
        return { handler, params: match };
      }
    }
    return null;
  }

  /**
   * Match a route pattern against path and params
   */
  matchPattern(pattern: string, path: string, params: string[]): RouteParams | null {
    const patternParts = pattern.split("/");
    const pathParts = [path, ...params];

    if (patternParts.length !== pathParts.length) {
      return null;
    }

    const extractedParams: RouteParams = {};

    for (let i = 0; i < patternParts.length; i++) {
      const patternPart = patternParts[i];
      const pathPart = pathParts[i];

      // Check for parameter (starts with :)
      if (patternPart?.startsWith(":")) {
        const paramName = patternPart.slice(1);
        extractedParams[paramName] = pathPart ?? "";
      } else if (patternPart !== pathPart) {
        // Exact match required for non-parameter parts
        return null;
      }
    }

    return extractedParams;
  }

  private unmountComponent() {
    if (this.currentComponent && typeof this.currentComponent.destroy === "function") {
      this.currentComponent.destroy();
      this.currentComponent = null;
    }
    const app = document.getElementById("app");
    if (app) app.innerHTML = "";
  }

  /**
   * Handle route changes
   */
  async handleRouteChange(): Promise<void> {
    this.unmountComponent();

    // Run cleanup from previous route
    if (typeof this.cleanup === "function") {
      this.cleanup();
      this.cleanup = undefined;
    }

    const parsed = this.parseHash();
    const matched = this.matchRoute(parsed);

    if (matched) {
      // Only scroll to top when navigating to a different page (pattern change)
      if (matched.handler !== this.routes.get(this.currentPattern ?? "")) {
        window.scrollTo(0, 0);
      }
      this.currentPattern =
        [...this.routes.keys()].find((k) => this.routes.get(k) === matched.handler) ?? null;
      this.currentRoute = parsed;
      // The handler might return a cleanup function
      const handlerResult = await matched.handler({
        ...matched.params,
        query: parsed.query,
      });

      if (typeof handlerResult === "function") {
        this.cleanup = handlerResult as () => void;
      } else if (isRouteResult(handlerResult)) {
        const app = document.getElementById("app");
        if (app) {
          this.currentComponent = mount(handlerResult.component, {
            target: app,
            props: handlerResult.props ?? {},
          });
        }
      }
    } else {
      // No match found, redirect to default route
      console.warn(`No route matched for: ${parsed.path}`);
      this.navigate("");
    }
  }

  /**
   * Navigate to a new route
   */
  navigate(path: string, query: Record<string, string> = {}): void {
    let hash = `#/${path}`;

    const queryString = new URLSearchParams(query).toString();
    if (queryString) {
      hash += `?${queryString}`;
    }

    globalThis.location.hash = hash;
  }

  /**
   * Go back in history
   */
  back(): void {
    globalThis.history.back();
  }

  /**
   * Get current route information
   */
  getCurrentRoute(): ParsedRoute | null {
    return this.currentRoute;
  }
}

// Create singleton router instance
export const router = new Router();

// Register default routes
router.register("", () => {
  console.log("Route: Landing page - redirecting to projects");
  router.navigate("projects");
});

router.register("projects", () => {
  console.log("Route: Projects page");
  appState.currentView = "projects";
  return { component: ProjectsPage };
});

// Project story-time timeline (Gantt)
router.register("timeline/:projectId", ({ projectId }) => {
  console.log(`Route: Timeline ${projectId}`);
  appState.currentView = "projects";
  return {
    component: TimelinePage,
    props: {
      projectId: Number.parseInt(typeof projectId === "string" ? projectId : "0"),
    },
  };
});

// Book loader animation demo — sizes and surfaces, recolors with the active theme
router.register("loader-demo", () => {
  console.log("Route: Book loader demo");
  return { component: BookLoaderDemoPage };
});

// Character name registry — catching accidental name reuse across the series
router.register("name-registry/:projectId", ({ projectId }) => {
  console.log(`Route: Name registry ${projectId}`);
  appState.currentView = "projects";
  return {
    component: NameRegistryPage,
    props: {
      projectId: Number.parseInt(typeof projectId === "string" ? projectId : "0"),
    },
  };
});

// Book planner with tab parameter
router.register("book/:bookId/:tab", async ({ bookId, tab }) => {
  console.log(`Route: Book planner ${bookId}, tab: ${tab}`);
  appState.currentView = "planner";
  return {
    component: PlannerPage,
    props: {
      bookId: Number.parseInt(typeof bookId === "string" ? bookId : "0"),
      initialTab: typeof tab === "string" ? tab : "plan",
    },
  };
});

// Book planner without tab (defaults to "plan")
router.register("book/:bookId", async ({ bookId }) => {
  console.log(`Route: Book planner ${bookId}`);
  appState.currentView = "planner";
  return {
    component: PlannerPage,
    props: {
      bookId: Number.parseInt(typeof bookId === "string" ? bookId : "0"),
      initialTab: "plan",
    },
  };
});

export default router;
