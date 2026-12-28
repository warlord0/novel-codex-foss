// src/js/api/search.ts - Hybrid search API (RRF fusion of BM25 + semantic)

import { apiClient } from "./client.ts";

export interface HybridChapterResult {
  chapter_id: number;
  rrf_score: number;
  title?: string;
  book_id?: number;
  project_id?: number;
  sequence?: number;
  fts_rank?: number;
  snippet?: string;
  distance?: number;
  content_preview?: string;
}

export interface HybridLoreResult {
  document_id: number;
  rrf_score: number;
  title?: string;
  project_id?: number;
  folder_id?: number | null;
  fts_rank?: number;
  snippet?: string;
  distance?: number;
  content_preview?: string;
}

export interface HybridCharacterResult {
  character_id: number;
  rrf_score: number;
  name?: string;
  project_id?: number;
  aliases?: string | null;
  fts_rank?: number;
  snippet?: string;
  distance?: number;
  description_preview?: string;
}

interface HybridResponse<T> {
  query: string;
  k: number;
  results: T[];
}

function searchParams(q: string, k: number, projectId?: number): Record<string, string | number> {
  return projectId !== undefined ? { q, k, project_id: projectId } : { q, k };
}

export async function hybridSearchChapters(
  q: string,
  k = 10,
  projectId?: number
): Promise<HybridChapterResult[]> {
  const response = await apiClient.get<HybridResponse<HybridChapterResult>>(
    "/search/hybrid/chapters",
    searchParams(q, k, projectId)
  );
  return response.results;
}

export async function hybridSearchLore(
  q: string,
  k = 10,
  projectId?: number
): Promise<HybridLoreResult[]> {
  const response = await apiClient.get<HybridResponse<HybridLoreResult>>(
    "/search/hybrid/lore",
    searchParams(q, k, projectId)
  );
  return response.results;
}

export async function hybridSearchCharacters(
  q: string,
  k = 10,
  projectId?: number
): Promise<HybridCharacterResult[]> {
  const response = await apiClient.get<HybridResponse<HybridCharacterResult>>(
    "/search/hybrid/characters",
    searchParams(q, k, projectId)
  );
  return response.results;
}
