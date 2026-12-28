// src/js/api/books.ts - Books API (GraphQL-backed for core CRUD; see
// archive/graphql-poc-proposal.md "Phase 6: Project + Book").
// Exported function names, signatures, and the snake_case Book shape are
// unchanged from the REST implementation this replaces -- callers don't
// need to change at all, only what happens behind these functions.
//
// Cover image upload/delete and ePub/Markdown export stay REST-only,
// deliberately: multipart file I/O and binary-blob streaming don't fit
// GraphQL cleanly, and exposing cover fields through a second mutation
// path risks diverging from the thumbnail-generation logic that only
// exists in the REST upload handler (routes/books.py).

import { apiClient } from "./client.ts";
import { graphqlRequest } from "./graphql-client.ts";
import type { Book, ProjectQueryParams, UploadProgressCallback } from "../../types";

interface GraphQLBook {
  id: string;
  title: string;
  synopsis: string | null;
  dedication: string | null;
  wordCount: number;
  projectId: string;
  seriesId: string | null;
  seriesNumber: number | null;
  seriesTitle: string | null;
  coverImage: string | null;
  coverImageThumbnail: string | null;
  coverX: number;
  coverY: number;
  coverZoom: number;
  isbn: string | null;
  asin: string | null;
  goodreadsId: string | null;
  publishedDate: string | null;
  publishToWeb: boolean;
  ageRating: string | null;
  genres: string | null;
  createdAt: string;
  updatedAt: string;
}

function mapBook(book: GraphQLBook): Book {
  return {
    id: Number(book.id),
    title: book.title,
    synopsis: book.synopsis,
    dedication: book.dedication,
    word_count: book.wordCount,
    project_id: Number(book.projectId),
    series_id: book.seriesId === null ? null : Number(book.seriesId),
    series_number: book.seriesNumber,
    series_title: book.seriesTitle,
    cover_image: book.coverImage,
    cover_image_thumbnail: book.coverImageThumbnail,
    cover_x: book.coverX,
    cover_y: book.coverY,
    cover_zoom: book.coverZoom,
    isbn: book.isbn,
    asin: book.asin,
    goodreads_id: book.goodreadsId,
    published_date: book.publishedDate,
    publish_to_web: book.publishToWeb,
    age_rating: book.ageRating,
    genres: book.genres,
    created_at: book.createdAt,
    updated_at: book.updatedAt,
  };
}

const BOOK_FIELDS = `
  id title synopsis dedication wordCount projectId seriesId seriesNumber
  seriesTitle coverImage coverImageThumbnail coverX coverY coverZoom
  isbn asin goodreadsId publishedDate publishToWeb ageRating genres
  createdAt updatedAt
`;

/**
 * Get all books
 */
export async function getBooks(params: ProjectQueryParams = {}): Promise<Book[]> {
  const data = await graphqlRequest<{ books: GraphQLBook[] }>(
    `query Books($projectId: ID, $search: String, $skip: Int, $limit: Int) {
      books(projectId: $projectId, search: $search, skip: $skip, limit: $limit) { ${BOOK_FIELDS} }
    }`,
    {
      projectId: params.project_id,
      search: typeof params.search === "string" ? params.search : undefined,
      skip: params.skip,
      limit: params.limit,
    }
  );
  return data.books.map(mapBook);
}

/**
 * Get a single book by ID
 */
export async function getBook(bookId: number): Promise<Book> {
  const data = await graphqlRequest<{ book: GraphQLBook | null }>(
    `query Book($id: ID!) { book(id: $id) { ${BOOK_FIELDS} } }`,
    { id: bookId }
  );
  if (!data.book) {
    throw new Error(`Book ${bookId} not found`);
  }
  return mapBook(data.book);
}

function toCreateInput(data: Partial<Omit<Book, "id" | "created_at" | "updated_at">>) {
  return {
    projectId: data.project_id,
    title: data.title,
    synopsis: data.synopsis,
    dedication: data.dedication,
    wordCount: data.word_count ?? undefined,
    seriesId: data.series_id,
    seriesNumber: data.series_number,
    asin: data.asin,
    isbn: data.isbn,
    goodreadsId: data.goodreads_id,
    publishedDate: data.published_date,
    publishToWeb: data.publish_to_web ?? undefined,
    ageRating: data.age_rating,
    genres: data.genres,
  };
}

/**
 * Create a new book
 */
export async function createBook(
  data: Partial<Omit<Book, "id" | "created_at" | "updated_at">>
): Promise<Book> {
  const result = await graphqlRequest<{ createBook: GraphQLBook }>(
    `mutation CreateBook($input: BookCreateInput!) {
      createBook(input: $input) { ${BOOK_FIELDS} }
    }`,
    { input: toCreateInput(data) }
  );
  return mapBook(result.createBook);
}

/**
 * Update a book
 *
 * Matches REST's update_book exactly: title/synopsis/dedication/metadata
 * fields are always overwritten (even to null), while wordCount/seriesId/
 * seriesNumber are only applied when explicitly provided -- there is no
 * way to clear a book's series through this call, same limitation REST
 * already has (archive/graphql-poc-proposal.md "Phase 6").
 */
export async function updateBook(
  bookId: number,
  data: Partial<Omit<Book, "id" | "created_at" | "updated_at">>
): Promise<Book> {
  const input = {
    title: data.title,
    synopsis: data.synopsis,
    dedication: data.dedication,
    wordCount: data.word_count,
    seriesId: data.series_id,
    seriesNumber: data.series_number,
    asin: data.asin,
    isbn: data.isbn,
    goodreadsId: data.goodreads_id,
    publishedDate: data.published_date,
    publishToWeb: data.publish_to_web,
    ageRating: data.age_rating,
    genres: data.genres,
  };
  const result = await graphqlRequest<{ updateBook: GraphQLBook }>(
    `mutation UpdateBook($id: ID!, $input: BookUpdateInput!) {
      updateBook(id: $id, input: $input) { ${BOOK_FIELDS} }
    }`,
    { id: bookId, input }
  );
  return mapBook(result.updateBook);
}

/**
 * Delete a book
 */
export async function deleteBook(bookId: number): Promise<void> {
  await graphqlRequest<{ deleteBook: boolean }>(
    `mutation DeleteBook($id: ID!) { deleteBook(id: $id) }`,
    { id: bookId }
  );
}

/**
 * Upload cover image for a book
 */
export async function uploadCover(
  bookId: number,
  file: File,
  onProgress: UploadProgressCallback | null = null
): Promise<Book> {
  const formData = new FormData();
  formData.append("file", file);

  // If progress callback provided, use XMLHttpRequest for progress tracking
  if (onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();

      xhr.upload.addEventListener("progress", (e) => {
        if (e.lengthComputable) {
          const percentComplete = (e.loaded / e.total) * 100;
          onProgress(percentComplete);
        }
      });

      xhr.addEventListener("load", () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(JSON.parse(xhr.responseText) as Book);
        } else {
          reject(new Error(`Upload failed: ${xhr.statusText}`));
        }
      });

      xhr.addEventListener("error", () => {
        reject(new Error("Upload failed"));
      });

      xhr.open("POST", `${apiClient.baseURL}/books/${bookId}/cover-image`);
      xhr.send(formData);
    });
  }

  // Otherwise use standard fetch
  return apiClient.upload<Book>(`/books/${bookId}/cover-image`, formData);
}

/**
 * Delete cover image for a book
 */
export async function deleteCover(bookId: number): Promise<Book> {
  return apiClient.delete<Book>(`/books/${bookId}/cover-image`);
}

/**
 * Get books by series
 */
export async function getBooksBySeries(seriesId: number): Promise<Book[]> {
  const books = await getBooks();
  return books
    .filter((book) => book.series_id === seriesId)
    .sort((a, b) => (a.series_number || 0) - (b.series_number || 0));
}

/**
 * Export a book as ePUB file
 * Downloads the file directly to the user's device
 * Filename format: [series] - [seq] - [title].epub
 */
export async function exportBookAsEpub(
  bookId: number,
  bookTitle: string,
  seriesTitle?: string | null,
  seriesNumber?: number | null
): Promise<void> {
  const url = `${apiClient.baseURL}/books/${bookId}/export-epub`;

  const response = await fetch(url, {
    method: "GET",
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(errorText || "Failed to export book as ePUB");
  }

  // Get the blob from the response
  const blob = await response.blob();

  // Build filename: [series] - [seq] - [title].epub
  let baseName: string;
  if (seriesTitle && seriesNumber) {
    const paddedSeq = seriesNumber.toString().padStart(2, "0");
    baseName = `${seriesTitle} - ${paddedSeq} - ${bookTitle}`;
  } else if (seriesTitle) {
    baseName = `${seriesTitle} - ${bookTitle}`;
  } else {
    baseName = bookTitle;
  }

  // Sanitize the full filename
  const sanitizedName = baseName
    .replaceAll(/[^a-z0-9 -]/gi, "")
    .replaceAll(/\s+/g, " ")
    .trim();
  const filename = `${sanitizedName}.epub`;

  // Create a temporary anchor element to trigger download
  const downloadUrl = globalThis.URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = downloadUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();

  // Clean up
  anchor.remove();
  globalThis.URL.revokeObjectURL(downloadUrl);
}

/**
 * Export a book as it stood at a specific past edition (docs/architecture/
 * edition-control-proposal.md) -- unlike exportBookAsEpub (always live
 * content, a preview of the next, unreleased edition), this reproduces
 * exactly what that edition looked like even if the book has since moved
 * on to a later one.
 */
export async function exportBookEditionAsEpub(
  bookId: number,
  editionId: number,
  editionNumber: number,
  bookTitle: string
): Promise<void> {
  const url = `${apiClient.baseURL}/books/${bookId}/editions/${editionId}/export-epub`;

  const response = await fetch(url, { method: "GET" });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(errorText || "Failed to export edition as ePUB");
  }

  const blob = await response.blob();

  const sanitizedName = bookTitle
    .replaceAll(/[^a-z0-9 -]/gi, "")
    .replaceAll(/\s+/g, " ")
    .trim();
  const filename = `${sanitizedName} - Edition ${editionNumber}.epub`;

  const downloadUrl = globalThis.URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = downloadUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();

  anchor.remove();
  globalThis.URL.revokeObjectURL(downloadUrl);
}

/**
 * Export a book's chapters as a Markdown zip file
 */
export async function exportBookAsMarkdown(bookId: number, bookTitle: string): Promise<void> {
  const url = `${apiClient.baseURL}/books/${bookId}/export-markdown`;

  const response = await fetch(url, { method: "GET" });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(errorText || "Failed to export book as Markdown");
  }

  const blob = await response.blob();
  const filename = bookTitle
    .toLowerCase()
    .replaceAll(/[^a-z0-9 ]/g, "")
    .trim()
    .replaceAll(/\s+/g, "-")
    .concat("-markdown.zip");

  const downloadUrl = globalThis.URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = downloadUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  globalThis.URL.revokeObjectURL(downloadUrl);
}
