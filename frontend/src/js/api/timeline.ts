// src/js/api/timeline.ts - Timeline computed views (GraphQL-backed; see
// archive/graphql-poc-proposal.md "Phase 14: Timeline computed
// views"). Chronological order, book spans, and unplaced chapters don't
// have their own standalone getX functions here -- TimelinePage.svelte,
// their only caller, gets them via getTimelinePageData's single combined
// query instead (Phase 15). getTimelineConflicts and recalculateTimeline
// stay standalone -- ChapterEditor.svelte and TimelinePage.svelte's own
// recalculate button call them independently of a full page load. Field
// selections mirror the full REST/Pydantic shape (no field-selection trim
// in this pass -- that's a separate later audit in this codebase's
// established practice, done once transport migration itself is verified).

import { graphqlRequest } from "./graphql-client.ts";
import { type GraphQLChapterTemporalMarker, MARKER_FIELDS, mapMarker } from "./temporal-markers.ts";
import { type GraphQLTimelineEvent, TIMELINE_EVENT_FIELDS, mapEvent } from "./timeline-events.ts";
import { type GraphQLProject, PROJECT_FIELDS, mapProject } from "./projects.ts";
import type {
  BookTemporalSpan,
  ChapterTemporalMarker,
  ChronologicalTimeline,
  Project,
  RecalculationResult,
  TimelineChapterEntry,
  TimelineConflicts,
  TimelineEvent,
  TimelineFinding,
  UnplacedChapter,
} from "../../types";

interface GraphQLTimelineChapterEntry {
  chapterId: string;
  bookId: string;
  bookTitle: string;
  chapterTitle: string;
  sequence: number;
  calculatedStartDay: number;
  calculatedEndDay: number | null;
  relationType: string;
  precision: string | null;
  confidence: string | null;
  source: string;
}

interface GraphQLTimelineDayGroup {
  day: number;
  chapters: GraphQLTimelineChapterEntry[];
}

interface GraphQLBookTemporalSpan {
  bookId: string;
  bookTitle: string;
  seriesNumber: number | null;
  startDay: number;
  endDay: number;
  placedChapterCount: number;
  totalChapterCount: number;
}

interface GraphQLTimelineFinding {
  chapterId: string;
  chapterTitle: string | null;
  type: string;
  message: string;
}

interface GraphQLTimelineConflicts {
  valid: boolean;
  errors: GraphQLTimelineFinding[];
  warnings: GraphQLTimelineFinding[];
}

interface GraphQLUnplacedChapterEntry {
  chapterId: string;
  bookId: string;
  bookTitle: string;
  chapterTitle: string;
  sequence: number;
  reason: string;
  calculationError: string | null;
}

interface GraphQLRecalculationResult {
  message: string;
  successCount: number;
  errorCount: number;
  errors: { chapterId: string; error: string }[];
}

const CHAPTER_ENTRY_FIELDS = `
  chapterId bookId bookTitle chapterTitle sequence calculatedStartDay
  calculatedEndDay relationType precision confidence source
`;

function mapChapterEntry(e: GraphQLTimelineChapterEntry): TimelineChapterEntry {
  return {
    chapter_id: Number(e.chapterId),
    book_id: Number(e.bookId),
    book_title: e.bookTitle,
    chapter_title: e.chapterTitle,
    sequence: e.sequence,
    calculated_start_day: e.calculatedStartDay,
    calculated_end_day: e.calculatedEndDay,
    relation_type: e.relationType as TimelineChapterEntry["relation_type"],
    precision: e.precision as TimelineChapterEntry["precision"],
    confidence: e.confidence as TimelineChapterEntry["confidence"],
    source: e.source,
  };
}

function mapFinding(f: GraphQLTimelineFinding): TimelineFinding {
  return {
    chapter_id: Number(f.chapterId),
    chapter_title: f.chapterTitle,
    type: f.type,
    message: f.message,
  };
}

/**
 * Get continuity findings for a project's timeline
 */
export async function getTimelineConflicts(projectId: number): Promise<TimelineConflicts> {
  const data = await graphqlRequest<{ timelineConflicts: GraphQLTimelineConflicts }>(
    `query TimelineConflicts($projectId: ID!) {
      timelineConflicts(projectId: $projectId) {
        valid
        errors { chapterId chapterTitle type message }
        warnings { chapterId chapterTitle type message }
      }
    }`,
    { projectId }
  );
  return {
    valid: data.timelineConflicts.valid,
    errors: data.timelineConflicts.errors.map(mapFinding),
    warnings: data.timelineConflicts.warnings.map(mapFinding),
  };
}

export interface TimelinePageData {
  project: Project;
  timeline: ChronologicalTimeline;
  markers: ChapterTemporalMarker[];
  events: TimelineEvent[];
  spans: BookTemporalSpan[];
  unplaced: UnplacedChapter[];
  conflicts: TimelineConflicts;
}

interface GraphQLTimelinePageData {
  project: GraphQLProject | null;
  chronologicalTimeline: GraphQLTimelineDayGroup[];
  temporalMarkers: GraphQLChapterTemporalMarker[];
  timelineEvents: GraphQLTimelineEvent[];
  bookTemporalSpans: GraphQLBookTemporalSpan[];
  unplacedChapters: GraphQLUnplacedChapterEntry[];
  timelineConflicts: GraphQLTimelineConflicts;
}

/**
 * Get everything TimelinePage.svelte needs for a project in one request --
 * project, chronological timeline, markers, events, book spans, unplaced
 * chapters, and conflicts. Replaces what used to be a 7-call Promise.all
 * (one per domain's own getX function) with a single GraphQL document
 * requesting all 7 top-level fields under one projectId scope -- the
 * round-trip-collapsing win this migration was weighed against and
 * deferred in Phase 12/13 (see archive/graphql-poc-proposal.md
 * "Phase 14: Timeline computed views"). Field selections and mapping
 * functions are reused directly from each domain's own module (projects.ts,
 * temporal-markers.ts, timeline-events.ts) rather than duplicated here, so
 * this can't silently drift from what each individual getX function
 * returns.
 */
export async function getTimelinePageData(projectId: number): Promise<TimelinePageData> {
  const data = await graphqlRequest<GraphQLTimelinePageData>(
    `query TimelinePageData($projectId: ID!) {
      project(id: $projectId) { ${PROJECT_FIELDS} }
      chronologicalTimeline(projectId: $projectId) {
        day chapters { ${CHAPTER_ENTRY_FIELDS} }
      }
      temporalMarkers(projectId: $projectId) { ${MARKER_FIELDS} }
      timelineEvents(projectId: $projectId) { ${TIMELINE_EVENT_FIELDS} }
      bookTemporalSpans(projectId: $projectId) {
        bookId bookTitle seriesNumber startDay endDay placedChapterCount totalChapterCount
      }
      unplacedChapters(projectId: $projectId) {
        chapterId bookId bookTitle chapterTitle sequence reason calculationError
      }
      timelineConflicts(projectId: $projectId) {
        valid
        errors { chapterId chapterTitle type message }
        warnings { chapterId chapterTitle type message }
      }
    }`,
    { projectId }
  );

  if (!data.project) {
    throw new Error(`Project ${projectId} not found`);
  }

  return {
    project: mapProject(data.project),
    timeline: {
      timeline: data.chronologicalTimeline.map((group) => ({
        day: group.day,
        chapters: group.chapters.map(mapChapterEntry),
      })),
    },
    markers: data.temporalMarkers.map(mapMarker),
    events: data.timelineEvents.map(mapEvent),
    spans: data.bookTemporalSpans.map((s) => ({
      book_id: Number(s.bookId),
      book_title: s.bookTitle,
      series_number: s.seriesNumber,
      start_day: s.startDay,
      end_day: s.endDay,
      placed_chapter_count: s.placedChapterCount,
      total_chapter_count: s.totalChapterCount,
    })),
    unplaced: data.unplacedChapters.map((u) => ({
      chapter_id: Number(u.chapterId),
      book_id: Number(u.bookId),
      book_title: u.bookTitle,
      chapter_title: u.chapterTitle,
      sequence: u.sequence,
      reason: u.reason,
      calculation_error: u.calculationError,
    })),
    conflicts: {
      valid: data.timelineConflicts.valid,
      errors: data.timelineConflicts.errors.map(mapFinding),
      warnings: data.timelineConflicts.warnings.map(mapFinding),
    },
  };
}

/**
 * Re-run the timeline solver across the whole project
 */
export async function recalculateTimeline(projectId: number): Promise<RecalculationResult> {
  const data = await graphqlRequest<{ recalculateTimeline: GraphQLRecalculationResult }>(
    `mutation RecalculateTimeline($projectId: ID!) {
      recalculateTimeline(projectId: $projectId) {
        message successCount errorCount errors { chapterId error }
      }
    }`,
    { projectId }
  );
  const result = data.recalculateTimeline;
  return {
    message: result.message,
    success_count: result.successCount,
    error_count: result.errorCount,
    errors: result.errors.map((e) => ({ chapter_id: Number(e.chapterId), error: e.error })),
  };
}
