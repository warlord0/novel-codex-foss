// src/js/api/temporal-markers.ts - Chapter temporal marker CRUD
// (GraphQL-backed; see archive/graphql-poc-proposal.md
// "Phase 12" temporal markers bite). Split out of timeline.ts as its own
// domain file -- create/update/delete plus the chapter-scoped single
// lookup live here; the project-scoped list TimelinePage.svelte needs no
// longer has its own standalone getX function (removed in Phase 15) --
// timeline.ts's getTimelinePageData imports MARKER_FIELDS/mapMarker from
// here directly and selects the same fields as part of its one combined
// query.
//
// Field selection covers the union of what every consumer actually reads
// (grep-verified) -- bookId/projectId/seriesId/relationTargetEventId/
// duration/precision/confidence/source/calculatedEndDay/
// calculationError/createdAt/updatedAt are fetched-but-unused by every
// frontend consumer, so they're dropped from both the selection and the
// ChapterTemporalMarker TS type (unlike NameRegistryEntry/
// ChapterTemporalMarker's own GraphQL schema type, which keeps the full
// REST shape for MCP's pass-through need -- see schema.graphql).

import { graphqlRequest } from "./graphql-client.ts";
import type { ChapterTemporalMarker, TemporalMarkerInput } from "../../types";

export interface GraphQLChapterTemporalMarker {
  id: string;
  chapterId: string;
  relationType: string;
  relationTargetChapterId: string | null;
  durationValue: number | null;
  durationUnit: string | null;
  chapterDurationValue: number | null;
  chapterDurationUnit: string | null;
  temporalRelation: string | null;
  evidenceQuote: string | null;
  notes: string | null;
  calculatedStartDay: number | null;
}

// Exported so timeline.ts's combined getTimelinePageData query can select
// the exact same fields without duplicating (and risking drift from) this
// list.
export const MARKER_FIELDS = `
  id chapterId relationType relationTargetChapterId durationValue durationUnit
  chapterDurationValue chapterDurationUnit temporalRelation evidenceQuote notes
  calculatedStartDay
`;

export function mapMarker(m: GraphQLChapterTemporalMarker): ChapterTemporalMarker {
  return {
    id: Number(m.id),
    chapter_id: Number(m.chapterId),
    relation_type: m.relationType as ChapterTemporalMarker["relation_type"],
    relation_target_chapter_id:
      m.relationTargetChapterId !== null ? Number(m.relationTargetChapterId) : null,
    duration_value: m.durationValue,
    duration_unit: m.durationUnit,
    chapter_duration_value: m.chapterDurationValue,
    chapter_duration_unit: m.chapterDurationUnit,
    temporal_relation: m.temporalRelation,
    evidence_quote: m.evidenceQuote,
    notes: m.notes,
    calculated_start_day: m.calculatedStartDay,
  };
}

/**
 * Get the temporal marker for a single chapter, or null if unset.
 *
 * This is the fix for a real over-fetch bug: ChapterEditor.svelte used
 * to call getTemporalMarkers(projectId) and filter client-side just to
 * find the one marker belonging to the open chapter -- 371 rows fetched
 * for a single-chapter modal on this project. This queries exactly the
 * one row needed.
 */
export async function getChapterTemporalMarker(
  chapterId: number
): Promise<ChapterTemporalMarker | null> {
  const data = await graphqlRequest<{
    chapterTemporalMarker: GraphQLChapterTemporalMarker | null;
  }>(
    `query ChapterTemporalMarker($chapterId: ID!) {
      chapterTemporalMarker(chapterId: $chapterId) { ${MARKER_FIELDS} }
    }`,
    { chapterId }
  );
  return data.chapterTemporalMarker ? mapMarker(data.chapterTemporalMarker) : null;
}

/**
 * Create a chapter's temporal marker (one per chapter).
 */
export async function createTemporalMarker(
  chapterId: number,
  input: TemporalMarkerInput
): Promise<ChapterTemporalMarker> {
  const data = await graphqlRequest<{ createTemporalMarker: GraphQLChapterTemporalMarker }>(
    `mutation CreateTemporalMarker($chapterId: ID!, $input: TemporalMarkerCreateInput!) {
      createTemporalMarker(chapterId: $chapterId, input: $input) { ${MARKER_FIELDS} }
    }`,
    {
      chapterId,
      input: {
        temporalRelation: input.temporal_relation,
        relationType: input.relation_type,
        relationTargetChapterId: input.relation_target_chapter_id,
        relationTargetEventId: input.relation_target_event_id,
        durationValue: input.duration_value,
        durationUnit: input.duration_unit,
        chapterDurationValue: input.chapter_duration_value,
        chapterDurationUnit: input.chapter_duration_unit,
        precision: input.precision,
        confidence: input.confidence,
        evidenceQuote: input.evidence_quote,
        source: input.source,
        notes: input.notes,
      },
    }
  );
  return mapMarker(data.createTemporalMarker);
}

/**
 * Update an existing temporal marker.
 */
export async function updateTemporalMarker(
  markerId: number,
  input: TemporalMarkerInput
): Promise<ChapterTemporalMarker> {
  const data = await graphqlRequest<{ updateTemporalMarker: GraphQLChapterTemporalMarker }>(
    `mutation UpdateTemporalMarker($id: ID!, $input: TemporalMarkerUpdateInput!) {
      updateTemporalMarker(id: $id, input: $input) { ${MARKER_FIELDS} }
    }`,
    {
      id: markerId,
      input: {
        temporalRelation: input.temporal_relation,
        relationType: input.relation_type,
        relationTargetChapterId: input.relation_target_chapter_id,
        relationTargetEventId: input.relation_target_event_id,
        durationValue: input.duration_value,
        durationUnit: input.duration_unit,
        chapterDurationValue: input.chapter_duration_value,
        chapterDurationUnit: input.chapter_duration_unit,
        precision: input.precision,
        confidence: input.confidence,
        evidenceQuote: input.evidence_quote,
        source: input.source,
        notes: input.notes,
        clearRelationTarget: input.clear_relation_target,
      },
    }
  );
  return mapMarker(data.updateTemporalMarker);
}

/**
 * Remove a chapter's temporal marker (the chapter returns to the unplaced tray).
 */
export async function deleteTemporalMarker(markerId: number): Promise<void> {
  await graphqlRequest<{ deleteTemporalMarker: boolean }>(
    `mutation DeleteTemporalMarker($id: ID!) { deleteTemporalMarker(id: $id) }`,
    { id: markerId }
  );
}
