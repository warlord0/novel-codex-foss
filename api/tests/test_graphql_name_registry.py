"""Tests for the Name Registry GraphQL queries and mutation (Phase 12 --
see archive/graphql-poc-proposal.md "Phase 12"). Ports
test_name_registry.py's REST coverage 1:1 -- same scenarios, GraphQL
transport. Reuses the same local `_graphql` helper pattern as the other
test_graphql_*.py files.
"""

from models import CharacterNameCandidate


def _graphql(client, query: str, variables: dict[str, object] | None = None):
    response = client.post("/graphql/", json={"query": query, "variables": variables or {}})
    assert response.status_code in (200, 400)
    return response.json()


def test_check_name_availability_new(client, sample_project, sample_character):
    """An unrelated name has no collision."""
    result = _graphql(
        client,
        """
        query($projectId: ID!, $name: String!) {
          checkNameAvailability(projectId: $projectId, name: $name) {
            name status matchedTo matchedCharacterId
          }
        }
        """,
        {"projectId": sample_project.id, "name": "Marcus Steele"},
    )
    assert "errors" not in result
    data = result["data"]["checkNameAvailability"]
    assert data["status"] == "new"
    assert data["matchedTo"] is None
    assert data["matchedCharacterId"] is None


def test_check_name_availability_same_forename(client, sample_project, sample_character):
    """sample_character is 'John Smith'; a different surname sharing the
    forename token is a same-forename collision, not a known reuse."""
    result = _graphql(
        client,
        """
        query($projectId: ID!, $name: String!) {
          checkNameAvailability(projectId: $projectId, name: $name) { status matchedTo }
        }
        """,
        {"projectId": sample_project.id, "name": "John Doe"},
    )
    assert "errors" not in result
    data = result["data"]["checkNameAvailability"]
    assert data["status"] == "same-forename"
    assert data["matchedTo"] == "John Smith"


def test_check_name_availability_known_surname_match(client, sample_project, sample_character):
    """A name whose last token matches the registered character's first
    token (the surname slot for a no-comma name) is a probable reuse."""
    result = _graphql(
        client,
        """
        query($projectId: ID!, $name: String!) {
          checkNameAvailability(projectId: $projectId, name: $name) {
            status matchedTo matchedCharacterId
          }
        }
        """,
        {"projectId": sample_project.id, "name": "Someone John"},
    )
    assert "errors" not in result
    data = result["data"]["checkNameAvailability"]
    assert data["status"] == "known"
    assert data["matchedTo"] == "John Smith"
    assert data["matchedCharacterId"] == str(sample_character.id)


def test_check_name_availability_finds_previously_seen_candidate(
    client, sample_project, db_session
):
    """A name with no Character collision but already scanned (non-ignored)
    counts as taken, via an exact match -- not fuzzy token overlap."""
    db_session.add(
        CharacterNameCandidate(
            project_id=sample_project.id,
            name="Marcus Steele",
            occurrences=3,
            status="new",
            first_seen="Some Book / Ch1",
            ignored=False,
        )
    )
    db_session.commit()

    result = _graphql(
        client,
        """
        query($projectId: ID!, $name: String!) {
          checkNameAvailability(projectId: $projectId, name: $name) { status matchedTo }
        }
        """,
        {"projectId": sample_project.id, "name": "Marcus Steele"},
    )
    assert "errors" not in result
    data = result["data"]["checkNameAvailability"]
    assert data["status"] == "known"
    assert data["matchedTo"] == "Marcus Steele"


def test_name_registry_includes_matched_character_name(
    client, sample_project, sample_character, db_session
):
    db_session.add(
        CharacterNameCandidate(
            project_id=sample_project.id,
            name="Someone John",
            occurrences=1,
            status="known",
            matched_character_id=sample_character.id,
            ignored=False,
        )
    )
    db_session.commit()

    result = _graphql(
        client,
        """
        query($projectId: ID!) {
          nameRegistry(projectId: $projectId) { name matchedCharacterName }
        }
        """,
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    entry = next(row for row in result["data"]["nameRegistry"] if row["name"] == "Someone John")
    assert entry["matchedCharacterName"] == "John Smith"


def test_name_registry_excludes_ignored_by_default(client, sample_project, db_session):
    db_session.add_all(
        [
            CharacterNameCandidate(
                project_id=sample_project.id,
                name="Real Character",
                occurrences=5,
                status="new",
                ignored=False,
            ),
            CharacterNameCandidate(
                project_id=sample_project.id,
                name="The Cabal",
                occurrences=2,
                status="new",
                ignored=True,
            ),
        ]
    )
    db_session.commit()

    result = _graphql(
        client,
        "query($projectId: ID!) { nameRegistry(projectId: $projectId) { name } }",
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    names = [row["name"] for row in result["data"]["nameRegistry"]]
    assert "Real Character" in names
    assert "The Cabal" not in names

    result = _graphql(
        client,
        """
        query($projectId: ID!) {
          nameRegistry(projectId: $projectId, includeIgnored: true) { name }
        }
        """,
        {"projectId": sample_project.id},
    )
    assert "errors" not in result
    names = [row["name"] for row in result["data"]["nameRegistry"]]
    assert "The Cabal" in names


def test_update_name_registry_entry_toggles_ignored(client, sample_project, db_session):
    candidate = CharacterNameCandidate(
        project_id=sample_project.id,
        name="Noise Word",
        occurrences=1,
        status="new",
        ignored=False,
    )
    db_session.add(candidate)
    db_session.commit()
    db_session.refresh(candidate)

    result = _graphql(
        client,
        """
        mutation($id: ID!, $ignored: Boolean!) {
          updateNameRegistryEntry(id: $id, ignored: $ignored) { ignored }
        }
        """,
        {"id": candidate.id, "ignored": True},
    )
    assert "errors" not in result
    assert result["data"]["updateNameRegistryEntry"]["ignored"] is True


def test_update_name_registry_entry_not_found(client):
    result = _graphql(
        client,
        """
        mutation($id: ID!, $ignored: Boolean!) {
          updateNameRegistryEntry(id: $id, ignored: $ignored) { ignored }
        }
        """,
        {"id": 999999, "ignored": True},
    )
    assert "errors" in result
