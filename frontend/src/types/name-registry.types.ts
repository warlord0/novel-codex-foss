// Character name registry types — see api/services/name_registry.py
//
// Only id/name/occurrences/status/matched_character_name/first_seen/
// ignored -- project_id/matched_character_id/created_at/updated_at are
// fetched-but-unused by NameRegistryPage.svelte, the only consumer
// (grep-verified), so they're not part of this type or the GraphQL
// selection that populates it (see name-registry.ts). Note this is
// narrower than the backend's NameRegistryEntry GraphQL type, which
// keeps every field for MCP's pass-through tool contract.

export interface NameRegistryEntry {
  id: number;
  name: string;
  occurrences: number;
  status: "known" | "same-forename" | "new";
  matched_character_name: string | null;
  first_seen: string | null;
  ignored: boolean;
}
