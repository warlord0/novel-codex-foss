"""Name registry handlers for Novel Codex MCP Server (GraphQL-backed; see
archive/graphql-poc-proposal.md "Phase 12"). Both tools pass
their result straight through to the LLM caller without picking fields,
so the GraphQL queries below select every field REST's response carried
-- see name_registry_entry_from_graphql/name_availability_from_graphql
in utils.py for why those mappers aren't trimmed like most others."""

from typing import Any

from ..utils import (
    graphql_call,
    name_availability_from_graphql,
    name_registry_entry_from_graphql,
)

_CHECK_NAME_AVAILABILITY_QUERY = """
query CheckNameAvailability($projectId: ID!, $name: String!) {
  checkNameAvailability(projectId: $projectId, name: $name) {
    name status matchedTo matchedCharacterId
  }
}
"""

_LIST_PROJECTS_QUERY = "query ListProjects { projects { id title } }"

_NAME_REGISTRY_QUERY = """
query NameRegistry($projectId: ID!, $includeIgnored: Boolean, $limit: Int) {
  nameRegistry(projectId: $projectId, includeIgnored: $includeIgnored, limit: $limit) {
    id projectId name occurrences status matchedCharacterId matchedCharacterName
    firstSeen ignored createdAt updatedAt
  }
}
"""


async def handle_check_name_availability(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle check_name_availability tool call."""
    name = arguments["name"]

    if arguments.get("all_projects"):
        return await _check_name_across_all_projects(name)

    if "project_id" not in arguments:
        return {"error": "Provide project_id, or set all_projects=true to check every project"}
    response = await graphql_call(
        _CHECK_NAME_AVAILABILITY_QUERY,
        {"projectId": arguments["project_id"], "name": name},
    )
    if "error" in response:
        return response
    return name_availability_from_graphql(response["checkNameAvailability"])


async def _check_name_across_all_projects(name: str) -> dict[str, Any]:
    """Check a name against every project's registry, one call per project."""
    projects_response = await graphql_call(_LIST_PROJECTS_QUERY)
    if "error" in projects_response:
        return {"error": "Could not list projects", "detail": projects_response}
    projects = projects_response["projects"]

    results: list[dict[str, Any]] = []
    for project in projects:
        project_id = int(project["id"])
        check = await graphql_call(
            _CHECK_NAME_AVAILABILITY_QUERY, {"projectId": project_id, "name": name}
        )
        entry: dict[str, Any] = {"project_id": project_id, "project_title": project.get("title")}
        if "error" in check:
            entry["error"] = check["error"]
        else:
            entry.update(name_availability_from_graphql(check["checkNameAvailability"]))
        results.append(entry)

    collisions = [r for r in results if r.get("status") in ("known", "same-forename")]
    return {
        "name": name,
        "checked_projects": len(results),
        "collisions": collisions,
        "results": results,
    }


async def handle_search_name_registry(arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
    """Handle search_name_registry tool call."""
    variables: dict[str, Any] = {"projectId": arguments["project_id"]}
    if "include_ignored" in arguments:
        variables["includeIgnored"] = arguments["include_ignored"]
    if "limit" in arguments:
        variables["limit"] = arguments["limit"]
    response = await graphql_call(_NAME_REGISTRY_QUERY, variables)
    if "error" in response:
        return response
    result = [name_registry_entry_from_graphql(e) for e in response["nameRegistry"]]

    query = arguments.get("query")
    if query:
        needle = str(query).strip().lower()
        result = [r for r in result if needle in str(r.get("name", "")).lower()]
    return result
