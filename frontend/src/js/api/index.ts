// src/js/api/index.ts - Central API exports

import * as booksModule from "./books.ts";
import * as charactersModule from "./characters.ts";
import { graphqlRequest } from "./graphql-client.ts";
import type { BookCharacterRelationship } from "../../types";

// BookCharacter (Phase 10, see archive/graphql-poc-proposal.md
// "Phase 10: Book/Chapter Character relationships") -- GraphQL-backed.
// Field selection matches exactly what's consumed: PlannerPage.svelte
// only ever reads character_id/role from the query results (grep-
// verified); id/bookId/notes/createdAt are dropped. The two mutations'
// return values are discarded by every caller, so they select just
// `id` -- the minimum GraphQL requires -- without mapping it.
interface GraphQLBookCharacter {
  characterId: string;
  role: string | null;
}

function mapBookCharacter(link: GraphQLBookCharacter): BookCharacterRelationship {
  return {
    character_id: Number(link.characterId),
    role: link.role,
  };
}

const BOOK_CHARACTER_FIELDS = "characterId role";

// Export organized API namespaces
export const booksAPI = {
  getAll: booksModule.getBooks,
  getOne: booksModule.getBook,
  create: booksModule.createBook,
  update: booksModule.updateBook,
  delete: booksModule.deleteBook,
  uploadCover: booksModule.uploadCover,
  deleteCover: booksModule.deleteCover,
  getBySeries: booksModule.getBooksBySeries,

  getBookCharacters: async (bookId: number): Promise<BookCharacterRelationship[]> => {
    const data = await graphqlRequest<{ bookCharacters: GraphQLBookCharacter[] }>(
      `query BookCharacters($bookId: ID!) { bookCharacters(bookId: $bookId) { ${BOOK_CHARACTER_FIELDS} } }`,
      { bookId }
    );
    return data.bookCharacters.map(mapBookCharacter);
  },

  addCharacterToBook: async (
    bookId: number,
    characterData: Partial<BookCharacterRelationship>
  ): Promise<void> => {
    const input = { characterId: characterData.character_id, role: characterData.role };
    await graphqlRequest<{ addCharacterToBook: { id: string } }>(
      `mutation AddCharacterToBook($bookId: ID!, $input: AddCharacterToBookInput!) {
        addCharacterToBook(bookId: $bookId, input: $input) { id }
      }`,
      { bookId, input }
    );
  },

  removeCharacterFromBook: async (bookId: number, characterId: number): Promise<void> => {
    await graphqlRequest<{ removeCharacterFromBook: boolean }>(
      `mutation RemoveCharacterFromBook($bookId: ID!, $characterId: ID!) {
        removeCharacterFromBook(bookId: $bookId, characterId: $characterId)
      }`,
      { bookId, characterId }
    );
  },

  updateCharacterRole: async (bookId: number, characterId: number, role: string): Promise<void> => {
    await graphqlRequest<{ updateBookCharacterRole: { id: string } }>(
      `mutation UpdateBookCharacterRole($bookId: ID!, $characterId: ID!, $input: UpdateBookCharacterRoleInput!) {
        updateBookCharacterRole(bookId: $bookId, characterId: $characterId, input: $input) { id }
      }`,
      { bookId, characterId, input: { role } }
    );
  },
};

export const charactersAPI = {
  getAll: charactersModule.getCharacters,
  getOne: charactersModule.getCharacter,
  create: charactersModule.createCharacter,
  update: charactersModule.updateCharacter,
  delete: charactersModule.deleteCharacter,
  getByProject: charactersModule.getCharactersByProject,
};

export { chapterHistoryAPI } from "./chapter-history.ts";

// Export the client for direct access if needed
export { apiClient, APIError } from "./client.ts";
