// src/js/api/projects.ts - Projects API (GraphQL-backed; see
// archive/graphql-poc-proposal.md "Phase 6: Project + Book").
// Exported function names, signatures, and the snake_case Project shape
// are unchanged from the REST implementation this replaces -- callers
// don't need to change at all, only what happens behind these functions.

import { graphqlRequest } from "./graphql-client.ts";
import type { Project, ListQueryParams } from "../../types";

export interface GraphQLProject {
  id: string;
  title: string;
}

export function mapProject(project: GraphQLProject): Project {
  return {
    id: Number(project.id),
    title: project.title,
  };
}

// description/createdAt dropped -- fetched-but-unused by every
// consumer, and description is never actually supplied as create/update
// input either (grep-verified), see the Project type's own comment in
// api.types.ts. Exported so timeline.ts's combined getTimelinePageData
// query can select the exact same fields without duplicating this list.
export const PROJECT_FIELDS = "id title";

/**
 * Get all projects
 */
export async function getProjects(params: ListQueryParams = {}): Promise<Project[]> {
  const data = await graphqlRequest<{ projects: GraphQLProject[] }>(
    `query Projects($skip: Int, $limit: Int) { projects(skip: $skip, limit: $limit) { ${PROJECT_FIELDS} } }`,
    { skip: params.skip, limit: params.limit }
  );
  return data.projects.map(mapProject);
}

/**
 * Get a single project by ID
 */
export async function getProject(projectId: number): Promise<Project> {
  const data = await graphqlRequest<{ project: GraphQLProject | null }>(
    `query Project($id: ID!) { project(id: $id) { ${PROJECT_FIELDS} } }`,
    { id: projectId }
  );
  if (!data.project) {
    throw new Error(`Project ${projectId} not found`);
  }
  return mapProject(data.project);
}

/**
 * Create a new project
 */
export async function createProject(data: Partial<Omit<Project, "id">>): Promise<Project> {
  const input = { title: data.title };
  const result = await graphqlRequest<{ createProject: GraphQLProject }>(
    `mutation CreateProject($input: ProjectCreateInput!) {
      createProject(input: $input) { ${PROJECT_FIELDS} }
    }`,
    { input }
  );
  return mapProject(result.createProject);
}

/**
 * Update a project's title.
 *
 * The backend's ProjectUpdateInput is full-replace on description (an
 * omitted description clears it) -- but no real caller has ever
 * supplied one, so this client never sent it over the wire regardless
 * (JSON.stringify drops undefined keys), and description was dropped
 * from the Project type entirely as unused. If a description-editing
 * UI is ever added, this needs a real value to send, not silence.
 */
export async function updateProject(
  projectId: number,
  data: Partial<Omit<Project, "id">>
): Promise<Project> {
  const input = { title: data.title };
  const result = await graphqlRequest<{ updateProject: GraphQLProject }>(
    `mutation UpdateProject($id: ID!, $input: ProjectUpdateInput!) {
      updateProject(id: $id, input: $input) { ${PROJECT_FIELDS} }
    }`,
    { id: projectId, input }
  );
  return mapProject(result.updateProject);
}

/**
 * Delete a project
 */
export async function deleteProject(projectId: number): Promise<void> {
  await graphqlRequest<{ deleteProject: boolean }>(
    `mutation DeleteProject($id: ID!) { deleteProject(id: $id) }`,
    { id: projectId }
  );
}
