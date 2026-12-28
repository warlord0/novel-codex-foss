// src/js/api/wikilinks.ts - Wikilink target index (GraphQL-backed; see
// docs/architecture/wiki-links-and-editor-plan.md). One query, no REST
// equivalent -- the unified id/title lookup across lore documents,
// characters, and chapters never existed before this feature needed it.

import { graphqlRequest } from "./graphql-client.ts";
import type { WikilinkTargets } from "../../types";

interface GraphQLWikilinkTargets {
  loreDocuments: { id: string; title: string }[];
  characters: { id: string; name: string }[];
  chapters: { id: string; title: string; bookId: string }[];
}

/**
 * Get the project-wide id/title index [[...]] links resolve against, and
 * editor autocomplete suggests from. No limit/skip -- deliberately
 * unbounded on the backend, so this always returns everything.
 */
export async function getWikilinkTargets(projectId: number): Promise<WikilinkTargets> {
  const data = await graphqlRequest<{ wikilinkTargets: GraphQLWikilinkTargets }>(
    `query WikilinkTargets($projectId: ID!) {
      wikilinkTargets(projectId: $projectId) {
        loreDocuments { id title }
        characters { id name }
        chapters { id title bookId }
      }
    }`,
    { projectId }
  );
  const targets = data.wikilinkTargets;
  return {
    lore_documents: targets.loreDocuments.map((d) => ({ id: Number(d.id), title: d.title })),
    characters: targets.characters.map((c) => ({ id: Number(c.id), name: c.name })),
    chapters: targets.chapters.map((c) => ({
      id: Number(c.id),
      title: c.title,
      book_id: Number(c.bookId),
    })),
  };
}
