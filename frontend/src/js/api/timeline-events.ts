// src/js/api/timeline-events.ts - Timeline event GraphQL building blocks
// (see archive/graphql-poc-proposal.md "Phase 12" timeline
// events bite). No standalone getTimelineEvents function -- its only
// caller, TimelinePage.svelte, gets events via timeline.ts's
// getTimelinePageData combined query instead (Phase 15), which imports
// the field selection and mapper below directly rather than duplicating
// them. Only MCP writes events, via create_timeline_event/
// update_timeline_event, which stay on REST since the frontend has no
// create/update/delete UI for events (grep-verified) and so never needed
// a mutation surface here.

import type { TimelineEvent } from "../../types";

export interface GraphQLTimelineEvent {
  id: string;
  name: string;
  calculatedDay: number | null;
  isAnchor: boolean;
  sourceChapterId: string | null;
}

// Exported so timeline.ts's combined getTimelinePageData query can select
// the exact same fields without duplicating (and risking drift from) this
// list.
export const TIMELINE_EVENT_FIELDS = "id name calculatedDay isAnchor sourceChapterId";

export function mapEvent(e: GraphQLTimelineEvent): TimelineEvent {
  return {
    id: Number(e.id),
    name: e.name,
    calculated_day: e.calculatedDay,
    is_anchor: e.isAnchor,
    source_chapter_id: e.sourceChapterId !== null ? Number(e.sourceChapterId) : null,
  };
}
