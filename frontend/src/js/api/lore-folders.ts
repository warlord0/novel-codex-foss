// src/js/api/lore-folders.ts - Lore folders API (GraphQL-backed; see
// archive/graphql-poc-proposal.md). Exported function names,
// signatures, and the snake_case LoreFolder shape are unchanged from the
// REST implementation this replaces -- callers (PlannerPage.svelte)
// don't need to change at all, only what happens behind these functions.

import { graphqlRequest } from "./graphql-client.ts";
import type { LoreFolder } from "../../types";

interface GraphQLLoreFolder {
  id: string;
  projectId: string;
  name: string;
  parentFolderId: string | null;
  position: number | null;
}

function mapFolder(folder: GraphQLLoreFolder): LoreFolder {
  return {
    id: Number(folder.id),
    project_id: Number(folder.projectId),
    name: folder.name,
    parent_folder_id: folder.parentFolderId === null ? null : Number(folder.parentFolderId),
    position: folder.position,
  };
}

// createdAt/updatedAt dropped -- fetched-but-unused by every consumer,
// and already excluded from create/update input (grep-verified), see
// the LoreFolder type's own comment in api.types.ts.
const FOLDER_FIELDS = "id projectId name parentFolderId position";

/**
 * Get a single lore folder by ID
 */
export async function getLoreFolder(folderId: number): Promise<LoreFolder> {
  const data = await graphqlRequest<{ loreFolder: GraphQLLoreFolder | null }>(
    `query LoreFolder($id: ID!) { loreFolder(id: $id) { ${FOLDER_FIELDS} } }`,
    { id: folderId }
  );
  if (!data.loreFolder) {
    throw new Error(`Lore folder ${folderId} not found`);
  }
  return mapFolder(data.loreFolder);
}

/**
 * Create a new lore folder
 */
export async function createLoreFolder(data: Partial<Omit<LoreFolder, "id">>): Promise<LoreFolder> {
  const input: Record<string, unknown> = {
    projectId: data.project_id,
    name: data.name,
  };
  if ("parent_folder_id" in data) input.parentFolderId = data.parent_folder_id;
  if ("position" in data) input.position = data.position;

  const result = await graphqlRequest<{ createLoreFolder: GraphQLLoreFolder }>(
    `mutation CreateLoreFolder($input: LoreFolderCreateInput!) {
      createLoreFolder(input: $input) { ${FOLDER_FIELDS} }
    }`,
    { input }
  );
  return mapFolder(result.createLoreFolder);
}

/**
 * Update a lore folder
 *
 * Only fields actually present as keys on `data` are sent -- an omitted
 * key leaves that field untouched server-side, while an explicit
 * `parent_folder_id: null` moves the folder to root. Matches how the
 * REST endpoint this replaces used Pydantic's model_fields_set.
 */
export async function updateLoreFolder(
  folderId: number,
  data: Partial<Omit<LoreFolder, "id">>
): Promise<LoreFolder> {
  const input: Record<string, unknown> = {};
  if ("name" in data) input.name = data.name;
  if ("parent_folder_id" in data) input.parentFolderId = data.parent_folder_id;
  if ("position" in data) input.position = data.position;

  const result = await graphqlRequest<{ updateLoreFolder: GraphQLLoreFolder }>(
    `mutation UpdateLoreFolder($id: ID!, $input: LoreFolderUpdateInput!) {
      updateLoreFolder(id: $id, input: $input) { ${FOLDER_FIELDS} }
    }`,
    { id: folderId, input }
  );
  return mapFolder(result.updateLoreFolder);
}

/**
 * Delete a lore folder
 */
export async function deleteLoreFolder(folderId: number): Promise<void> {
  await graphqlRequest<{ deleteLoreFolder: boolean }>(
    `mutation DeleteLoreFolder($id: ID!) { deleteLoreFolder(id: $id) }`,
    { id: folderId }
  );
}

/**
 * Get lore folders by project (flat list)
 */
export async function getLoreFoldersByProject(projectId: number): Promise<LoreFolder[]> {
  const data = await graphqlRequest<{ loreFoldersFlat: GraphQLLoreFolder[] }>(
    `query LoreFoldersFlat($projectId: ID!) { loreFoldersFlat(projectId: $projectId) { ${FOLDER_FIELDS} } }`,
    { projectId }
  );
  return data.loreFoldersFlat.map(mapFolder);
}

/**
 * Get root lore folders (folders with no parent)
 */
export async function getRootLoreFolders(projectId: number): Promise<LoreFolder[]> {
  const data = await graphqlRequest<{ loreFolders: GraphQLLoreFolder[] }>(
    `query RootLoreFolders($projectId: ID!) { loreFolders(projectId: $projectId) { ${FOLDER_FIELDS} } }`,
    { projectId }
  );
  return data.loreFolders.map(mapFolder);
}
