// Common Type Definitions

/**
 * Configuration object structure
 */
export interface Config {
  API_BASE_URL: string;
  GRAPHQL_URL: string;
  MAX_IMAGE_SIZE: number;
  ALLOWED_IMAGE_TYPES: readonly string[];
  DEFAULT_PAGE_SIZE: number;
  DEFAULT_THEME: string;
  STORAGE_KEYS: {
    THEME: string;
    LAST_PROJECT: string;
    LAST_BOOK: string;
    PROJECTS_VIEW_MODE: string;
    PROJECTS_SORT_BY: string;
    PROJECTS_GROUP_BY: string;
    PROJECTS_COLLAPSED_ITEMS: string;
    CHARACTERS_SHOW_PORTRAITS: string;
    LORE_FOLDER_PREFIX: string;
  };
  VIEW_MODES: {
    GRID: string;
    MATRIX: string;
    OUTLINE: string;
  };
}

/**
 * Router route parameters
 */
export interface RouteParams {
  query?: Record<string, string>;
  [key: string]: string | Record<string, string> | undefined;
}

/**
 * Router route handler - may return a component result for mounting
 */
export type RouteHandler = (_params: RouteParams) => unknown | Promise<unknown>;

/**
 * Router route definition
 */
export interface Route {
  pattern: string | RegExp;
  handler: RouteHandler;
}

/**
 * API Client error class
 */
export interface APIError extends Error {
  status: number;
  statusText: string;
  data?: unknown;
}

/**
 * HTTP method types
 */
export type HTTPMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

/**
 * Request options for API client
 */
export interface RequestOptions {
  method: HTTPMethod;
  headers?: Record<string, string>;
  body?: BodyInit | null;
  signal?: AbortSignal;
}

/**
 * Modal configuration options
 */
export interface ModalOptions {
  title: string;
  content?: string;
  confirmText?: string;
  cancelText?: string;
  onConfirm?: () => void | Promise<void>;
  onCancel?: () => void;
  type?: "info" | "warning" | "error" | "success";
}

/**
 * Storage keys (typed)
 */
export type StorageKey = string;

/**
 * Theme names
 */
export type ThemeName = string;

/**
 * DOM utility types
 */
export type HTMLElementOrNull = HTMLElement | null;

export type ElementSelector = string | HTMLElement;

/**
 * Event handler types
 */
export type EventHandler<T extends Event = Event> = (_event: T) => void;

export type AsyncEventHandler<T extends Event = Event> = (_event: T) => Promise<void>;

/**
 * Validation result
 */
export interface ValidationResult {
  valid: boolean;
  error?: string;
}
