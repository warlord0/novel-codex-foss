// src/js/api/graphql-client.ts - Thin GraphQL client, shared across every
// GraphQL-backed domain (Lore, Project, Book -- see
// archive/graphql-poc-proposal.md). No Apollo/urql -- a
// single request/response POST is all this needs, matching the plain
// fetch-wrapper style of client.ts rather than adding client-state/cache
// machinery this app has no use for.

import CONFIG from "../config.ts";
import { markLoggedOut } from "../state/auth-state.svelte.ts";

export class GraphQLRequestError extends Error {
  errors: readonly { message: string }[];

  constructor(errors: readonly { message: string }[]) {
    super(errors[0]?.message || "GraphQL request failed");
    this.name = "GraphQLRequestError";
    this.errors = errors;
  }
}

interface GraphQLResponse<T> {
  data: T | null;
  errors?: { message: string }[];
}

export async function graphqlRequest<T>(
  query: string,
  variables: Record<string, unknown> = {}
): Promise<T> {
  const response = await fetch(CONFIG.GRAPHQL_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, variables }),
  });

  if (response.status === 401) {
    markLoggedOut();
    throw new GraphQLRequestError([{ message: "Please log in again" }]);
  }

  // Ariadne returns 400 (not 200) when a non-nullable field's resolver
  // errors -- e.g. every Project/Book mutation returns Project!/Book!/
  // Boolean!, so a not-found error nullifies the whole `data` object per
  // GraphQL's null-propagation rule, and Ariadne maps that to 400
  // (confirmed live in archive/graphql-poc-proposal.md "Phase
  // 6: Project + Book"). Both 200 and 400 carry a valid GraphQL response
  // body with a real `errors` array, so parse first and check `errors`
  // before falling back to a generic HTTP-status error -- checking
  // `response.ok` first (the original approach here) discarded the real
  // server message ("Book 5 not found") in favor of a useless "HTTP 400"
  // for every mutation not-found case.
  let result: GraphQLResponse<T>;
  try {
    result = await response.json();
  } catch {
    throw new GraphQLRequestError([{ message: `GraphQL request failed: HTTP ${response.status}` }]);
  }

  if (result.errors && result.errors.length > 0) {
    throw new GraphQLRequestError(result.errors);
  }
  if (!response.ok || result.data === null) {
    throw new GraphQLRequestError([{ message: `GraphQL request failed: HTTP ${response.status}` }]);
  }

  return result.data;
}
