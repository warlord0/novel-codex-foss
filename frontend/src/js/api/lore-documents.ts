// src/js/api/lore-documents.ts - Lore documents API (GraphQL-backed; see
// archive/graphql-poc-proposal.md). Exported function names,
// signatures, and the snake_case LoreDocument shape are unchanged from
// the REST implementation this replaces -- callers (PlannerPage.svelte,
// LoreEditor.svelte) don't need to change at all.

import { graphqlRequest } from "./graphql-client.ts";
import type { LoreDocument } from "../../types";

interface GraphQLLoreDocument {
  id: string;
  projectId: string;
  folderId: string | null;
  title: string;
  content: string | null;
  contentPreview: string | null;
  position: number | null;
  isArchived: boolean;
}

// List operations request contentPreview only, matching REST's list
// endpoint (deliberately lightweight -- some documents run to 100k+
// chars, not something to pull for every row of a folder listing).
// Only single-item fetch and the mutations (which REST's own endpoints
// return full content for too) request the real `content` field.
//
// createdAt/updatedAt dropped -- fetched-but-unused by every consumer,
// and already excluded from create/update input (grep-verified), see
// the LoreDocumentSummary type's own comment in api.types.ts.
function mapDocument(doc: GraphQLLoreDocument): LoreDocument {
  return {
    id: Number(doc.id),
    project_id: Number(doc.projectId),
    folder_id: doc.folderId === null ? null : Number(doc.folderId),
    title: doc.title,
    content: doc.content ?? "",
    content_preview: doc.contentPreview,
    position: doc.position,
    is_archived: doc.isArchived,
  };
}

const DOCUMENT_LIST_FIELDS = "id projectId folderId title contentPreview position isArchived";
const DOCUMENT_FULL_FIELDS =
  "id projectId folderId title content contentPreview position isArchived";

/**
 * Get a single lore document by ID
 */
export async function getLoreDocument(documentId: number): Promise<LoreDocument> {
  const data = await graphqlRequest<{ loreDocument: GraphQLLoreDocument | null }>(
    `query LoreDocument($id: ID!) { loreDocument(id: $id) { ${DOCUMENT_FULL_FIELDS} } }`,
    { id: documentId }
  );
  if (!data.loreDocument) {
    throw new Error(`Lore document ${documentId} not found`);
  }
  return mapDocument(data.loreDocument);
}

/**
 * Create a new lore document
 */
export async function createLoreDocument(
  data: Partial<Omit<LoreDocument, "id">>
): Promise<LoreDocument> {
  const input: Record<string, unknown> = {
    projectId: data.project_id,
    title: data.title,
  };
  if ("folder_id" in data) input.folderId = data.folder_id;
  if ("content" in data) input.content = data.content;
  if ("position" in data) input.position = data.position;

  const result = await graphqlRequest<{ createLoreDocument: GraphQLLoreDocument }>(
    `mutation CreateLoreDocument($input: LoreDocumentCreateInput!) {
      createLoreDocument(input: $input) { ${DOCUMENT_FULL_FIELDS} }
    }`,
    { input }
  );
  return mapDocument(result.createLoreDocument);
}

/**
 * Update a lore document
 *
 * Only fields actually present as keys on `data` are sent -- an omitted
 * key leaves that field untouched server-side, while an explicit
 * `folder_id: null` moves the document to root. Matches how the REST
 * endpoint this replaces used Pydantic's model_fields_set.
 */
export async function updateLoreDocument(
  documentId: number,
  data: Partial<Omit<LoreDocument, "id">>
): Promise<LoreDocument> {
  const input: Record<string, unknown> = {};
  if ("title" in data) input.title = data.title;
  if ("content" in data) input.content = data.content;
  if ("folder_id" in data) input.folderId = data.folder_id;
  if ("position" in data) input.position = data.position;

  const result = await graphqlRequest<{ updateLoreDocument: GraphQLLoreDocument }>(
    `mutation UpdateLoreDocument($id: ID!, $input: LoreDocumentUpdateInput!) {
      updateLoreDocument(id: $id, input: $input) { ${DOCUMENT_FULL_FIELDS} }
    }`,
    { id: documentId, input }
  );
  return mapDocument(result.updateLoreDocument);
}

/**
 * Delete a lore document permanently. Prefer archiveLoreDocument for the
 * normal "remove from view" case — this cannot be undone.
 */
export async function deleteLoreDocument(documentId: number): Promise<void> {
  await graphqlRequest<{ deleteLoreDocument: boolean }>(
    `mutation DeleteLoreDocument($id: ID!) { deleteLoreDocument(id: $id) }`,
    { id: documentId }
  );
}

/**
 * Archive a lore document: hides it from default listings and search, and
 * drops it from the FTS/embedding indexes, without deleting it. Recoverable
 * with unarchiveLoreDocument.
 */
export async function archiveLoreDocument(documentId: number): Promise<LoreDocument> {
  const result = await graphqlRequest<{ archiveLoreDocument: GraphQLLoreDocument }>(
    `mutation ArchiveLoreDocument($id: ID!) { archiveLoreDocument(id: $id) { ${DOCUMENT_FULL_FIELDS} } }`,
    { id: documentId }
  );
  return mapDocument(result.archiveLoreDocument);
}

/**
 * Restore an archived lore document to normal visibility.
 */
export async function unarchiveLoreDocument(documentId: number): Promise<LoreDocument> {
  const result = await graphqlRequest<{ unarchiveLoreDocument: GraphQLLoreDocument }>(
    `mutation UnarchiveLoreDocument($id: ID!) { unarchiveLoreDocument(id: $id) { ${DOCUMENT_FULL_FIELDS} } }`,
    { id: documentId }
  );
  return mapDocument(result.unarchiveLoreDocument);
}

/**
 * Get root lore documents (documents with no folder)
 */
export async function getRootLoreDocuments(projectId: number): Promise<LoreDocument[]> {
  const data = await graphqlRequest<{ loreDocuments: GraphQLLoreDocument[] }>(
    `query RootLoreDocuments($projectId: ID!) {
      loreDocuments(projectId: $projectId) { ${DOCUMENT_LIST_FIELDS} }
    }`,
    { projectId }
  );
  return data.loreDocuments.filter((doc) => doc.folderId === null).map(mapDocument);
}

/**
 * Get lore documents by project. Pass includeArchived to also fetch archived
 * documents (excluded by default).
 *
 * Fetches the whole project's lore in one page — callers use this to load
 * everything up front for client-side tree browsing, not for paginated
 * lists. GraphQL doesn't need REST's limit=5000 override here: this query
 * has no default page size to begin with.
 */
export async function getLoreDocumentsByProject(
  projectId: number,
  includeArchived = false
): Promise<LoreDocument[]> {
  const data = await graphqlRequest<{ loreDocuments: GraphQLLoreDocument[] }>(
    `query LoreDocumentsByProject($projectId: ID!, $includeArchived: Boolean) {
      loreDocuments(projectId: $projectId, includeArchived: $includeArchived) { ${DOCUMENT_LIST_FIELDS} }
    }`,
    { projectId, includeArchived }
  );
  return data.loreDocuments.map(mapDocument);
}

/**
 * Get lore documents by folder
 */
export async function getLoreDocumentsByFolder(folderId: number): Promise<LoreDocument[]> {
  const data = await graphqlRequest<{
    loreFolder: { documents: GraphQLLoreDocument[] } | null;
  }>(
    `query LoreDocumentsByFolder($folderId: ID!) {
      loreFolder(id: $folderId) { documents { ${DOCUMENT_LIST_FIELDS} } }
    }`,
    { folderId }
  );
  return (data.loreFolder?.documents ?? []).map(mapDocument);
}
