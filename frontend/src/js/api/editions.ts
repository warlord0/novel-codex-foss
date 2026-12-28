// src/js/api/editions.ts - Published edition/version control (GraphQL-
// backed; see docs/architecture/edition-control-proposal.md). editions/
// bookEditionDiff are read-only queries; createEdition is the only write
// path -- there is deliberately no update/delete, editions are append-only.

import { graphqlRequest } from "./graphql-client.ts";
import type { Edition, EditionChapterChange, EditionDiff, PublishBookStatus } from "../../types";

interface GraphQLEdition {
  id: string;
  editionNumber: number;
  label: string | null;
  notes: string | null;
  createdAt: string;
}

interface GraphQLEditionChapterChange {
  chapterId: string;
  title: string;
  wordCountDelta: number;
}

interface GraphQLEditionDiff {
  chaptersAdded: { id: string; title: string }[];
  chaptersRemoved: GraphQLEditionChapterChange[];
  chaptersChanged: GraphQLEditionChapterChange[];
  actsChanged: boolean;
  wordCountDelta: number;
}

interface GraphQLPublishBookStatus {
  bookId: string;
  bookTitle: string;
  seriesTitle: string;
  latestEditionNumber: number | null;
  hasUnreleasedChanges: boolean;
  chaptersChangedCount: number;
}

function mapPublishBookStatus(entry: GraphQLPublishBookStatus): PublishBookStatus {
  return {
    book_id: Number(entry.bookId),
    book_title: entry.bookTitle,
    series_title: entry.seriesTitle,
    latest_edition_number: entry.latestEditionNumber,
    has_unreleased_changes: entry.hasUnreleasedChanges,
    chapters_changed_count: entry.chaptersChangedCount,
  };
}

function mapEdition(entry: GraphQLEdition): Edition {
  return {
    id: Number(entry.id),
    edition_number: entry.editionNumber,
    label: entry.label,
    notes: entry.notes,
    created_at: entry.createdAt,
  };
}

function mapChange(entry: GraphQLEditionChapterChange): EditionChapterChange {
  return {
    chapter_id: Number(entry.chapterId),
    title: entry.title,
    word_count_delta: entry.wordCountDelta,
  };
}

function mapDiff(diff: GraphQLEditionDiff): EditionDiff {
  return {
    chapters_added: diff.chaptersAdded.map((c) => ({ id: Number(c.id), title: c.title })),
    chapters_removed: diff.chaptersRemoved.map(mapChange),
    chapters_changed: diff.chaptersChanged.map(mapChange),
    acts_changed: diff.actsChanged,
    word_count_delta: diff.wordCountDelta,
  };
}

export const editionsAPI = {
  /** True if the book has no edition yet, or if live chapters/acts/
   *  front-matter differ from the latest one -- see Book.hasUnreleasedChanges
   *  in schema.graphql. Used to gate the one-time "this will start a draft"
   *  warning in ChapterEditor.svelte's save flow. */
  hasUnreleasedChanges: async (bookId: number): Promise<boolean> => {
    const data = await graphqlRequest<{ book: { hasUnreleasedChanges: boolean } | null }>(
      `query BookHasUnreleasedChanges($id: ID!) {
        book(id: $id) { hasUnreleasedChanges }
      }`,
      { id: bookId }
    );
    return data.book?.hasUnreleasedChanges ?? false;
  },

  getByBook: async (bookId: number): Promise<Edition[]> => {
    const data = await graphqlRequest<{ editions: GraphQLEdition[] }>(
      `query BookEditions($bookId: ID!) {
        editions(bookId: $bookId) { id editionNumber label notes createdAt }
      }`,
      { bookId }
    );
    return data.editions.map(mapEdition);
  },

  getDiff: async (bookId: number, sinceEditionId?: number): Promise<EditionDiff> => {
    const data = await graphqlRequest<{ bookEditionDiff: GraphQLEditionDiff }>(
      `query BookEditionDiff($bookId: ID!, $sinceEditionId: ID) {
        bookEditionDiff(bookId: $bookId, sinceEditionId: $sinceEditionId) {
          chaptersAdded { id title }
          chaptersRemoved { chapterId title wordCountDelta }
          chaptersChanged { chapterId title wordCountDelta }
          actsChanged
          wordCountDelta
        }
      }`,
      { bookId, sinceEditionId: sinceEditionId ?? null }
    );
    return mapDiff(data.bookEditionDiff);
  },

  create: async (
    bookId: number,
    input: { editionNumber?: number; label?: string; notes?: string } = {}
  ): Promise<Edition> => {
    const data = await graphqlRequest<{ createEdition: GraphQLEdition }>(
      `mutation CreateEdition($bookId: ID!, $input: EditionCreateInput!) {
        createEdition(bookId: $bookId, input: $input) {
          id editionNumber label notes createdAt
        }
      }`,
      { bookId, input }
    );
    return mapEdition(data.createEdition);
  },

  /** Batched preflight for PublishExportModal.svelte -- same book selection
   *  export_for_publishing itself uses (publish_to_web, non-null series_id). */
  /** The server folder the publish export writes to. */
  getPublishExportDir: async (): Promise<string> => {
    const data = await graphqlRequest<{ publishExportDir: string }>(
      `query PublishExportDir {
        publishExportDir
      }`
    );
    return data.publishExportDir;
  },

  getPublishExportStatus: async (): Promise<PublishBookStatus[]> => {
    const data = await graphqlRequest<{ publishExportStatus: GraphQLPublishBookStatus[] }>(
      `query PublishExportStatus {
        publishExportStatus {
          bookId
          bookTitle
          seriesTitle
          latestEditionNumber
          hasUnreleasedChanges
          chaptersChangedCount
        }
      }`
    );
    return data.publishExportStatus.map(mapPublishBookStatus);
  },
};
