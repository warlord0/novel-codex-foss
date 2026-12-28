// src/js/api/series.ts - Series API (GraphQL-backed for core CRUD; see
// archive/graphql-poc-proposal.md "Phase 6: Project + Series +
// Book"). Exported function names, signatures, and the snake_case Series
// shape are unchanged from the REST implementation this replaces --
// callers don't need to change at all, only what happens behind these
// functions.
//
// Cover image upload stays REST-only, same reasoning as Book: multipart
// file I/O doesn't fit GraphQL cleanly, and REST's upload handler
// (routes/series.py) is where the only cover-image logic should live.

import { apiClient } from "./client.ts";
import { graphqlRequest } from "./graphql-client.ts";
import type { Series, ProjectQueryParams } from "../../types";

interface GraphQLSeries {
  id: string;
  projectId: string;
  title: string;
  description: string | null;
  coverImage: string | null;
  genres: string | null;
}

function mapSeries(series: GraphQLSeries): Series {
  return {
    id: Number(series.id),
    project_id: Number(series.projectId),
    title: series.title,
    description: series.description,
    cover_image: series.coverImage,
    genres: series.genres,
  };
}

// rating/createdAt dropped -- fetched-but-unused by every consumer, and
// never passed as create/update input either (grep-verified), see the
// Series type's own comment in api.types.ts.
const SERIES_FIELDS = "id projectId title description coverImage genres";

/**
 * Get all series
 */
export async function getSeries(params: ProjectQueryParams = {}): Promise<Series[]> {
  const data = await graphqlRequest<{ seriesList: GraphQLSeries[] }>(
    `query SeriesList($projectId: ID, $search: String, $skip: Int, $limit: Int) {
      seriesList(projectId: $projectId, search: $search, skip: $skip, limit: $limit) { ${SERIES_FIELDS} }
    }`,
    {
      projectId: params.project_id,
      search: typeof params.search === "string" ? params.search : undefined,
      skip: params.skip,
      limit: params.limit,
    }
  );
  return data.seriesList.map(mapSeries);
}

/**
 * Get a single series by ID
 */
export async function getSeriesById(seriesId: number): Promise<Series> {
  const data = await graphqlRequest<{ series: GraphQLSeries | null }>(
    `query SeriesById($id: ID!) { series(id: $id) { ${SERIES_FIELDS} } }`,
    { id: seriesId }
  );
  if (!data.series) {
    throw new Error(`Series ${seriesId} not found`);
  }
  return mapSeries(data.series);
}

/**
 * Create a new series
 */
export async function createSeries(data: Partial<Omit<Series, "id">>): Promise<Series> {
  const input = {
    projectId: data.project_id,
    title: data.title,
    description: data.description,
    genres: data.genres,
  };
  const result = await graphqlRequest<{ createSeries: GraphQLSeries }>(
    `mutation CreateSeries($input: SeriesCreateInput!) {
      createSeries(input: $input) { ${SERIES_FIELDS} }
    }`,
    { input }
  );
  return mapSeries(result.createSeries);
}

/**
 * Update a series
 *
 * Uniform skip-if-not-provided partial update, matching REST's
 * update_series exactly -- every field left unset stays untouched.
 */
export async function updateSeries(
  seriesId: number,
  data: Partial<Omit<Series, "id">>
): Promise<Series> {
  const input = {
    title: data.title,
    description: data.description,
    genres: data.genres,
  };
  const result = await graphqlRequest<{ updateSeries: GraphQLSeries }>(
    `mutation UpdateSeries($id: ID!, $input: SeriesUpdateInput!) {
      updateSeries(id: $id, input: $input) { ${SERIES_FIELDS} }
    }`,
    { id: seriesId, input }
  );
  return mapSeries(result.updateSeries);
}

/**
 * Delete a series
 */
export async function deleteSeries(seriesId: number): Promise<void> {
  await graphqlRequest<{ deleteSeries: boolean }>(
    `mutation DeleteSeries($id: ID!) { deleteSeries(id: $id) }`,
    { id: seriesId }
  );
}

/**
 * Get series by project
 */
export async function getSeriesByProject(projectId: number): Promise<Series[]> {
  return getSeries({ project_id: projectId });
}

/**
 * Upload cover image for a series
 */
export async function uploadSeriesCover(seriesId: number, file: File): Promise<Series> {
  const formData = new FormData();
  formData.append("file", file);
  return apiClient.upload<Series>(`/series/${seriesId}/cover-image`, formData);
}
