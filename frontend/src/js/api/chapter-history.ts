// src/js/api/chapter-history.ts - Chapter history API (GraphQL-backed;
// see archive/graphql-poc-proposal.md "Phase 12"). Read-only --
// history rows are inserted by a SQLite trigger on content change, never
// written via the API.
//
// Only id/title/content/wordCount/historyCreatedAt are selected --
// chapterId/bookId/sequence/createdAt/updatedAt are fetched-but-unused by
// ChapterHistoryModal.svelte, the only consumer (grep-verified).
//
// REST's unfiltered GET /chapter-history/ (chapterHistoryAPI.getAll) had
// zero real callers and isn't ported -- only the by-chapter form is used.

import { graphqlRequest } from "./graphql-client.ts";
import type { ChapterHistory } from "../../types";

interface GraphQLChapterHistory {
  id: string;
  title: string;
  content: string | null;
  wordCount: number | null;
  historyCreatedAt: string;
}

function mapChapterHistory(entry: GraphQLChapterHistory): ChapterHistory {
  return {
    id: Number(entry.id),
    title: entry.title,
    content: entry.content ?? "",
    word_count: entry.wordCount,
    history_created_at: entry.historyCreatedAt,
  };
}

export const chapterHistoryAPI = {
  getByChapter: async (chapterId: number): Promise<ChapterHistory[]> => {
    const data = await graphqlRequest<{ chapterHistory: GraphQLChapterHistory[] }>(
      `query ChapterHistory($chapterId: ID!) {
        chapterHistory(chapterId: $chapterId) { id title content wordCount historyCreatedAt }
      }`,
      { chapterId }
    );
    return data.chapterHistory.map(mapChapterHistory);
  },
};
