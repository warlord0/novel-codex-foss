// src/js/api/characters.ts - Characters API (GraphQL-backed for core CRUD;
// see archive/graphql-poc-proposal.md "Phase 7: Character").
// Exported function names, signatures, and the snake_case Character shape
// are unchanged from the REST implementation this replaces -- callers
// don't need to change at all, only what happens behind these functions.

import { graphqlRequest } from "./graphql-client.ts";
import type {
  Character,
  CharacterBookAppearance,
  CharacterFirstAppearance,
  ProjectQueryParams,
} from "../../types";

interface GraphQLCharacter {
  id: string;
  projectId: string;
  name: string;
  aliases: string | null;
  description: string | null;
  skipInCharacterFinder: boolean;
  isFavourite: boolean;
  bookAppearances?: { bookId: string; bookTitle: string }[];
  firstAppearance?: {
    bookId: string;
    bookTitle: string;
    chapterId: string;
    chapterTitle: string;
    chapterSequence: number;
  } | null;
}

function mapCharacter(character: GraphQLCharacter): Character {
  const bookAppearances: CharacterBookAppearance[] | undefined = character.bookAppearances?.map(
    (appearance) => ({
      book_id: Number(appearance.bookId),
      book_title: appearance.bookTitle,
    })
  );
  const firstAppearance: CharacterFirstAppearance | null | undefined = character.firstAppearance
    ? {
        book_id: Number(character.firstAppearance.bookId),
        book_title: character.firstAppearance.bookTitle,
        chapter_id: Number(character.firstAppearance.chapterId),
        chapter_title: character.firstAppearance.chapterTitle,
        chapter_sequence: character.firstAppearance.chapterSequence,
      }
    : character.firstAppearance;
  return {
    id: Number(character.id),
    project_id: Number(character.projectId),
    name: character.name,
    aliases: character.aliases,
    description: character.description,
    skip_in_character_finder: character.skipInCharacterFinder,
    is_favourite: character.isFavourite,
    book_appearances: bookAppearances,
    first_appearance: firstAppearance,
  };
}

// createdAt/updatedAt dropped -- fetched-but-unused by every consumer,
// and already excluded from create/update input (grep-verified), see
// the Character type's own comment in api.types.ts.
const CHARACTER_FIELDS = `
  id projectId name aliases description skipInCharacterFinder isFavourite
`;

/**
 * Get all characters
 */
export async function getCharacters(params: ProjectQueryParams = {}): Promise<Character[]> {
  const data = await graphqlRequest<{ characters: GraphQLCharacter[] }>(
    `query Characters($projectId: ID, $skip: Int, $limit: Int) {
      characters(projectId: $projectId, skip: $skip, limit: $limit) { ${CHARACTER_FIELDS} }
    }`,
    { projectId: params.project_id, skip: params.skip, limit: params.limit }
  );
  return data.characters.map(mapCharacter);
}

/**
 * Get a single character by ID
 *
 * Selects bookAppearances/firstAppearance on top of CHARACTER_FIELDS --
 * only the detail view needs them, so they stay off the shared fields
 * used by list/create/update (same N+1-avoidance precedent as the
 * GraphQL fields' own doc comments).
 */
export async function getCharacter(characterId: number): Promise<Character> {
  const data = await graphqlRequest<{ character: GraphQLCharacter | null }>(
    `query Character($id: ID!) {
      character(id: $id) {
        ${CHARACTER_FIELDS}
        bookAppearances { bookId bookTitle }
        firstAppearance { bookId bookTitle chapterId chapterTitle chapterSequence }
      }
    }`,
    { id: characterId }
  );
  if (!data.character) {
    throw new Error(`Character ${characterId} not found`);
  }
  return mapCharacter(data.character);
}

/**
 * Create a new character
 *
 * isFavourite isn't sent even if present on `data` -- CharacterCreateInput
 * doesn't expose it.
 */
export async function createCharacter(data: Partial<Omit<Character, "id">>): Promise<Character> {
  const input = {
    projectId: data.project_id,
    name: data.name,
    aliases: data.aliases,
    description: data.description,
    skipInCharacterFinder: data.skip_in_character_finder,
  };
  const result = await graphqlRequest<{ createCharacter: GraphQLCharacter }>(
    `mutation CreateCharacter($input: CharacterCreateInput!) {
      createCharacter(input: $input) { ${CHARACTER_FIELDS} }
    }`,
    { input }
  );
  return mapCharacter(result.createCharacter);
}

/**
 * Update a character
 *
 * name/aliases/description/skipInCharacterFinder/isFavourite are always
 * overwritten (even to null/false).
 */
export async function updateCharacter(
  characterId: number,
  data: Partial<Omit<Character, "id">>
): Promise<Character> {
  const input = {
    name: data.name,
    aliases: data.aliases,
    description: data.description,
    skipInCharacterFinder: data.skip_in_character_finder,
    isFavourite: data.is_favourite,
  };
  const result = await graphqlRequest<{ updateCharacter: GraphQLCharacter }>(
    `mutation UpdateCharacter($id: ID!, $input: CharacterUpdateInput!) {
      updateCharacter(id: $id, input: $input) { ${CHARACTER_FIELDS} }
    }`,
    { id: characterId, input }
  );
  return mapCharacter(result.updateCharacter);
}

/**
 * Delete a character
 */
export async function deleteCharacter(characterId: number): Promise<void> {
  await graphqlRequest<{ deleteCharacter: boolean }>(
    `mutation DeleteCharacter($id: ID!) { deleteCharacter(id: $id) }`,
    { id: characterId }
  );
}

/**
 * Get characters for a specific project
 */
export async function getCharactersByProject(projectId: number): Promise<Character[]> {
  return getCharacters({ project_id: projectId });
}
