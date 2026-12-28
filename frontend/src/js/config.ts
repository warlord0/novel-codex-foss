// src/js/config.ts - Application configuration and constants

import type { Config } from "../types";

export const CONFIG: Readonly<Config> = {
  // API Configuration
  // Uses Vite proxy: /api -> http://api:8000/api
  API_BASE_URL: import.meta.env.VITE_API_BASE_URL || "/api/v1",

  // GraphQL (Lore) -- see archive/graphql-poc-proposal.md.
  // Trailing slash matters: POST /graphql (no slash) 307-redirects to
  // /graphql/ (Starlette Mount behavior), an extra round trip fetch()
  // would otherwise pay silently on every call.
  GRAPHQL_URL: "/graphql/",

  // Upload Configuration (must match backend limits)
  MAX_IMAGE_SIZE: 10 * 1024 * 1024, // 10MB (matches backend MAX_FILE_SIZE)
  ALLOWED_IMAGE_TYPES: ["image/jpeg", "image/png", "image/webp"],

  // Pagination
  DEFAULT_PAGE_SIZE: 20,

  // Local Storage Keys
  STORAGE_KEYS: {
    THEME: "novelcodex-theme",
    LAST_PROJECT: "novelcodex-last-project",
    LAST_BOOK: "novelcodex-last-book",
    PROJECTS_VIEW_MODE: "novelcodex-projects-view-mode",
    PROJECTS_SORT_BY: "novelcodex-projects-sort-by",
    PROJECTS_GROUP_BY: "novelcodex-projects-group-by",
    PROJECTS_COLLAPSED_ITEMS: "novelcodex-projects-collapsed-items",
    CHARACTERS_SHOW_PORTRAITS: "novelcodex-characters-show-portraits",
    LORE_FOLDER_PREFIX: "novelcodex-lore-folder-", // + book id
  },

  // View Modes
  VIEW_MODES: {
    GRID: "grid",
    MATRIX: "matrix",
    OUTLINE: "outline",
  },

  // Default Theme
  DEFAULT_THEME: "nord",
} as const;

export default CONFIG;
