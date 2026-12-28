---
title: "Proposal: Native OpenAPI and GraphQL reference pages in the docs site"
---

**Status:** Proposal — not implemented. Written up for future reference, not queued as active work.

## Why

The docs site (`docs/`, built with [Blume](https://useblume.dev)) currently documents the API two ways, and both undersell it:

- **REST** — `docs/architecture/api.mdx` is a hand-written page whose "Endpoint Categories" section manually lists every route, method, and description across 12 REST routers (projects, series, books, acts, chapters, characters, character-finder, book-characters, chapter-characters, tags, lore-folders, lore-documents, chapter-history, character-history). It's already drifted: `api/openapi.json` (the generated spec these tables were presumably written from) was last regenerated 2026-03-28, while `api/routes/` has been touched as recently as today. Nothing catches that drift — the hand-written tables just quietly go stale.
- **GraphQL** — has no reference page at all. `/graphql` is the frontend's entire data layer (0 REST callers left in `frontend/src/js/api/*.ts`, 18 GraphQL callers) and the schema (`api/graphql_app/schema.graphql`, 1040 lines of hand-authored SDL — the actual schema-first source of truth Ariadne builds from, not a generated artifact) has zero documentation of its own beyond the migration's proposal doc.

Blume ships native support for both: point it at an OpenAPI spec or a GraphQL schema and it generates one real page per operation/type — in the sidebar, in site search, in `llms.txt`, with an interactive Try It panel — instead of a hand-maintained table that can silently drift from what the code actually does.

## Current state worth knowing before scoping this

- **REST is not legacy.** The GraphQL migration (`archive/graphql-poc-proposal.md`) is real but partial: Lore is fully migrated and its dead REST endpoints removed, Project + Book is "in progress," and everything else (chapters, characters, tags, character-finder, exports, backups) is still REST-only. The MCP server (`mcp-server/novel_codex_mcp/`) also calls REST directly, not GraphQL, for at least some tools. So this isn't "REST vs. GraphQL, pick one" — both are live, serving different consumers, and will stay that way for a while.
- **The OpenAPI spec is committed but stale.** `api/openapi.json` is tracked in git and regenerated via `npm run docs:export` (`docker compose exec api ./export_openapi.py`), but nothing runs that automatically — it's ~5 months behind `api/routes/` right now. Wiring Blume to it doesn't fix that by itself; the refresh step needs to either run before `site:build` or get caught some other way (see Open questions).
- **The GraphQL schema is not stale by construction.** `schema.graphql` is the literal file Ariadne loads to build the executable schema (`api/main.py`, `load_schema_from_path`) — there's no separate "real" schema it could drift from. Pointing Blume at it is closer to zero-maintenance than the OpenAPI side.
- **No auth to configure.** `docs/architecture/api.mdx` already documents that there's no authentication system. Blume's Authorization section (rendered from a spec's `security`/GraphQL's own auth story) has nothing to render either way — one less thing to get wrong here.

## Proposed scope

### OpenAPI

```ts blume.config.ts
openapi: {
  enabled: true,
  route: "/api-reference",
  spec: "./api/openapi.json",
  playground: { proxy: true },
},
navigation: {
  tabs: [
    { label: "GraphQL", path: "/graphql-reference" },
    { label: "REST API", path: "/api-reference" },
  ],
},
```

- `route: "/api-reference"` reuses the existing path segment (currently the Redocly-generated `docs/api-reference/index.html`) rather than Blume's `/reference` default, so old links/bookmarks to `/api-reference` keep landing somewhere relevant.
- `playground: { proxy: true }` routes Try It requests through Blume's own `/_api-proxy` instead of straight from the browser to `localhost:8000` — the API's `ALLOWED_ORIGINS` CORS allowlist (env-driven, defaults to the frontend's dev ports) doesn't include the docs dev server's port, and the proxy sidesteps needing to add a docs-only origin to production CORS config. The proxy only forwards to origins the spec's own `servers` block declares (`localhost:8000` and `localhost:8000/api/v1`, both already set in `export_openapi.py`), and it requires `deployment.output: "server"` — already set, for the `/mcp` endpoint.

### GraphQL

```ts blume.config.ts
graphql: {
  enabled: true,
  route: "/graphql-reference",
  spec: "./api/graphql_app/schema.graphql",
  endpoint: "http://localhost:8000/graphql",
  playground: { proxy: true },
},
```

- `endpoint` is required for both the Try It panel and the proxy allowlist — a schema names no server, unlike an OpenAPI doc.
- Route deliberately isn't `/graphql`, to avoid any reader confusion between "the docs page about the API" and "the API endpoint itself."

## What changes in existing docs

`docs/architecture/api.mdx`'s "Endpoint Categories" section (every REST route table, ~230 lines) becomes exactly the kind of hand-migrated per-endpoint stub Blume's own migration guidance says to delete once a real generated reference exists — it'd not only be redundant with the new `/api-reference` pages, it'd be the _less accurate_ copy going forward. Proposed: delete that section, keep everything conceptual (Authentication, Base URL, Common Patterns, Response Format, Error Codes, Validation, CORS, Rate Limiting), and point "Documentation Options" at the new `/api-reference` tab instead of Swagger UI / Redocly as the primary reference (Swagger UI can stay mentioned as the live "try it against my running instance" option alongside Blume's own Try It panel).

No existing GraphQL doc page to reconcile — this is new coverage, not a replacement.

## Open questions — resolved

1. **Keeping the OpenAPI spec fresh.** Investigated rather than assumed: `npm run docs:export`'s `docker compose exec api` isn't an arbitrary convention — the API's Python deps (`ariadne`, `fastapi`, …) genuinely aren't installed anywhere on the host (confirmed empirically: neither `api/.venv` — its `python3.13` symlink target no longer exists on this machine — nor the root `.venv`, nor `uv run` against the root `pyproject.toml` has them; root `pyproject.toml` doesn't even list `ariadne`, only `api/requirements.txt` does). So a host-only regeneration step genuinely can't run `export_openapi.py` — it needs the container up, ruling out a plain pre-commit hook that regenerates the file. A CI check was the other option raised, but there's no CI in this repo at all (`.github/workflows/` doesn't exist) — standing one up just for this one check is disproportionate (see the project's own "we're not building Netflix" stance on premature infrastructure). The better fit, matching what's already here: `.githooks/pre-commit` already exists and is wired up (`git config core.hooksPath .githooks`, blocks direct commits to `main`) — add a **non-blocking warning** to it that compares `git log -1 --format=%ai -- api/openapi.json` against `git log -1 --format=%ai -- api/routes/` and prints a reminder to run `npm run docs:export` when the spec is older. Cheap, needs no container, matches the existing hook's style exactly.
2. **Does Redocly still earn its keep?** `docs:validate` (spec linting) stays useful regardless — independent of any HTML output. `docs:bundle` is a separate, smaller finding: its output (`api/openapi-bundled.json`) has **zero consumers anywhere in the repo** — not referenced in any doc, not committed, not read by any script but the one that writes it. Worth a look independent of this proposal. `docs:build`/`docs:preview` (the static Redoc HTML bundle) do become redundant with native pages — deprecate those two scripts and `docs/api-reference/README.md`'s instructions once this ships, rather than maintaining two competing "the" API reference.
3. **`renderer: "scalar"` vs. the native renderer.** Tested both directly against the real `api/openapi.json` (107 operations) rather than just reading about the difference: the **native renderer generated 107 real pages**, all 107 present in `blume-search.json`, each with a working Try It panel and a correct page title. The **Scalar renderer generated exactly 1 page** for the whole API, with **0 entries** in the search index. Since the entire premise of this proposal is AI/MCP discoverability (`search_docs`/`get_page` on the docs MCP server), Scalar is disqualified outright, not just a style tradeoff — go with the native renderer.

One more thing noticed in passing, not otherwise related: FastAPI's default `operationId` generation makes the native renderer's route slugs long and mechanical (e.g. `/api-reference/books/search-books-by-title-api-v1-books-search-get`). Cosmetic, not blocking — fixable later by setting explicit `operation_id`s on routes if it's ever worth the churn.

## Not in scope

- **AsyncAPI** — no event-driven/async API surface exists in this codebase.
- **Multiple sources/versioning** — one spec, one schema, no need for `sources` arrays or i18n-per-locale schema variants.
- **Auth playground config** — nothing to configure; see "No auth to configure" above.
