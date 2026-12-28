// Central type exports

// API types
export type {
  TimestampFields,
  Project,
  Series,
  Book,
  ChapterSummary,
  Chapter,
  ChapterHistory,
  Edition,
  EditionChapterChange,
  EditionDiff,
  PublishBookStatus,
  Character,
  CharacterBookAppearance,
  CharacterFirstAppearance,
  Act,
  LoreFolder,
  LoreDocumentSummary,
  LoreDocument,
  CharacterWithRole,
  ChapterCharacter,
  BookCharacterRelationship,
  ListQueryParams,
  ProjectQueryParams,
  BookQueryParams,
  BatchChapterCharactersResponse,
  UploadProgressCallback,
  APIErrorResponse,
  ParsedChapterFile,
  ImportConflict,
  ConflictResolution,
  ResolvedConflict,
  ContentSearchMatch,
  ContentSearchResponse,
  ParsedCharacterEntry,
  CharacterMatchResult,
  CharacterImportAction,
  CharacterImportDecision,
} from "./api.types";

// State types
export type {
  ViewType,
  TabType,
  SortByType,
  GroupByType,
  ViewModeType,
  SidebarSectionType,
  FilterState,
  LoadingState,
  ErrorState,
  AppState,
  StoreListener,
  StoreUpdateFunction,
  StoreUpdate,
} from "./state.types";

// Timeline types
export type {
  RelationType,
  PrecisionType,
  ConfidenceLevel,
  TimelineEvent,
  TimelineChapterEntry,
  TimelineDayGroup,
  ChronologicalTimeline,
  BookTemporalSpan,
  TimelineFinding,
  TimelineConflicts,
  UnplacedChapter,
  RecalculationResult,
  ChapterTemporalMarker,
  TemporalMarkerInput,
} from "./timeline.types";

// Name registry types
export type { NameRegistryEntry } from "./name-registry.types";

// Wikilink types
export type {
  WikilinkContentType,
  WikilinkSourceType,
  WikilinkTargetLoreDocument,
  WikilinkTargetCharacter,
  WikilinkTargetChapter,
  WikilinkTargets,
  ResolvedWikilink,
} from "./wikilinks.types";

// Common types
export type {
  Config,
  RouteParams,
  RouteHandler,
  Route,
  APIError,
  HTTPMethod,
  RequestOptions,
  ModalOptions,
  StorageKey,
  ThemeName,
  HTMLElementOrNull,
  ElementSelector,
  EventHandler,
  AsyncEventHandler,
  ValidationResult,
} from "./common.types";
