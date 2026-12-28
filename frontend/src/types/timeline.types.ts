// src/types/timeline.types.ts - Temporal timeline system types

export type RelationType =
  | "ABSOLUTE"
  | "AFTER_PREVIOUS"
  | "AFTER_CHAPTER"
  | "AFTER_EVENT"
  | "CONCURRENT"
  | "FLASHBACK";

export type PrecisionType = "EXACT" | "APPROXIMATE" | "VAGUE";

export type ConfidenceLevel = "HIGH" | "MEDIUM" | "LOW";

/**
 * Only id/name/calculatedDay/isAnchor/sourceChapterId -- project_id/
 * series_id/description/created_at/updated_at are fetched-but-unused by
 * TimelinePage.svelte, the only consumer (grep-verified), so they're not
 * part of this type or the GraphQL selection that populates it (see
 * timeline-events.ts). The backend's own GraphQL schema type keeps the
 * full REST shape -- MCP's create/update handlers need it.
 */
export interface TimelineEvent {
  id: number;
  name: string;
  calculated_day: number | null;
  is_anchor: boolean;
  source_chapter_id: number | null;
}

export interface TimelineChapterEntry {
  chapter_id: number;
  book_id: number;
  book_title: string;
  chapter_title: string;
  sequence: number;
  calculated_start_day: number;
  calculated_end_day: number | null;
  relation_type: RelationType;
  precision: PrecisionType | null;
  confidence: ConfidenceLevel | null;
  source: string;
}

export interface TimelineDayGroup {
  day: number;
  chapters: TimelineChapterEntry[];
}

export interface ChronologicalTimeline {
  timeline: TimelineDayGroup[];
}

export interface BookTemporalSpan {
  book_id: number;
  book_title: string;
  series_number: number | null;
  start_day: number;
  end_day: number;
  placed_chapter_count: number;
  total_chapter_count: number;
}

export interface TimelineFinding {
  chapter_id: number;
  chapter_title: string | null;
  type: string;
  message: string;
}

export interface TimelineConflicts {
  valid: boolean;
  errors: TimelineFinding[];
  warnings: TimelineFinding[];
}

export interface UnplacedChapter {
  chapter_id: number;
  book_id: number;
  book_title: string;
  chapter_title: string;
  sequence: number;
  reason: string;
  calculation_error: string | null;
}

export interface RecalculationResult {
  message: string;
  success_count: number;
  error_count: number;
  errors: { chapter_id: number; error: string }[];
}

/** Payload for creating/updating a marker from the timespan editor */
export interface TemporalMarkerInput {
  temporal_relation?: string | null;
  relation_type: RelationType;
  relation_target_chapter_id?: number | null;
  relation_target_event_id?: number | null;
  duration_value?: number | null;
  duration_unit?: string | null;
  chapter_duration_value?: number | null;
  chapter_duration_unit?: string | null;
  precision?: PrecisionType | null;
  confidence?: ConfidenceLevel | null;
  evidence_quote?: string | null;
  source?: string;
  notes?: string | null;
  clear_relation_target?: boolean;
}

/**
 * Only the fields ChapterEditor.svelte/TimespanEditorModal.svelte/
 * TimelinePage.svelte actually read (grep-verified) -- bookId/projectId/
 * seriesId/relationTargetEventId/duration/precision/confidence/source/
 * calculatedEndDay/calculationError/createdAt/updatedAt are
 * fetched-but-unused, so they're not part of this type or the GraphQL
 * selection that populates it (see temporal-markers.ts). The backend's
 * own ChapterTemporalMarker GraphQL type keeps the full REST shape --
 * MCP's set_chapter_temporal_marker needs it -- only this frontend type
 * is trimmed.
 */
export interface ChapterTemporalMarker {
  id: number;
  chapter_id: number;
  temporal_relation: string | null;
  relation_type: RelationType;
  relation_target_chapter_id: number | null;
  duration_value: number | null;
  duration_unit: string | null;
  chapter_duration_value: number | null;
  chapter_duration_unit: string | null;
  evidence_quote: string | null;
  calculated_start_day: number | null;
  notes: string | null;
}
