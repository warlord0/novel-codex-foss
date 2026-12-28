// src/js/api/chapter-characters.ts - Chapter-Character relationship API
// (GraphQL-backed -- see archive/graphql-poc-proposal.md
// "Phase 10: Book/Chapter Character relationships").
//
// Field selection matches exactly what's consumed: getBatch's callers
// only ever read chapter_id/character_id (grep-verified against every
// consumer in PlannerPage.svelte), so id/notes/createdAt aren't fetched
// even though the backend has them. create()'s return value is
// discarded by its only caller (CharacterFinderModal.svelte awaits it
// via Promise.all without reading the result), so it returns void and
// selects just `id` -- the minimum GraphQL requires on a non-scalar
// mutation return -- without mapping or exposing it.

import { graphqlRequest } from "./graphql-client.ts";
import type { ChapterCharacter, BatchChapterCharactersResponse } from "../../types";

interface GraphQLChapterCharacter {
  chapterId: string;
  characterId: string;
}

function mapChapterCharacter(link: GraphQLChapterCharacter): ChapterCharacter {
  return {
    chapter_id: Number(link.chapterId),
    character_id: Number(link.characterId),
  };
}

const CHAPTER_CHARACTER_FIELDS = "chapterId characterId";

export const chapterCharactersAPI = {
  /**
   * Create a chapter-character relationship
   */
  async create(chapterId: number, characterId: number, notes: string | null = null): Promise<void> {
    await graphqlRequest<{ addCharacterToChapter: { id: string } }>(
      `mutation AddCharacterToChapter($input: AddCharacterToChapterInput!) {
        addCharacterToChapter(input: $input) { id }
      }`,
      { input: { chapterId, characterId, notes } }
    );
  },

  /**
   * Get chapter-character relationships for multiple chapters at once (batch operation)
   */
  async getBatch(chapterIds: number[]): Promise<BatchChapterCharactersResponse> {
    const data = await graphqlRequest<{ chapterCharactersBatch: GraphQLChapterCharacter[] }>(
      `query ChapterCharactersBatch($ids: [ID!]!) {
        chapterCharactersBatch(chapterIds: $ids) { ${CHAPTER_CHARACTER_FIELDS} }
      }`,
      { ids: chapterIds }
    );
    const result: BatchChapterCharactersResponse = {};
    for (const id of chapterIds) {
      result[id] = [];
    }
    for (const link of data.chapterCharactersBatch) {
      const mapped = mapChapterCharacter(link);
      result[mapped.chapter_id] ??= [];
      result[mapped.chapter_id]!.push(mapped);
    }
    return result;
  },

  /**
   * Delete a chapter-character relationship
   */
  async delete(chapterId: number, characterId: number): Promise<void> {
    await graphqlRequest<{ removeCharacterFromChapter: boolean }>(
      `mutation RemoveCharacterFromChapter($chapterId: ID!, $characterId: ID!) {
        removeCharacterFromChapter(chapterId: $chapterId, characterId: $characterId)
      }`,
      { chapterId, characterId }
    );
  },
};
