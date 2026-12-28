// src/js/api/chapters.ts - Chapters API (GraphQL-backed for core CRUD; see
// archive/graphql-poc-proposal.md "Phase 9: Chapter"). Exported
// function names, signatures, and the snake_case Chapter/ChapterSummary
// shapes are unchanged from the REST implementation this replaces -- every
// caller needs no changes, only what happens behind these functions.
//
// searchChapterContent stays REST-only -- regex/literal cross-chapter
// search, not a simple field query, same reasoning as Character's spelling
// tools and Lore's searchLore staying thin wrappers over real REST logic
// rather than something to reimplement in a resolver.

import { apiClient } from "./client.ts";
import { graphqlRequest } from "./graphql-client.ts";
import type { Chapter, ChapterSummary, BookQueryParams, ContentSearchResponse } from "../../types";

interface GraphQLChapter {
  id: string;
  bookId: string;
  title: string;
  sequence: number;
  content?: string | null;
  contentPreview?: string | null;
  wordCount: number;
  historyCount: number;
}

function mapChapterSummary(chapter: GraphQLChapter): ChapterSummary {
  return {
    id: Number(chapter.id),
    book_id: Number(chapter.bookId),
    title: chapter.title,
    sequence: chapter.sequence,
    word_count: chapter.wordCount,
    content_preview: chapter.contentPreview ?? null,
    history_count: chapter.historyCount,
  };
}

function mapChapter(chapter: GraphQLChapter): Chapter {
  return {
    ...mapChapterSummary(chapter),
    content: chapter.content ?? null,
  };
}

// List vs. single-item field selection differs on purpose, matching
// REST's own split (ChapterListResponse's content_preview vs
// ChapterResponse's full content) -- same reasoning Lore's frontend
// client already established: some chapters run long, not something to
// pull for every row of a list.
//
// historyCount replaces REST's POST /chapter-history/batch-counts (see
// archive/graphql-poc-proposal.md's "Query joins" follow-up)
// -- it now rides along with whatever chapter-list fetch already
// happens after every create/update/delete/reorder, instead of a
// separate round trip PlannerPage.svelte used to make after each one.
// createdAt/updatedAt dropped -- fetched-but-unused by every consumer,
// and already excluded from create/update input (grep-verified), see
// the ChapterSummary type's own comment in api.types.ts.
const CHAPTER_SUMMARY_FIELDS = "id bookId title sequence contentPreview wordCount historyCount";
const CHAPTER_FULL_FIELDS = "id bookId title sequence content wordCount historyCount";

/**
 * Get all chapters
 */
export async function getChapters(params: BookQueryParams = {}): Promise<ChapterSummary[]> {
  const data = await graphqlRequest<{ chapters: GraphQLChapter[] }>(
    `query Chapters($bookId: ID, $skip: Int, $limit: Int) {
      chapters(bookId: $bookId, skip: $skip, limit: $limit) { ${CHAPTER_SUMMARY_FIELDS} }
    }`,
    { bookId: params.book_id, skip: params.skip, limit: params.limit }
  );
  return data.chapters.map(mapChapterSummary);
}

/**
 * Get a single chapter by ID
 */
export async function getChapter(chapterId: number): Promise<Chapter> {
  const data = await graphqlRequest<{ chapter: GraphQLChapter | null }>(
    `query Chapter($id: ID!) { chapter(id: $id) { ${CHAPTER_FULL_FIELDS} } }`,
    { id: chapterId }
  );
  if (!data.chapter) {
    throw new Error(`Chapter ${chapterId} not found`);
  }
  return mapChapter(data.chapter);
}

/**
 * Create a new chapter
 */
export async function createChapter(data: Partial<Omit<Chapter, "id">>): Promise<Chapter> {
  const input = {
    bookId: data.book_id,
    sequence: data.sequence,
    title: data.title,
    content: data.content,
    wordCount: data.word_count ?? undefined,
  };
  const result = await graphqlRequest<{ createChapter: GraphQLChapter }>(
    `mutation CreateChapter($input: ChapterCreateInput!) {
      createChapter(input: $input) { ${CHAPTER_FULL_FIELDS} }
    }`,
    { input }
  );
  return mapChapter(result.createChapter);
}

/**
 * Update a chapter
 *
 * Uniform skip-if-not-provided partial update, matching REST's
 * update_chapter exactly -- every field left unset stays untouched.
 */
export async function updateChapter(
  chapterId: number,
  data: Partial<Omit<Chapter, "id">>
): Promise<Chapter> {
  const input = {
    sequence: data.sequence,
    title: data.title,
    content: data.content,
    wordCount: data.word_count,
  };
  const result = await graphqlRequest<{ updateChapter: GraphQLChapter }>(
    `mutation UpdateChapter($id: ID!, $input: ChapterUpdateInput!) {
      updateChapter(id: $id, input: $input) { ${CHAPTER_FULL_FIELDS} }
    }`,
    { id: chapterId, input }
  );
  return mapChapter(result.updateChapter);
}

/**
 * Delete a chapter
 */
export async function deleteChapter(chapterId: number): Promise<void> {
  await graphqlRequest<{ deleteChapter: boolean }>(
    `mutation DeleteChapter($id: ID!) { deleteChapter(id: $id) }`,
    { id: chapterId }
  );
}

/**
 * Get chapters for a specific book
 */
export async function getChaptersByBook(bookId: number): Promise<ChapterSummary[]> {
  return getChapters({ book_id: bookId });
}

/**
 * Renumber chapters sequentially starting from 1
 *
 * Note: This only updates the sequence field, not content.
 * Chapter history is only created when content changes (see database trigger),
 * so renumbering will NOT create history records.
 */
export async function renumberChapters(bookId: number): Promise<void> {
  const chapters = await getChaptersByBook(bookId);

  console.log("[renumberChapters] Starting renumber for book", bookId);
  console.log(
    "[renumberChapters] Current chapters:",
    chapters.map((c) => `${c.id}:seq${c.sequence}`)
  );

  // Sort by current sequence, then by ID for consistent ordering when sequences are equal
  const sortedChapters = [...chapters].sort((a, b) => {
    if (a.sequence !== b.sequence) {
      return a.sequence - b.sequence;
    }
    return a.id - b.id;
  });

  console.log(
    "[renumberChapters] Sorted order:",
    sortedChapters.map((c) => `${c.id}:seq${c.sequence}`)
  );

  // Two-phase renumbering to avoid collisions with backend's auto-reordering:
  // Phase 1: Move all chapters to temporary high sequence numbers (1000+)
  console.log("[renumberChapters] Phase 1: Moving to temp sequences");
  for (let i = 0; i < sortedChapters.length; i++) {
    const chapter = sortedChapters[i]!;
    const tempSequence = 1000 + i;
    console.log(
      `[renumberChapters] Moving chapter ${chapter.id} from seq ${chapter.sequence} to temp ${tempSequence}`
    );
    await updateChapter(chapter.id, { sequence: tempSequence });
  }

  // Phase 2: Move all chapters to final sequential positions (1, 2, 3, ...)
  console.log("[renumberChapters] Phase 2: Moving to final sequences");
  for (let i = 0; i < sortedChapters.length; i++) {
    const chapter = sortedChapters[i]!;
    const finalSequence = i + 1;
    console.log(
      `[renumberChapters] Moving chapter ${chapter.id} from temp to final ${finalSequence}`
    );
    await updateChapter(chapter.id, { sequence: finalSequence });
  }

  console.log("[renumberChapters] Renumbering complete");
}

/**
 * Search within chapter content for a given query string
 */
export async function searchChapterContent(
  bookId: number,
  query: string,
  contextChars = 200
): Promise<ContentSearchResponse> {
  return apiClient.get<ContentSearchResponse>("/chapters/search-content", {
    book_id: bookId,
    query,
    context_chars: contextChars,
  });
}
