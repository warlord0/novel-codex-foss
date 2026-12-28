// src/js/api/acts.ts - Acts API (GraphQL-backed; see
// archive/graphql-poc-proposal.md "Phase 8: Act"). Exported
// function names, signatures, and the snake_case Act shape are unchanged
// from the REST implementation this replaces -- PlannerPage.svelte (the
// only caller) needs no changes, only what happens behind these functions.

import { graphqlRequest } from "./graphql-client.ts";
import type { Act, BookQueryParams } from "../../types";

interface GraphQLAct {
  id: string;
  bookId: string;
  title: string;
  sequence: number;
  startsAtChapter: number;
  description: string | null;
}

function mapAct(act: GraphQLAct): Act {
  return {
    id: Number(act.id),
    book_id: Number(act.bookId),
    title: act.title,
    sequence: act.sequence,
    starts_at_chapter: act.startsAtChapter,
    description: act.description,
  };
}

// createdAt/updatedAt dropped -- fetched-but-unused by every consumer
// (grep-verified), see the Act type's own comment in api.types.ts.
const ACT_FIELDS = "id bookId title sequence startsAtChapter description";

/**
 * Get all acts
 */
export async function getActs(params: BookQueryParams = {}): Promise<Act[]> {
  const data = await graphqlRequest<{ acts: GraphQLAct[] }>(
    `query Acts($bookId: ID) { acts(bookId: $bookId) { ${ACT_FIELDS} } }`,
    { bookId: params.book_id }
  );
  return data.acts.map(mapAct);
}

/**
 * Get acts by book ID
 */
export async function getActsByBook(bookId: number): Promise<Act[]> {
  return getActs({ book_id: bookId });
}

/**
 * Get a single act by ID
 */
export async function getAct(actId: number): Promise<Act> {
  const data = await graphqlRequest<{ act: GraphQLAct | null }>(
    `query Act($id: ID!) { act(id: $id) { ${ACT_FIELDS} } }`,
    { id: actId }
  );
  if (!data.act) {
    throw new Error(`Act ${actId} not found`);
  }
  return mapAct(data.act);
}

/**
 * Create a new act
 */
export async function createAct(data: Partial<Omit<Act, "id">>): Promise<Act> {
  const input = {
    bookId: data.book_id,
    title: data.title,
    sequence: data.sequence,
    startsAtChapter: data.starts_at_chapter,
    description: data.description,
  };
  const result = await graphqlRequest<{ createAct: GraphQLAct }>(
    `mutation CreateAct($input: ActCreateInput!) {
      createAct(input: $input) { ${ACT_FIELDS} }
    }`,
    { input }
  );
  return mapAct(result.createAct);
}

/**
 * Update an act
 *
 * Uniform skip-if-not-provided partial update, matching REST's
 * update_act exactly -- every field left unset stays untouched.
 */
export async function updateAct(actId: number, data: Partial<Omit<Act, "id">>): Promise<Act> {
  const input = {
    title: data.title,
    sequence: data.sequence,
    startsAtChapter: data.starts_at_chapter,
    description: data.description,
  };
  const result = await graphqlRequest<{ updateAct: GraphQLAct }>(
    `mutation UpdateAct($id: ID!, $input: ActUpdateInput!) {
      updateAct(id: $id, input: $input) { ${ACT_FIELDS} }
    }`,
    { id: actId, input }
  );
  return mapAct(result.updateAct);
}

/**
 * Delete an act
 */
export async function deleteAct(actId: number): Promise<void> {
  await graphqlRequest<{ deleteAct: boolean }>(
    `mutation DeleteAct($id: ID!) { deleteAct(id: $id) }`,
    { id: actId }
  );
}
