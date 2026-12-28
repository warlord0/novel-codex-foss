// State Management Type Definitions

import type { Project, Series, Book, Chapter, ChapterSummary, Character } from "./api.types";

/**
 * View types for navigation
 */
export type ViewType = "landing" | "projects" | "planner" | "home" | "404" | string;

/**
 * Tab types for project view
 */
export type TabType = "novels" | "series";

/**
 * Sort options for books/chapters
 */
export type SortByType = "date" | "title" | "wordCount";

/**
 * Group options for books
 */
export type GroupByType = "series" | "none";

/**
 * View mode for content display
 */
export type ViewModeType = "grid" | "matrix" | "outline";

/**
 * Sidebar section types
 */
export type SidebarSectionType = "characters" | "objects" | "lore" | "other";

/**
 * Filter state
 */
export interface FilterState {
  searchTerm: string;
  sortBy: SortByType;
  groupBy: GroupByType;
}

/**
 * Loading states for different resources
 */
export interface LoadingState {
  projects: boolean;
  books: boolean;
  chapters: boolean;
  characters: boolean;
  [key: string]: boolean;
}

/**
 * Error states
 */
export interface ErrorState {
  [key: string]: string | null;
}

/**
 * Main application state
 */
export interface AppState {
  // Navigation
  currentView: ViewType;
  currentTab: TabType;

  // Current Context
  currentProject: Project | null;
  currentSeries: Series | null;
  currentBook: Book | null;

  // Data
  projects: Project[];
  series: Series[];
  books: Book[];
  chapters: ChapterSummary[] | Chapter[];
  characters: Character[];

  // UI State
  filters: FilterState;
  viewMode: ViewModeType;
  sidebarSection: SidebarSectionType;

  // Loading States
  loading: LoadingState;

  // Error States
  errors: ErrorState;
}

/**
 * Store listener callback
 */
export type StoreListener = (_currentState: AppState, _previousState: AppState) => void;

/**
 * Store update function
 */
export type StoreUpdateFunction = (_currentState: AppState) => Partial<AppState>;

/**
 * Store update parameter
 */
export type StoreUpdate = Partial<AppState> | StoreUpdateFunction;
