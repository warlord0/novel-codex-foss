// src/js/api/name-registry.ts - Character name registry endpoints
// (GraphQL-backed; see archive/graphql-poc-proposal.md
// "Phase 12"). Only id/name/occurrences/status/matchedCharacterName/
// firstSeen/ignored are selected -- projectId/matchedCharacterId/
// createdAt/updatedAt are fetched-but-unused by NameRegistryPage.svelte,
// the only consumer (grep-verified).

import { graphqlRequest } from "./graphql-client.ts";
import type { NameRegistryEntry } from "../../types";

interface GraphQLNameRegistryEntry {
  id: string;
  name: string;
  occurrences: number;
  status: "known" | "same-forename" | "new";
  matchedCharacterName: string | null;
  firstSeen: string | null;
  ignored: boolean;
}

function mapEntry(entry: GraphQLNameRegistryEntry): NameRegistryEntry {
  return {
    id: Number(entry.id),
    name: entry.name,
    occurrences: entry.occurrences,
    status: entry.status,
    matched_character_name: entry.matchedCharacterName,
    first_seen: entry.firstSeen,
    ignored: entry.ignored,
  };
}

const NAME_REGISTRY_FIELDS = "id name occurrences status matchedCharacterName firstSeen ignored";

/**
 * List scanned/checked candidate names for a project, most-mentioned first.
 */
export async function getNameRegistry(
  projectId: number,
  includeIgnored = false
): Promise<NameRegistryEntry[]> {
  const data = await graphqlRequest<{ nameRegistry: GraphQLNameRegistryEntry[] }>(
    `query NameRegistry($projectId: ID!, $includeIgnored: Boolean, $limit: Int) {
      nameRegistry(projectId: $projectId, includeIgnored: $includeIgnored, limit: $limit) {
        ${NAME_REGISTRY_FIELDS}
      }
    }`,
    { projectId, includeIgnored, limit: 1000 }
  );
  return data.nameRegistry.map(mapEntry);
}

/**
 * Toggle a registry entry's ignored flag.
 */
export async function setNameRegistryIgnored(
  id: number,
  ignored: boolean
): Promise<NameRegistryEntry> {
  const data = await graphqlRequest<{ updateNameRegistryEntry: GraphQLNameRegistryEntry }>(
    `mutation UpdateNameRegistryEntry($id: ID!, $ignored: Boolean!) {
      updateNameRegistryEntry(id: $id, ignored: $ignored) { ${NAME_REGISTRY_FIELDS} }
    }`,
    { id, ignored }
  );
  return mapEntry(data.updateNameRegistryEntry);
}
