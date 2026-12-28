<script lang="ts">
  import { SvelteMap } from "svelte/reactivity";
  import { getTimelinePageData, recalculateTimeline } from "../../js/api/timeline.ts";
  import BookLoader from "../BookLoader.svelte";
  import TimespanEditorModal from "../TimespanEditorModal.svelte";
  import type {
    BookTemporalSpan,
    ChapterTemporalMarker,
    Project,
    TimelineChapterEntry,
    TimelineConflicts,
    TimelineEvent,
    UnplacedChapter,
  } from "../../types";

  const { projectId }: { projectId: number } = $props();

  // ── Data ─────────────────────────────────────────────────────────────────────

  let project = $state.raw<Project | null>(null);
  let entries = $state.raw<TimelineChapterEntry[]>([]);
  let markers = $state.raw<ChapterTemporalMarker[]>([]);
  let events = $state.raw<TimelineEvent[]>([]);
  let spans = $state.raw<BookTemporalSpan[]>([]);
  let unplaced = $state.raw<UnplacedChapter[]>([]);
  let conflicts = $state.raw<TimelineConflicts | null>(null);
  let loading = $state(true);
  let loadError = $state<string | null>(null);
  let recalculating = $state(false);

  async function loadAll() {
    loading = true;
    loadError = null;
    try {
      const data = await getTimelinePageData(projectId);
      project = data.project;
      entries = data.timeline.timeline.flatMap((group) => group.chapters);
      markers = data.markers;
      events = data.events;
      spans = data.spans;
      unplaced = data.unplaced;
      conflicts = data.conflicts;
    } catch (err) {
      loadError = err instanceof Error ? err.message : "Failed to load timeline";
    } finally {
      loading = false;
    }
  }

  void loadAll();

  async function handleRecalculate() {
    recalculating = true;
    try {
      await recalculateTimeline(projectId);
      await loadAll();
    } finally {
      recalculating = false;
    }
  }

  // ── Domain: every book gets a real lane ──────────────────────────────────────
  //
  // Every book's chapters flow into the same per-book clustering/compression
  // pipeline below (bookDayInfo/bookStats/lanes) regardless of how far its
  // days sit from any other book's — each lane is normalized to its own
  // local day-0 offset, so the *absolute* distance between two books' day
  // ranges never affects a lane's own width or scale, only its position in
  // the sorted (chronological) stacking order. A book set decades before the
  // rest of the series (a prequel, e.g.) still gets full bars and its own
  // axis; ERA_GAP_THRESHOLD_DAYS below only controls when a labelled
  // "N years later" divider is inserted between two adjacent lanes, purely
  // for reader orientation.

  const ERA_GAP_THRESHOLD_DAYS = 3650; // >10 years between adjacent lanes gets a labelled divider

  // Events may carry a stale `calculated_day` (e.g. left over from before
  // their source chapter was re-anchored to continue from a prior book).
  // When an event has a resolvable `source_chapter_id`, prefer that
  // chapter's live `calculated_start_day` over the event's own field, so
  // rendering always matches the chapters actually on screen. Only fall
  // back to the event's own `calculated_day` when there's no source
  // chapter, or it isn't in the currently loaded data.
  const entriesByChapterId = $derived(new Map(entries.map((e) => [e.chapter_id, e])));

  function eventDay(ev: TimelineEvent): number | null {
    if (ev.source_chapter_id !== null) {
      const sourceEntry = entriesByChapterId.get(ev.source_chapter_id);
      if (sourceEntry) return sourceEntry.calculated_start_day;
    }
    return ev.calculated_day;
  }

  // An event sourced from a chapter belongs to that chapter's book, full
  // stop — it must never also render on another book's lane just because
  // its day happens to fall inside that book's (possibly overlapping) day
  // range. Only events with no resolvable source chapter (true series-level
  // anchors not tied to any one book) fall back to day-range placement.
  function eventOwnerBookId(ev: TimelineEvent): number | null {
    if (ev.source_chapter_id !== null) {
      const sourceEntry = entriesByChapterId.get(ev.source_chapter_id);
      if (sourceEntry) return sourceEntry.book_id;
    }
    return null;
  }

  // ── Scale + zoom ────────────────────────────────────────────────────────────
  //
  // Each book gets its own visual day-0: the x-axis is normalized per book to
  // that book's earliest placed chapter, so a long series doesn't force a scroll
  // across the combined day-span of every earlier book to reach a later one.
  // The absolute `calculated_start_day`/`calculated_end_day` values (used for
  // data/conflict-detection) are never mutated — only the on-screen x position
  // is offset per book.
  //
  // Within a book, a long run of days with no chapter or event (a flashback
  // sitting months or years before the main action, e.g.) is compressed to a
  // small fixed-width "break" marker instead of being drawn to scale — see
  // buildDayClusters/layoutSegments below. This is a two-pass computation:
  // first cluster the raw days (pure day-domain, no pixels), size px/day off
  // the *active* day total only, then convert clusters to pixel segments.

  const BASE_WIDTH = 1400;
  const LABEL_GUTTER = 10;
  const ZOOM_LEVELS = [0.5, 1, 1.5, 2, 3, 4, 6, 8];
  const GAP_THRESHOLD_DAYS = 30; // runs of empty days longer than this compress
  const COMPRESSED_GAP_PX = 90; // fixed width for a compressed break, any zoom — wide enough for its own label

  let zoom = $state(2);

  function zoomIn() {
    const next = ZOOM_LEVELS.find((level) => level > zoom);
    if (next !== undefined) zoom = next;
  }

  function zoomOut() {
    const next = [...ZOOM_LEVELS].reverse().find((level) => level < zoom);
    if (next !== undefined) zoom = next;
  }

  // Minimum width a cluster gets per distinct day it contains, regardless of
  // px/day — without this, a book that packs many chapters into few real
  // days (dense action, e.g. a whole thriller climax over one week) gets
  // squeezed by a shared scale sized for a slower-paced book, and the
  // greedy row-packer below ends up bumping nearly every bar onto its own
  // row because adjacent days land less than a bar-width apart. 50px keeps
  // a MIN_BAR_WIDTH bar plus its label-reserve comfortably on one row.
  const MIN_DAY_SLOT_PX = 50;

  interface DayCluster {
    startDay: number;
    endDay: number;
    distinctDays: number;
  }

  // Pure day-domain clustering: consecutive sorted days more than
  // GAP_THRESHOLD_DAYS apart start a new cluster. No pixels involved yet.
  function buildDayClusters(points: number[]): DayCluster[] {
    const sorted = [...new Set(points)].sort((a, b) => a - b);
    if (sorted.length === 0) return [{ startDay: 0, endDay: 0, distinctDays: 1 }];
    const clusters: DayCluster[] = [{ startDay: sorted[0]!, endDay: sorted[0]!, distinctDays: 1 }];
    for (const day of sorted.slice(1)) {
      const last = clusters[clusters.length - 1]!;
      if (day - last.endDay > GAP_THRESHOLD_DAYS) {
        clusters.push({ startDay: day, endDay: day, distinctDays: 1 });
      } else {
        last.endDay = day;
        last.distinctDays += 1;
      }
    }
    return clusters;
  }

  interface AxisSegment {
    kind: "active" | "gap";
    startDay: number;
    endDay: number;
    xStart: number;
    xEnd: number;
  }

  // Converts day-domain clusters into pixel segments: active spans scale at
  // px/day (or the per-distinct-day density floor, whichever is wider), gaps
  // between clusters get a fixed compressed width regardless of how many
  // days they actually span.
  function layoutSegments(clusters: DayCluster[], pxPerDayValue: number): AxisSegment[] {
    const segments: AxisSegment[] = [];
    let cursor = 0;
    clusters.forEach((cluster, i) => {
      const prev = clusters[i - 1];
      if (prev && cluster.startDay > prev.endDay) {
        segments.push({
          kind: "gap",
          startDay: prev.endDay,
          endDay: cluster.startDay,
          xStart: cursor,
          xEnd: cursor + COMPRESSED_GAP_PX,
        });
        cursor += COMPRESSED_GAP_PX;
      }
      const naturalWidth = (cluster.endDay - cluster.startDay) * pxPerDayValue;
      const densityWidth = cluster.distinctDays * MIN_DAY_SLOT_PX;
      const width = Math.max(naturalWidth, densityWidth);
      segments.push({
        kind: "active",
        startDay: cluster.startDay,
        endDay: cluster.endDay,
        xStart: cursor,
        xEnd: cursor + width,
      });
      cursor += width;
    });
    return segments;
  }

  // Maps an absolute story day to its on-screen x within a lane's segments.
  // Days always fall inside an active segment for real data (they're what
  // built the clusters); the gap/clamp branches only guard defensively.
  function dayToX(segments: AxisSegment[], day: number): number {
    for (const seg of segments) {
      if (seg.kind === "active" && day >= seg.startDay && day <= seg.endDay) {
        const span = seg.endDay - seg.startDay;
        return span === 0
          ? seg.xStart
          : seg.xStart + ((day - seg.startDay) / span) * (seg.xEnd - seg.xStart);
      }
    }
    for (const seg of segments) {
      if (seg.kind === "gap" && day >= seg.startDay && day <= seg.endDay) return seg.xStart;
    }
    const first = segments[0];
    const last = segments[segments.length - 1];
    if (!first || !last) return 0;
    return day <= first.startDay ? first.xStart : last.xEnd;
  }

  // Compact label that fits inside the fixed-width gap box; the full
  // description (used as the hover title) spells out "skipped" instead.
  function formatGapDuration(days: number, full = false): string {
    const suffix = full ? " skipped" : "";
    if (days >= 365) {
      const years = Math.round(days / 365);
      return `~${years}${full ? ` yr${years === 1 ? "" : "s"}` : "yr"}${suffix}`;
    }
    if (days >= 60) {
      const months = Math.round(days / 30);
      return `~${months}${full ? " mo" : "mo"}${suffix}`;
    }
    if (days >= 14) {
      const weeks = Math.round(days / 7);
      return `~${weeks}${full ? ` wk${weeks === 1 ? "" : "s"}` : "wk"}${suffix}`;
    }
    return `${days}${full ? ` day${days === 1 ? "" : "s"}` : "d"}${suffix}`;
  }

  interface BookDayInfo {
    bookId: number;
    chapterEntries: TimelineChapterEntry[];
    clusters: DayCluster[];
    offset: number; // this book's true earliest day, across every chapter/event — may be a flashback outlier
    rawSpan: number; // uncompressed day count, earliest to latest
    dominantDay: number; // start day of this book's largest cluster by chapter count — used for lane ordering
  }

  // A book's lane position should reflect where its story actually sits, not
  // the single earliest day among its chapters — a lone flashback chapter set
  // years before the main action would otherwise drag the whole book out of
  // its true chronological place (e.g. Tides of Vengeance's day -323 flashback
  // sorting the book before an earlier book like The Congo Conspiracy, even
  // though 27 of its 29 chapters happen after it). Picks the cluster with the
  // most chapters, not the most distinct days, so one page-a-day cluster can't
  // outrank a tight multi-chapter block on day-count alone.
  function dominantClusterDay(
    clusters: DayCluster[],
    chapterEntries: TimelineChapterEntry[]
  ): number {
    let best = clusters[0]!;
    let bestCount = -1;
    for (const cluster of clusters) {
      const count = chapterEntries.filter(
        (e) =>
          e.calculated_start_day >= cluster.startDay && e.calculated_start_day <= cluster.endDay
      ).length;
      if (count > bestCount) {
        bestCount = count;
        best = cluster;
      }
    }
    return best.startDay;
  }

  // Pass 1: group chapters per book and cluster their days. Deliberately
  // pixel-free so px/day can be sized off the *active* day total afterward,
  // without compressed gaps inflating the scale for every other book.
  const bookDayInfo = $derived.by((): BookDayInfo[] => {
    const byBook = new SvelteMap<number, TimelineChapterEntry[]>();
    for (const e of entries) {
      const list = byBook.get(e.book_id) ?? [];
      list.push(e);
      byBook.set(e.book_id, list);
    }

    const infos = [...byBook.keys()].map((bookId) => {
      const chapterEntries = (byBook.get(bookId) ?? []).sort(
        (a, b) => a.calculated_start_day - b.calculated_start_day || a.sequence - b.sequence
      );
      const points: number[] = [];
      for (const e of chapterEntries) {
        points.push(e.calculated_start_day, e.calculated_end_day ?? e.calculated_start_day);
      }
      for (const ev of events) {
        if (eventOwnerBookId(ev) !== bookId) continue;
        const day = eventDay(ev);
        if (day !== null) points.push(day);
      }
      const clusters = buildDayClusters(points);
      const offset = clusters[0]!.startDay;
      const rawSpan = clusters[clusters.length - 1]!.endDay - offset;
      const dominantDay = dominantClusterDay(clusters, chapterEntries);
      return { bookId, chapterEntries, clusters, offset, rawSpan, dominantDay };
    });

    // Order lanes by where each book's story actually sits (its dominant
    // cluster), not its database id and not its literal earliest day — see
    // dominantClusterDay above for why the latter would misorder a book with
    // an early flashback chapter.
    return infos.sort((a, b) => a.dominantDay - b.dominantDay);
  });

  // A single px/day scale is shared across books (so bar widths stay
  // comparable) but it's sized to the *longest single book's active days*,
  // not the sum of every book's span or any compressed gap — that's what
  // keeps the chart from ballooning wide around a lone flashback.
  const maxActiveDaySpan = $derived(
    bookDayInfo.reduce(
      (max, b) =>
        Math.max(
          max,
          b.clusters.reduce((sum, c) => sum + (c.endDay - c.startDay), 0)
        ),
      1
    )
  );

  const pxPerDay = $derived((BASE_WIDTH / Math.max(1, maxActiveDaySpan)) * zoom);

  interface BookStat {
    bookId: number;
    chapterEntries: TimelineChapterEntry[];
    offset: number;
    rawSpan: number;
    segments: AxisSegment[];
    pixelWidth: number;
  }

  // Pass 2: now that px/day is known, lay clusters out as pixel segments.
  const bookStats = $derived.by((): BookStat[] =>
    bookDayInfo.map((info) => {
      const segments = layoutSegments(info.clusters, pxPerDay);
      const pixelWidth = segments[segments.length - 1]?.xEnd ?? 0;
      return {
        bookId: info.bookId,
        chapterEntries: info.chapterEntries,
        offset: info.offset,
        rawSpan: info.rawSpan,
        segments,
        pixelWidth,
      };
    })
  );

  const bookOffsets = $derived(new Map(bookStats.map((b) => [b.bookId, b.offset])));

  // Tick step chosen so ticks sit ~110px apart at the current zoom
  const TICK_STEPS = [1, 2, 7, 14, 30, 60, 90, 180, 365, 730, 1825];
  const tickStep = $derived.by(() => {
    for (const step of TICK_STEPS) {
      if (step * pxPerDay >= 110) return step;
    }
    return 3650;
  });

  // Ticks within one active segment, in absolute story days — always
  // includes the segment's own start day even if it's shorter than a step.
  function segmentTicks(seg: AxisSegment): number[] {
    const result: number[] = [];
    for (let day = seg.startDay; day <= seg.endDay; day += tickStep) {
      result.push(day);
    }
    return result;
  }

  // ── Lanes: one per book, chapters packed into rows ──────────────────────────

  const ROW_HEIGHT = 40;
  const BAR_HEIGHT = 30;
  const LANE_AXIS_HEIGHT = 34; // this book's own tick ruler
  const LANE_EVENT_HEIGHT = 64; // two staggered tiers, reserved only if the lane has events
  const MIN_BAR_WIDTH = 14;
  const LANE_LABEL_ROOM = 220; // room for outside-bar labels + the bar's own trailing sequence number

  // Fixed categorical hue order — color follows the book, never its rank on screen
  const BOOK_COLORS = [
    { bar: "var(--color-primary)", label: "var(--color-primary-content)" },
    { bar: "var(--color-secondary)", label: "var(--color-secondary-content)" },
    { bar: "var(--color-accent)", label: "var(--color-accent-content)" },
    { bar: "var(--color-info)", label: "var(--color-info-content)" },
    { bar: "var(--color-neutral)", label: "var(--color-neutral-content)" },
  ];

  interface Bar {
    entry: TimelineChapterEntry;
    x: number;
    width: number;
    row: number;
  }

  interface LaneEventMark {
    event: TimelineEvent;
    x: number;
    tier: number;
  }

  interface Lane {
    bookId: number;
    bookTitle: string;
    color: string;
    labelColor: string;
    contentY: number; // top of the chapter-bar rows (below the axis/event rows)
    height: number;
    pixelWidth: number; // this lane's own content width — independent of every other lane
    rowCount: number;
    bars: Bar[];
    span: BookTemporalSpan | undefined;
    segments: AxisSegment[];
    minDay: number;
    maxDay: number;
    gapCount: number;
    ticks: { day: number; x: number; showLabel: boolean }[];
    events: LaneEventMark[];
    eraGapBefore: { label: string; title: string } | null;
  }

  const lanes = $derived.by((): Lane[] => {
    const result: Lane[] = [];
    let previousMaxDay: number | null = null;

    for (const stat of bookStats) {
      const { bookId, chapterEntries, offset, rawSpan, segments } = stat;
      const maxDay = offset + rawSpan;

      // A >10yr jump in story time from the previous lane (sorted chronologically,
      // so always a forward jump) gets a labelled divider band between the two
      // lanes' blocks, purely for reader orientation — it has no effect on
      // either lane's own scale or width, which stay normalized to their own offset.
      let eraGapBefore: Lane["eraGapBefore"] = null;
      if (previousMaxDay !== null && offset - previousMaxDay > ERA_GAP_THRESHOLD_DAYS) {
        const gapDays = offset - previousMaxDay;
        const years = Math.round(gapDays / 365);
        eraGapBefore = {
          label: `~${years} yr${years === 1 ? "" : "s"} later`,
          title: `${gapDays.toLocaleString()} days (~${years} years) with no chapters or events on either side`,
        };
      }
      previousMaxDay = maxDay;

      // Greedy interval packing: first row whose last bar ends before this
      // starts, in pixel space (already accounts for compressed gaps).
      const rowEnds: number[] = [];
      const bars: Bar[] = [];
      for (const entry of chapterEntries) {
        const start = entry.calculated_start_day;
        const end = Math.max(entry.calculated_end_day ?? entry.calculated_start_day, start);
        const x = dayToX(segments, start);
        const width = Math.max(dayToX(segments, end) - x, MIN_BAR_WIDTH);
        let row = rowEnds.findIndex((rowEnd) => x >= rowEnd + 4);
        if (row === -1) {
          row = rowEnds.length;
          rowEnds.push(0);
        }
        rowEnds[row] = x + width + 30; // reserve room for the outside label
        bars.push({ entry, x, width, row });
      }

      // Timeline events land on this lane only if they fall within (or just
      // outside) this book's own chapter span — an event that belongs to a
      // gap between books simply won't have a lane to render on.
      const pad = Math.max(2, Math.round(rawSpan * 0.05));
      const laneEvents: LaneEventMark[] = events
        .filter((ev) => {
          const owner = eventOwnerBookId(ev);
          if (owner !== null) return owner === bookId;
          const day = eventDay(ev);
          return day !== null && day >= offset - pad && day <= maxDay + pad;
        })
        .map((ev, index) => ({
          event: ev,
          x: dayToX(segments, eventDay(ev)!),
          tier: index % 2,
        }));

      const rowCount = Math.max(rowEnds.length, 1);
      const eventReserve = laneEvents.length > 0 ? LANE_EVENT_HEIGHT : 0;
      const contentY = LANE_AXIS_HEIGHT + eventReserve;
      const height = LANE_AXIS_HEIGHT + eventReserve + rowCount * ROW_HEIGHT;
      const colorIndex = result.length % BOOK_COLORS.length;
      // A single-point cluster (a lone flashback day with no real span) gets
      // a gridline but no text label — the chapter's own bar and tooltip
      // already show its day, and a label there just collides with the
      // neighbouring gap markers' "N skipped" labels in the cramped space.
      const ticks = segments
        .filter((s) => s.kind === "active")
        .flatMap((seg) =>
          segmentTicks(seg).map((day) => ({
            day,
            x: dayToX(segments, day),
            showLabel: seg.endDay > seg.startDay,
          }))
        );
      const pixelWidth = segments[segments.length - 1]?.xEnd ?? 0;
      result.push({
        bookId,
        bookTitle: chapterEntries[0]?.book_title ?? `Book ${bookId}`,
        color: BOOK_COLORS[colorIndex]!.bar,
        labelColor: BOOK_COLORS[colorIndex]!.label,
        contentY,
        height,
        pixelWidth,
        rowCount,
        bars,
        span: spans.find((s) => s.book_id === bookId),
        segments,
        minDay: offset,
        maxDay,
        gapCount: segments.filter((s) => s.kind === "gap").length,
        ticks,
        events: laneEvents,
        eraGapBefore,
      });
    }
    return result;
  });

  const markersByChapter = $derived(new Map(markers.map((m) => [m.chapter_id, m])));

  // ── Encoding helpers ────────────────────────────────────────────────────────

  function fillOpacity(entry: TimelineChapterEntry): number {
    if (entry.precision === "EXACT") return 0.95;
    if (entry.precision === "VAGUE") return 0.35;
    return 0.65; // APPROXIMATE or unset
  }

  function barLabel(entry: TimelineChapterEntry): string {
    const flash = entry.relation_type === "FLASHBACK" ? "⟲ " : "";
    return `${flash}${entry.sequence}. ${entry.chapter_title}`;
  }

  // ~7.2px per character at 12px font; keep the label inside only when it fits
  function labelFits(bar: Bar): boolean {
    return bar.width >= barLabel(bar.entry).length * 7.2 + 14;
  }

  function formatDay(day: number): string {
    return day < 0 ? `−${Math.abs(day)}` : `${day}`;
  }

  // ── Tooltip ─────────────────────────────────────────────────────────────────
  // The Gantt is wrapped in `.timeline-scroll` (overflow-x-auto), which forces
  // overflow-y to `auto` too and clips any absolutely-positioned descendant that
  // extends past its box. Rather than clip the info popover, we portal it to
  // `document.body` (position: fixed) so it escapes that scroll container and
  // any stacking context entirely — same pattern as CharacterPopover.svelte.

  let hovered = $state<TimelineChapterEntry | null>(null);
  let hoverClientX = $state(0);
  let hoverClientY = $state(0);
  let tooltipEl = $state<HTMLDivElement | undefined>(undefined);

  function showTooltip(entry: TimelineChapterEntry, mouseEvent: MouseEvent) {
    hovered = entry;
    hoverClientX = mouseEvent.clientX;
    hoverClientY = mouseEvent.clientY;
  }

  function hideTooltip() {
    hovered = null;
  }

  // This book's local day-0 offset, for showing the hovered chapter's day
  // relative to its own book alongside the absolute story day.
  const hoveredOffset = $derived(hovered ? (bookOffsets.get(hovered.book_id) ?? 0) : 0);

  // Attachment: move the tooltip to <body> so the scrollable Gantt container
  // can't clip it; removed again on teardown.
  function escapeStackingContext(node: HTMLDivElement) {
    document.body.appendChild(node);
    return () => node.remove();
  }

  // Reactive repositioning: glue the tooltip to the cursor, clamped to the
  // viewport so it never renders off-screen.
  $effect(() => {
    if (!tooltipEl || !hovered) return;
    const margin = 14;
    const rect = tooltipEl.getBoundingClientRect();
    const maxLeft = window.innerWidth - rect.width - margin;
    const maxTop = window.innerHeight - rect.height - margin;
    tooltipEl.style.left = `${Math.min(hoverClientX + margin, Math.max(margin, maxLeft))}px`;
    tooltipEl.style.top = `${Math.min(hoverClientY + margin, Math.max(margin, maxTop))}px`;
  });

  // ── Timespan editor ─────────────────────────────────────────────────────────

  interface EditorTarget {
    chapterId: number;
    bookId: number;
    label: string;
  }

  let editorTarget = $state<EditorTarget | null>(null);

  function openEditorForEntry(entry: TimelineChapterEntry) {
    hovered = null;
    editorTarget = {
      chapterId: entry.chapter_id,
      bookId: entry.book_id,
      label: `${entry.book_title} · Ch ${entry.sequence} — ${entry.chapter_title}`,
    };
  }

  function openEditorForUnplaced(chapter: UnplacedChapter) {
    editorTarget = {
      chapterId: chapter.chapter_id,
      bookId: chapter.book_id,
      label: `${chapter.book_title} · Ch ${chapter.sequence} — ${chapter.chapter_title}`,
    };
  }

  async function handleEditorSaved() {
    editorTarget = null;
    await loadAll();
  }

  const errorFindings = $derived(conflicts?.errors ?? []);
  const gapWarnings = $derived((conflicts?.warnings ?? []).filter((w) => w.type === "large_gap"));
</script>

<div class="container mx-auto px-4 py-6 max-w-screen-2xl">
  <!-- Header -->
  <div class="flex flex-wrap items-center gap-3 mb-4">
    <a href="#/projects" class="btn btn-ghost btn-sm gap-1" title="Back to projects">
      <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
      </svg>
      Projects
    </a>
    <h1 class="text-2xl font-bold flex-1">
      Timeline{project ? ` — ${project.title}` : ""}
    </h1>
    <div class="join" role="group" aria-label="Zoom">
      <button
        class="btn btn-sm join-item"
        onclick={zoomOut}
        disabled={zoom <= ZOOM_LEVELS[0]!}
        title="Zoom out"
        aria-label="Zoom out"
      >
        −
      </button>
      <span class="btn btn-sm join-item pointer-events-none w-16">{zoom}×</span>
      <button
        class="btn btn-sm join-item"
        onclick={zoomIn}
        disabled={zoom >= ZOOM_LEVELS[ZOOM_LEVELS.length - 1]!}
        title="Zoom in"
        aria-label="Zoom in"
      >
        +
      </button>
    </div>
    <button
      class="btn btn-sm btn-outline gap-2"
      onclick={handleRecalculate}
      disabled={recalculating || loading}
    >
      {#if recalculating}
        <BookLoader size={20} />
      {:else}
        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="2"
            d="M4 4v5h5M20 20v-5h-5M5.07 9A8 8 0 0119.07 6M18.93 15A8 8 0 014.93 18"
          />
        </svg>
      {/if}
      Recalculate
    </button>
  </div>

  {#if loading}
    <div class="flex justify-center py-16">
      <BookLoader size={64} />
    </div>
  {:else if loadError}
    <div class="alert alert-error">{loadError}</div>
  {:else if entries.length === 0}
    <div class="hero py-16 bg-base-200 rounded-box">
      <div class="hero-content text-center">
        <div>
          <h2 class="text-xl font-semibold mb-2">No chapters placed yet</h2>
          <p class="text-base-content/60 max-w-md">
            No temporal markers exist for this project. Ask the AI to
            <code class="badge badge-ghost">/map-timeline</code> a book, or add markers via the API —
            the timeline derives every position from the recorded relations.
          </p>
        </div>
      </div>
    </div>
  {:else}
    <div class="space-y-4">
      <div class="card bg-base-200">
        <div class="card-body p-4">
          <!-- Legend -->
          <div class="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-sm mb-3">
            {#each lanes as lane (lane.bookId)}
              <span class="inline-flex items-center gap-2">
                <span class="inline-block w-4 h-4 rounded-sm" style:background={lane.color}></span>
                {lane.bookTitle}
              </span>
            {/each}
            <span class="text-base-content/40">|</span>
            <span
              class="inline-flex items-center gap-2"
              title="Precision: how firmly the text states the relation"
            >
              <span class="inline-block w-4 h-4 rounded-sm bg-base-content/90"></span> exact
              <span class="inline-block w-4 h-4 rounded-sm bg-base-content/50"></span> approx.
              <span
                class="inline-block w-4 h-4 rounded-sm bg-base-content/25 border border-dashed border-base-content/60"
              ></span> vague
            </span>
            <span
              class="inline-flex items-center gap-1"
              title="Low extraction confidence — worth an author review"
            >
              <span class="text-warning">⚠</span> low confidence
            </span>
            <span
              class="inline-flex items-center gap-1"
              title="Flashback — sits earlier than its reading position"
            >
              ⟲ flashback
            </span>
            <span
              class="inline-flex items-center gap-1"
              title="A long run of empty days (no chapter or event) has been compressed to keep the chart readable"
            >
              <span class="text-base-content/50">⁘</span> gap compressed
            </span>
            <span
              class="inline-flex items-center gap-1"
              title="A >10 year jump in story time between two adjacent lanes — e.g. a prequel set decades before the main series"
            >
              <span class="text-base-content/50">┄</span> years later
            </span>
          </div>

          <!-- Scrollable Gantt — every book gets its own independent horizontal
               scrollbar (and its own day-0-relative axis), so scrolling to see
               an earlier, shorter book never requires scrolling through the
               combined width of every other book in the series first. -->
          <div class="space-y-4">
            {#each lanes as lane (lane.bookId)}
              <!-- Era gap: a >10yr jump in story time from the previous lane, purely for orientation -->
              {#if lane.eraGapBefore}
                <div
                  class="flex items-center gap-3 text-xs text-base-content/60"
                  title={lane.eraGapBefore.title}
                >
                  <span class="flex-1 border-t border-dashed border-base-content/20"></span>
                  <span class="inline-flex items-center gap-1 font-medium whitespace-nowrap">
                    <span class="text-base-content/50">┄</span>
                    {lane.eraGapBefore.label}
                  </span>
                  <span class="flex-1 border-t border-dashed border-base-content/20"></span>
                </div>
              {/if}

              <div>
                <div class="text-sm font-semibold mb-1">
                  {lane.bookTitle}
                  {#if lane.span}
                    <span class="text-base-content/40 font-normal text-xs">
                      — day {formatDay(lane.minDay)} to day {formatDay(lane.maxDay)}
                      ({lane.span.placed_chapter_count}/{lane.span.total_chapter_count} placed)
                      {#if lane.gapCount > 0}
                        · {lane.gapCount} gap{lane.gapCount === 1 ? "" : "s"} compressed
                      {/if}
                    </span>
                  {/if}
                </div>

                <div class="timeline-scroll relative overflow-x-auto">
                  <svg
                    width={lane.pixelWidth + LANE_LABEL_ROOM + LABEL_GUTTER * 2}
                    height={lane.height}
                    class="select-none"
                    role="img"
                    aria-label="{lane.bookTitle} timeline: chapters as bars on this book's own day axis"
                  >
                    <g transform="translate({LABEL_GUTTER},0)">
                      <!-- This book's own tick ruler — ticks sit at their absolute story day's compressed x position -->
                      {#each lane.ticks as { day, x, showLabel } (day)}
                        <line
                          x1={x}
                          y1={LANE_AXIS_HEIGHT - 8}
                          x2={x}
                          y2={lane.height}
                          class="stroke-base-content/10"
                          stroke-width="1"
                        />
                        {#if showLabel}
                          <text
                            x={x + 4}
                            y={LANE_AXIS_HEIGHT - 12}
                            text-anchor="start"
                            class="fill-base-content/60 text-xs"
                          >
                            day {formatDay(day)}
                          </text>
                        {/if}
                      {/each}

                      <!-- Compressed gaps: a long empty run of days collapses to a fixed-width break -->
                      {#each lane.segments.filter((s) => s.kind === "gap") as gap (gap.startDay)}
                        {@const midX = (gap.xStart + gap.xEnd) / 2}
                        <rect
                          x={gap.xStart}
                          y={0}
                          width={gap.xEnd - gap.xStart}
                          height={lane.height}
                          class="fill-base-content/5"
                        />
                        <text
                          x={midX}
                          y={LANE_AXIS_HEIGHT - 12}
                          text-anchor="middle"
                          class="fill-base-content/50 text-xs"
                        >
                          <title>{formatGapDuration(gap.endDay - gap.startDay, true)}</title>
                          {formatGapDuration(gap.endDay - gap.startDay)}
                        </text>
                      {/each}

                      <!-- Timeline events that fall within this book's own span -->
                      {#each lane.events as { event, x, tier } (event.id)}
                        <g>
                          <line
                            x1={x}
                            y1={LANE_AXIS_HEIGHT + 12 + tier * 26}
                            x2={x}
                            y2={lane.height}
                            class={event.is_anchor
                              ? "stroke-base-content/45"
                              : "stroke-base-content/25"}
                            stroke-width={event.is_anchor ? 1.5 : 1}
                            stroke-dasharray={event.is_anchor ? "" : "4,4"}
                          />
                          <text
                            x={x + 4}
                            y={LANE_AXIS_HEIGHT + 8 + tier * 26}
                            class="fill-base-content/70 text-xs font-medium"
                          >
                            {event.is_anchor ? "⚓ " : ""}{event.name}
                          </text>
                        </g>
                      {/each}

                      <!-- Outer lane span bar -->
                      {#if lane.span}
                        {@const spanX = dayToX(
                          lane.segments,
                          Math.max(lane.span.start_day, lane.minDay)
                        )}
                        {@const spanXEnd = dayToX(
                          lane.segments,
                          Math.min(lane.span.end_day, lane.maxDay)
                        )}
                        <rect
                          x={spanX}
                          y={lane.contentY - 4}
                          width={Math.max(spanXEnd - spanX, 2)}
                          height={lane.rowCount * ROW_HEIGHT + 4}
                          rx="6"
                          class="fill-base-content/5"
                        />
                      {/if}

                      <!-- Chapter bars -->
                      {#each lane.bars as bar (bar.entry.chapter_id)}
                        {@const entry = bar.entry}
                        {@const barY =
                          lane.contentY + bar.row * ROW_HEIGHT + (ROW_HEIGHT - BAR_HEIGHT) / 2}
                        {@const localDay = entry.calculated_start_day - lane.minDay}
                        <g
                          role="button"
                          tabindex="0"
                          aria-label="{entry.book_title} chapter {entry.sequence}: {entry.chapter_title}, book day {formatDay(
                            localDay
                          )}"
                          class="cursor-pointer"
                          onmouseenter={(e) => showTooltip(entry, e)}
                          onmousemove={(e) => showTooltip(entry, e)}
                          onmouseleave={hideTooltip}
                          onclick={() => openEditorForEntry(entry)}
                          onkeydown={(e) => e.key === "Enter" && openEditorForEntry(entry)}
                        >
                          <rect
                            x={bar.x}
                            y={barY}
                            width={bar.width}
                            height={BAR_HEIGHT}
                            rx="5"
                            fill={lane.color}
                            fill-opacity={fillOpacity(entry)}
                            stroke={entry.confidence === "LOW"
                              ? "var(--color-warning)"
                              : lane.color}
                            stroke-width={entry.confidence === "LOW" ? 2 : 1}
                            stroke-dasharray={entry.precision === "VAGUE" ? "4,3" : ""}
                          />
                          {#if labelFits(bar)}
                            <text
                              x={bar.x + 7}
                              y={barY + BAR_HEIGHT / 2 + 4}
                              class="text-xs font-medium pointer-events-none"
                              fill={entry.precision === "VAGUE" ? "currentColor" : lane.labelColor}
                              opacity={entry.precision === "VAGUE" ? 0.8 : 1}
                            >
                              {barLabel(entry)}{entry.confidence === "LOW" ? " ⚠" : ""}
                            </text>
                          {:else}
                            <text
                              x={bar.x + bar.width + 5}
                              y={barY + BAR_HEIGHT / 2 + 4}
                              class="fill-base-content/80 text-xs font-medium"
                            >
                              {entry.relation_type === "FLASHBACK"
                                ? "⟲"
                                : ""}{entry.sequence}{entry.confidence === "LOW" ? " ⚠" : ""}
                            </text>
                          {/if}
                        </g>
                      {/each}
                    </g>
                  </svg>
                </div>
              </div>
            {/each}

            <!-- Tooltip: portalled to <body>, shared across every lane's scroll container -->
            {#if hovered}
              {@const marker = markersByChapter.get(hovered.chapter_id)}
              <div
                bind:this={tooltipEl}
                {@attach escapeStackingContext}
                class="gantt-tooltip w-80 rounded-box bg-base-100 border border-base-300 shadow-lg p-3 text-sm pointer-events-none"
              >
                <div class="font-semibold mb-1">
                  Ch {hovered.sequence} — {hovered.chapter_title}
                </div>
                <div class="text-base-content/60 text-xs mb-2">{hovered.book_title}</div>
                <div class="flex flex-wrap gap-1 mb-2">
                  <span
                    class="badge badge-sm badge-ghost"
                    title="Day within {hovered.book_title}, counting from that book's first placed chapter — matches the bar's position on screen"
                  >
                    book day {formatDay(
                      hovered.calculated_start_day - hoveredOffset
                    )}{hovered.calculated_end_day !== null &&
                    hovered.calculated_end_day !== hovered.calculated_start_day
                      ? ` → ${formatDay(hovered.calculated_end_day - hoveredOffset)}`
                      : ""}
                  </span>
                  <span
                    class="badge badge-sm badge-ghost"
                    title="Absolute story day, shared across every book in the series"
                  >
                    day {formatDay(hovered.calculated_start_day)} abs.
                  </span>
                  <span class="badge badge-sm badge-ghost">{hovered.relation_type}</span>
                  {#if hovered.precision}
                    <span class="badge badge-sm badge-ghost">{hovered.precision.toLowerCase()}</span
                    >
                  {/if}
                  {#if hovered.confidence}
                    <span
                      class={[
                        "badge badge-sm",
                        hovered.confidence === "LOW" ? "badge-warning" : "badge-ghost",
                      ]}
                    >
                      {hovered.confidence.toLowerCase()} confidence
                    </span>
                  {/if}
                  {#if hovered.source === "ai"}
                    <span class="badge badge-sm badge-info badge-outline">ai</span>
                  {/if}
                </div>
                {#if marker?.temporal_relation}
                  <div class="text-xs mb-1">{marker.temporal_relation}</div>
                {/if}
                {#if marker?.evidence_quote}
                  <blockquote
                    class="border-l-2 border-base-300 pl-2 italic text-xs text-base-content/60"
                  >
                    "{marker.evidence_quote}"
                  </blockquote>
                {/if}
                {#if marker?.notes}
                  <div class="mt-1 text-xs text-warning/90">{marker.notes}</div>
                {/if}
                <div class="mt-2 text-xs text-base-content/40">Click to edit the timespan</div>
              </div>
            {/if}
          </div>
        </div>
      </div>

      <!-- Unplaced tray + findings -->
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div class="card bg-base-200">
          <div class="card-body p-4">
            <h3 class="font-semibold mb-2">
              Unplaced chapters
              <span class="badge badge-sm badge-ghost">{unplaced.length}</span>
            </h3>
            {#if unplaced.length === 0}
              <p class="text-sm text-base-content/50">Every chapter has a timeline position.</p>
            {:else}
              <ul class="space-y-1 max-h-80 overflow-y-auto text-sm">
                {#each unplaced as chapter (chapter.chapter_id)}
                  <li class="border-b border-base-300/50 last:border-0">
                    <button
                      class="flex items-start gap-2 py-1 w-full text-left hover:bg-base-300/40 rounded px-1"
                      onclick={() => openEditorForUnplaced(chapter)}
                      title="Add a timespan for this chapter"
                    >
                      <span
                        class={[
                          "badge badge-sm mt-0.5 shrink-0",
                          chapter.reason === "calculation_error" ? "badge-error" : "badge-ghost",
                        ]}
                        title={chapter.calculation_error ?? "No temporal marker"}
                      >
                        {chapter.reason === "calculation_error" ? "error" : "no marker"}
                      </span>
                      <span>
                        <span class="text-base-content/50"
                          >{chapter.book_title} ch {chapter.sequence}</span
                        >
                        {chapter.chapter_title}
                      </span>
                    </button>
                  </li>
                {/each}
              </ul>
            {/if}
          </div>
        </div>

        <div class="card bg-base-200">
          <div class="card-body p-4">
            <h3 class="font-semibold mb-2">
              Conflicts
              {#if conflicts}
                <span
                  class={[
                    "badge badge-sm",
                    errorFindings.length > 0 ? "badge-error" : "badge-success badge-outline",
                  ]}
                >
                  {errorFindings.length > 0 ? errorFindings.length : "none"}
                </span>
              {/if}
            </h3>
            {#if errorFindings.length === 0}
              <p class="text-sm text-base-content/50">
                No calculation errors or broken references — contradictions the text itself contains
                live in the marker notes and the "Timeline" lore docs.
              </p>
            {:else}
              <ul class="space-y-2 max-h-60 overflow-y-auto text-sm">
                {#each errorFindings as finding, index (index)}
                  <li>
                    <span class="badge badge-sm badge-error mr-1">{finding.type}</span>
                    {#if finding.chapter_title}<span class="font-medium"
                        >{finding.chapter_title}:</span
                      >{/if}
                    {finding.message}
                  </li>
                {/each}
              </ul>
            {/if}
            {#if gapWarnings.length > 0}
              <div class="mt-2 text-sm text-base-content/60">
                <span class="badge badge-sm badge-warning badge-outline mr-1"
                  >{gapWarnings.length}</span
                >
                large story-time gap{gapWarnings.length === 1 ? "" : "s"} (may be intentional)
              </div>
            {/if}
          </div>
        </div>
      </div>
    </div>
  {/if}

  {#if editorTarget}
    <TimespanEditorModal
      isOpen={true}
      {projectId}
      chapterId={editorTarget.chapterId}
      bookId={editorTarget.bookId}
      chapterLabel={editorTarget.label}
      marker={markersByChapter.get(editorTarget.chapterId) ?? null}
      onSaved={handleEditorSaved}
      onClose={() => (editorTarget = null)}
    />
  {/if}
</div>

<style>
  /* Portalled to <body> (see escapeStackingContext) so the scrollable Gantt
     container's overflow-x-auto (and the overflow-y: auto it implies) can't
     clip this popover. position: fixed + a very high z-index guarantee it
     renders above everything regardless of ancestor stacking contexts. */
  .gantt-tooltip {
    position: fixed !important;
    z-index: 2147483647 !important;
  }

  /* Guarantee an opaque background even if a theme variable resolves with
     alpha in some context. */
  .gantt-tooltip::before {
    content: "";
    position: absolute;
    inset: 0;
    background: var(--color-base-100);
    border-radius: inherit;
    z-index: -1;
  }
</style>
