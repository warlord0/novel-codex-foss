---
title: "Proposal: GraphQL (Ariadne) proof of concept on the Lore domain"
---

> **Note (2026-12):** `api/scripts/graphql_benchmark.py`, the REST `GET /api/v1/lore-folders/` baseline and the dev-only `/ping` and `/debug/query-count` endpoints that this document refers to were removed once the migration was finished. The recorded results below are kept as history; recover the script from git if you need to rerun them.

**Status:** **Lore migration complete.** All five phases done for the Lore domain: read-only POC → mutations (Phase 2) → frontend (Phase 3, user-verified in-browser) → MCP (Phase 4, 11 of 12 tools migrated, flagship N+1 fix ~4x faster once measured properly) → REST retirement (Phase 5, 11 dead endpoints removed, 4 kept for real remaining consumers — MCP's REST-permanent tools and the benchmark script's comparison baseline). `/graphql` is always-on in dev and prod. The wider tool/query-surface audit this raised is done (see "Phase 13: Tool/query-surface audit"); `list_lore_folders`'s real-usage question (as opposed to its redundancy, now resolved as "not redundant") remains open below, tracked as exactly that — a follow-up, not a blocker.

**Next domain: Project + Book (in progress).** With Lore proven out, the decision was made to extend the pattern rather than stop at one domain — working top-down through the entity hierarchy (Project → Book → eventually Chapters/Characters/Timeline, each its own scoped decision when it comes up) rather than jumping straight to the biggest/most-coupled domains. See "Phase 6: Project + Book" below for scope and status. This supersedes the "chapters next" direction an earlier, never-started `poc/graphql-chapters` branch implied — that branch had zero commits and was deleted in favor of `poc/graphql-books`.

## Why

This is a pet project, not delivered to anyone outside — which makes it a safe place to pilot a pattern (Ariadne + Python + a relational domain) that's directly transferable to work. A prior attempt at GraphQL (React frontend, Ariadne backend) saw roughly a 10x slowdown against an equivalent REST endpoint hitting the same database query. That's not an inherent GraphQL tax — a well-built GraphQL layer should land within a small constant factor of REST once the DB is doing real work. A 10x gap points at the resolver layer doing something expensive: almost always N+1 queries on nested fields, or async resolvers wrapping blocking IO for no benefit. The goal here is to redo it correctly on a bounded, well-understood slice of this codebase, prove out the pattern, and document what actually costs what — rather than carry an unexamined "GraphQL is slow" belief into a future work decision.

## Proposed scope

**Pilot one bounded domain: Lore (folders + documents).** Chosen because it's already deeply understood from the recent pagination-truncation fix, has a real two-level relationship (`LoreFolder` ↔ `LoreDocument`, plus folder-to-subfolder nesting) that's exactly the shape that triggers N+1 if done naively, and is mid-sized rather than trivial (a flat single-table domain wouldn't exercise anything interesting) or sprawling (chapters/characters/timeline touch far more of the app).

Explicitly **not** in scope:

- Replacing REST anywhere. `/api/v1/lore-*` stays canonical; GraphQL is a second façade over the same SQLAlchemy models, mounted alongside it at `/graphql`.
- Migrating any other domain (chapters, characters, timeline) to GraphQL.
- A GraphQL client library (Apollo/urql) on the frontend.
- Wiring GraphQL into the real Svelte UI. This is a backend technical POC, exercised through Ariadne's built-in GraphiQL playground or `curl`/Postman — not swapped into `PlannerPage`.
- Mutations. Query-only POC — create/update/move for lore documents is a natural phase 2 if the read path proves out, but isn't needed to answer the performance question.

## Architecture decisions specific to this codebase

### Sync resolvers, not async

The likely cause of the prior 10x regression, per the two classic Ariadne pitfalls: N+1 queries, and `async def resolve_x` wrapping a blocking, synchronous DB call — which adds event-loop scheduling overhead for zero benefit and can make things _slower_ than a plain sync resolver. This codebase's DB layer is fully synchronous: `api/database.py` uses `create_engine`/`sessionmaker`, no `AsyncSession` anywhere, and the SQLite driver is sync. Ariadne supports plain sync resolvers natively.

**Decision:** every resolver in this POC is `def`, not `async def`. No reason to introduce async here — there's no async IO anywhere downstream of it.

### A thin service layer for this slice only, not app-wide

Existing REST routes (`api/routes/*.py`) query `db` directly with no service/repository abstraction — that's an established, if informal, convention across ~20 routers. Introducing a general service layer app-wide is a large, unrelated refactor and out of scope here. For the POC, add a narrow `api/graphql/lore_service.py` with plain functions the resolvers call. This keeps resolvers as thin typed projections over the data (matching the "GraphQL shouldn't be responsible for constructing SQL" principle) without pretending the rest of the codebase already has this layering — it's local to the POC, not a new house style.

### Batching: SQLAlchemy eager loading, not a ported DataLoader

Classic `DataLoader` batches N same-tick async lookups into one call, deduplicated per request — it exists because JS/async-Python execution interleaves many pending resolver calls before any of them resolve. This codebase has no such interleaving: sync resolvers, sync DB, one query executes fully before the next resolver runs. Porting the DataLoader pattern in verbatim wouldn't do anything useful here.

What actually solves N+1 in a sync stack is what `GET /lore-folders/` already does today (`api/routes/lore_folders.py:53-64`): SQLAlchemy `selectinload` at the top-level query, so nested relationships are already populated in memory before Ariadne walks the object graph. That eager load was flagged as "dead weight" for the REST endpoint (nothing in the frontend reads `folder.documents`) — but for GraphQL, where a query can legitimately ask for `folder { documents { title } }` in the same request, that's exactly the right tool.

**Decision:** start with plain per-field resolvers (`folder.documents` fires one query per folder if naively lazy-loaded) and _measure_ query count (see benchmarking below) before reaching for `selectinload`. Only add eager loading where the benchmark shows it's needed — same "measure before optimizing" discipline this whole exercise is trying to instill, rather than guessing.

### Schema-first (SDL), not code-first

Ariadne is schema-first by default (a `.graphql` SDL file, resolvers bound by field name at runtime) as opposed to code-first (decorator-driven, à la Strawberry). This fits the existing codebase's taste — Pydantic schemas and SQLAlchemy `Mapped[]` columns are already declarative-shape-first.

**Decision:** one `api/graphql/schema.graphql` SDL file; resolvers bound in `api/graphql/resolvers.py`.

## Proposed schema (pilot slice)

```graphql
type LoreFolder {
  id: ID!
  name: String!
  parentFolderId: ID
  position: Int
  subfolders: [LoreFolder!]!
  documents(includeArchived: Boolean = false): [LoreDocument!]!
  documentCount: Int!
}

type LoreDocument {
  id: ID!
  title: String!
  contentPreview: String
  position: Int
  isArchived: Boolean!
  folder: LoreFolder
  createdAt: String!
  updatedAt: String!
}

type Query {
  loreFolders(projectId: ID!): [LoreFolder!]!
  loreFolder(id: ID!): LoreFolder
  loreDocument(id: ID!): LoreDocument
  searchLore(projectId: ID!, query: String!, limit: Int = 20): [LoreDocument!]!
}
```

Deliberately includes both directions of the folder↔document relationship (`LoreFolder.documents` and `LoreDocument.folder`) — that's the shape that triggers N+1 if handled naively, and the shape a real nested dashboard-style query actually needs. It's the right shape to learn the pattern on.

## Mounting

`api/main.py` registers routers as a flat sequence on `api_v1_router` (`api_v1_router.include_router(...)`, ~20 routers). GraphQL isn't a REST-versioned resource, so mount Ariadne's ASGI app directly on the FastAPI `app` instance instead:

```python
from ariadne import make_executable_schema, load_schema_from_path
from ariadne.asgi import GraphQL

from graphql.resolvers import query, lore_folder, lore_document  # api/graphql/resolvers.py

type_defs = load_schema_from_path("api/graphql/schema.graphql")
schema = make_executable_schema(type_defs, query, lore_folder, lore_document)
app.mount("/graphql", GraphQL(schema, debug=True))
```

`main.py` doesn't currently have an environment/DEBUG gate pattern to reuse (checked — no `DEBUG`/`ENVIRONMENT` flag exists today), so whether the GraphiQL playground stays enabled unconditionally or gets gated is an open decision, not something with existing precedent to follow — see below.

## Benchmarking plan (the part that actually validates this)

This is the actual point of the POC — without it, "GraphQL vs REST" stays a vibe, not a finding.

1. **Scalar baseline** — `query { ping }` vs a trivial REST equivalent. Zero DB involved; isolates pure framework overhead (GraphQL parse/validate/execute vs FastAPI routing/Pydantic validation).
2. **Flat list, no nesting** — `query { loreFolders(projectId: 1) { id name } }` vs `GET /lore-folders/`, same underlying query. Should land within a small constant factor of REST.
3. **Nested relation** — same query with `documents { id title }` added. This is where N+1 either shows up or doesn't. Log SQL statement count per request using `event.listens_for(engine, "before_cursor_execute")` — `api/database.py:36` already uses `event.listens_for` for the sqlite-vec extension, so this is an established pattern in this codebase, not a new technique. Compare query count and total time against the REST `selectinload` path.

Record duration, SQL query count, and SQL time vs GraphQL execution time per case. Results go into this doc (or a dated follow-up) once the POC actually runs — not estimated in advance.

### Results

Ran via `api/scripts/graphql_benchmark.py` (30 runs/case) against the dev container's real data for project 1 (2 root folders — `/` and `Chapter Guides` — 7 subfolders total across two levels, 148 lore documents). Query counting: a dev-only global counter on `event.listens_for(engine, "before_cursor_execute")` (`api/graphql_app/query_counter.py`), reset via `/debug/query-count/reset` before each batch of runs, matching the exact pattern already used for the sqlite-vec extension in `api/database.py`. A `DBSessionExtension` (`Extension.request_started`/`request_finished`) gives GraphQL one session per request, same lifecycle REST gets from `get_db`, so neither side pays session-open overhead the other doesn't.

| Case                                                    | REST median | REST queries/req | GraphQL median | GraphQL queries/req | GraphQL/REST |
| ------------------------------------------------------- | ----------- | ---------------- | -------------- | ------------------- | ------------ |
| 1. Scalar (`ping`)                                      | 42.0ms      | 0                | 44.0ms         | 0                   | 1.02–1.05x   |
| 2. Flat list (`id`, `name` only)                        | 51.0ms      | 7                | 44.0ms         | 1                   | 0.86x        |
| 3. One level nested (`+ documents`)                     | 51.0ms      | 7                | 45.0ms         | 3                   | 0.88x        |
| 4. Two levels nested (`+ subfolders + their documents`) | 50.5ms      | 7                | 51.9ms         | 12                  | 1.03x        |

**Read honestly, not as a morality tale either direction:**

- **Case 1 confirms the baseline is sound**: near-identical latency with zero DB involvement on both sides, so whatever shows up in cases 2–4 is coming from data-fetching behavior, not GraphQL's parse/validate/execute overhead. (The ~42ms absolute floor for a static string response is itself surprising — almost certainly `docker exec` + container-network overhead, not app logic — but it's identical for both paths, so it cancels out of the comparison.)
- **REST's query count is flat at 7 across cases 2–4, regardless of what was actually asked for.** That's `api/routes/lore_folders.py`'s eager `selectinload` (3 levels of subfolders + documents at each level) firing unconditionally — REST has no way to ask for less. This is exactly the "dead weight" flagged when this whole exploration started (nothing in the frontend even reads those nested fields) — except here, for a client that _does_ want nested data, that fixed cost becomes a genuine advantage: cases 2 and 3 show GraphQL winning on both query count _and_ latency, because its naive per-field resolvers only run the queries the requested fields actually need.
- **Case 4 is the crossover, and it's the one that matters**: once the query walks two levels of nesting (7 subfolders in this project), GraphQL's naive resolvers hit 12 queries — 1 root + 2 (root-level documents) + 2 (root-level subfolders) + 7 (each subfolder's own documents) — versus REST's unchanged 7. This is the N+1 pattern the whole POC exists to study, now actually demonstrated: GraphQL's query count grows with tree size (1 → 3 → 12 across cases 2–4) while REST's doesn't, confirming the doc's exit criterion ("no linear-in-N query growth") currently **fails** for deep queries without `selectinload`.
- **But wall-clock time barely moved (50.5ms → 51.9ms, 1.03x) despite 71% more queries.** At this project's actual data size, SQLite is fast enough and REST's few `selectinload` batch queries are individually heavier than GraphQL's many small per-folder queries, so the query-count divergence hasn't yet become a latency problem. That's a real, specific finding, not a hedge: **the failure mode exists and is measurable (query count), but hasn't reached the 10x-latency territory the original write-up described — at this scale.** Whether it would at 10x the folder count is untested; the honest answer is "unknown, and query count already tells you which direction it moves."

**Conclusion for the naive pass**: the "2–3x REST, flat query count" bar is not met for the naive deep-nesting case — query count is not flat, it grows linearly with tree depth exactly as predicted. The schema-first + thin-resolver pattern works cleanly (verified in the previous section); the natural next experiment is whether `selectinload` closes that gap.

### The selectinload experiment

Implemented in `api/graphql_app/resolvers.py`: `resolve_lore_folders` now inspects the incoming query's own GraphQL selection set (`info.field_nodes[0].selection_set`, walked recursively by `_lore_folder_eager_load_options`) and applies `selectinload(LoreFolder.documents)`/`selectinload(LoreFolder.subfolders)` — but **only for whatever the query actually selected**, recursing into `subfolders`' own selection to match however deep the query goes. A query that doesn't select `documents`/`subfolders` is completely unaffected (still 1 query, case 2 below). `resolve_folder_documents` changed from an explicit per-folder query to plain `folder.documents` attribute access with archived-filtering and sorting moved into Python — SQLAlchemy relationships resolve transparently either way (pre-loaded data if `selectinload` ran, a lazy per-access query if not, e.g. via `Query.loreFolder(id)` which doesn't go through this path), so the same field resolver code stays correct regardless of which path produced the folder.

This is deliberately _not_ a general DataLoader-style library or a fully dynamic eager-loading framework — it's ~20 lines matching this schema's one actual shape (`LoreFolder` self-nesting + `LoreDocument`). Ruled out building more than that: nothing else in this POC's scope needs it yet, and a general solution for a one-domain pilot would be exactly the kind of building-for-a-future-that-may-not-arrive this project has explicitly decided against (see `[[feedback_no_premature_scale_engineering]]`).

Re-ran the same benchmark, same data, same REST endpoint (unchanged):

| Case                                                    | REST median | REST q/req | GraphQL median | GraphQL q/req (before → after) | GraphQL/REST |
| ------------------------------------------------------- | ----------- | ---------- | -------------- | ------------------------------ | ------------ |
| 2. Flat list (`id`, `name` only)                        | ~52ms       | 7          | ~45ms          | 1 → 1 (unchanged)              | 0.87x        |
| 3. One level nested (`+ documents`)                     | ~52ms       | 7          | ~46ms          | 3 → **2**                      | 0.87x        |
| 4. Two levels nested (`+ subfolders + their documents`) | ~52ms       | 7          | ~51ms          | 12 → **4**                     | 0.98x        |

Case 4's query count: **1 root + 1 batched documents query + 1 batched subfolders query + 1 batched documents-for-subfolders query = 4**, regardless of how many folders or subfolders actually exist at each level (7 subfolders here) — the query count now scales with **how deep the query asks to go**, not with how much data exists at that depth. That's the actual exit criterion, correctly met this time: not "flat no matter what," but "bounded by query shape, not data size," which is the honest, precise version of what "no linear-in-N growth" was trying to say.

**Conclusion for the exit criteria, revised**: met, once eager loading is applied — and applied _conditionally_, matching what was actually requested, not unconditionally like REST's fixed 3-level selectinload. GraphQL now beats REST on query count in every case (1 vs 7, 2 vs 7, 4 vs 7) while landing within a few percent of REST on latency even in the worst case (0.98x) and ahead in the simpler ones. The naive-resolver failure mode from the first pass was real and correctly predicted by the doc's architecture decisions — and fixing it took a small, targeted, schema-shaped amount of code, not a new dependency or a general-purpose batching framework.

### Server-Timing (live, in-browser version of the same measurement)

`api/graphql_app/timing.py` adds a `Server-Timing` response header (the actual [W3C API](https://www.w3.org/TR/server-timing/) — surfaces automatically in Chrome/Firefox DevTools' Network tab, no extension needed) to every request, REST and GraphQL alike, dev-only. Same underlying technique as the benchmark script (`event.listens_for(engine, "before_cursor_execute"/"after_cursor_execute")`), but scoped per-request via a `ContextVar` rather than `query_counter.py`'s cross-request global — the two modules solve genuinely different problems (live single-request breakdown vs. accumulate-across-N-sequential-calls for the script) and aren't interchangeable, so both exist side by side.

Wired as `@app.middleware("http")`, gated by `IS_DEV`, with `Access-Control-Expose-Headers: Server-Timing` added to the existing CORS config so it's also readable via JS (`response.headers`, the Resource Timing API's `serverTiming`) across the frontend's different origin, not just visible in DevTools.

First verification pass showed something eye-catching — REST's `app` time at ~194ms against ~1ms `db` time on the nested case — and the first draft of this doc guessed Pydantic serialization as the cause. **That guess was wrong, and the number didn't hold up.** Repeating the same curl five times gave `app;dur=` of 8.77, 9.28, 9.87, 10.06, 12.24ms — the 194ms reading was a one-off outlier (almost certainly a cold-start/first-request artifact), not a real steady-state cost. Worth stating plainly: the whole point of this POC has been "measure, don't guess" discipline, and a single unrepeated sample plus an unverified hypothesis is exactly the failure mode that discipline is supposed to catch. Caught it before it became a wrong permanent conclusion in this doc, but only barely.

**What the real profiling shows** (`cProfile` around `TestClient`, 20 in-process requests, `tottime`-sorted — see the sequence of commands in this section's git history if reproducing): total REST time for this endpoint is ~10–20ms/request, and the actual hot spots are not serialization:

- `sqlalchemy.sql.cache_key._gen_cache_key` — 8,240 calls across 20 requests (412/request). SQLAlchemy's statement-cache-key computation, one of its normal costs for any query, amplified here by the eager load's structure: 4 separate `selectinload` paths (documents, subfolders+documents, subfolders×2+documents, subfolders×3+documents) each need their own cache key.
- ORM row hydration (`orm/loading.py:_instance`, `_populate_full`, `instrumentation.py:new_instance`) — 3,300 calls / 20 requests = **165 objects hydrated per request**. Project 1 has exactly 17 lore folders + 148 lore documents = 165 — meaning `GET /lore-folders/?project_id=1` hydrates _every folder and every document in the entire project_ on every call, to return a response containing only the 2 root-level folders' immediate data. This is the same "dead weight" flagged when this exploration started (nothing in the frontend reads `folder.documents`/`folder.subfolders`), now with a number attached: not catastrophic at this project's size (~10ms), but a real, quantified, unconditional cost that scales with total project content, not with what's actually returned.
- `pydantic_core.SchemaValidator.validate_python` — 0.325ms/request. The original hypothesis, and it's actually one of the _smaller_ line items, not the bottleneck.

**Also corrected**: comparing repeated Server-Timing samples (REST ~10–13ms, GraphQL's equivalent nested query consistently ~4ms) shows a more pronounced GraphQL-faster gap than the original 30-run benchmark script reported (0.86–0.88x). That's because the benchmark script's `docker exec`/curl-per-call overhead (~40ms fixed cost, confirmed via the `ping` case) is _additive_ on both sides, which compresses the visible ratio toward 1.0 — `(40+4)/(40+10) ≈ 0.86x` roughly matches what was measured, while the true server-side-only ratio is closer to 0.3–0.4x. The benchmark script's absolute numbers were never wrong, but its _ratios_ understate the real gap; Server-Timing's server-side-only numbers are the more trustworthy ones for relative comparisons going forward.

## Impact on the MCP server

**None required for this POC.** `mcp-server/novel_codex_mcp/utils.py:16-28` shows the MCP server is a fully separate process — it talks to the backend purely over HTTP (`httpx.AsyncClient` against `http://{API_HOST}:{API_PORT}/api/v1/*`), with no shared Python code with `api/routes/*`. It's a REST client, structurally identical to the Svelte frontend in that respect. Since this POC leaves `/api/v1/*` untouched and mounts GraphQL at a new `/graphql` path, MCP tools (`get_lore_tree` → `GET /lore/tree`, `browse_lore_folder` → `GET /lore/browse/{folder_id}`, etc. — see `mcp-server/novel_codex_mcp/handlers/simple.py:22-25`) keep working exactly as they do today, unaware GraphQL exists.

### A related finding worth tracking as a follow-on

Tracing the MCP lore handlers surfaced the same performance question this POC is studying, one layer up — at the MCP↔API boundary instead of the API↔DB boundary:

- `handle_get_lore_documents_batch` (`mcp-server/novel_codex_mcp/handlers/batch.py:32-42`) loops and calls `api_call(f"/lore-documents/{doc_id}")` once per document ID — N HTTP round trips to fetch N documents, the same N+1 shape, just at a different boundary. `handle_get_characters_batch` did the identical thing for characters; fixed (2026-08-08) with a `charactersByIds(ids: [ID!]!): [Character!]!` query, the same shape as `loreDocumentsByIds` — noticed live from the API access logs (frequent individual `GET /characters/{id}` calls during a `/write-chapter` cast lookup), not from re-reading this doc.
- `filter_fields` / `apply_preview_mode` / `truncate_content` (`mcp-server/novel_codex_mcp/utils.py:57-99`) are a hand-rolled, **after-the-fact** approximation of GraphQL field selection: the REST call already transferred the full record (including full `content`), and MCP discards most of it in Python afterward based on the caller-supplied `fields`/`preview_only` arguments. A GraphQL query like `documents(ids: [...]) { id title content(maxLength: 500) }` would let the resolver fetch and serialize only what's requested, in one round trip, at the source — a closer match to what these tools actually want.

This makes MCP arguably a **stronger** future case for GraphQL than the Svelte UI: each tool call wants a bespoke shape decided at call time by the model, which is exactly GraphQL's use case, whereas today that's approximated with narrow REST endpoints plus hand-rolled batching-loop and truncation glue in `utils.py`.

**Explicitly not pursued in this pass** — pointing MCP at `/graphql` is a second consumer, a second migration, and its own POC; doing it alongside the Svelte-facing work would blur what the benchmarking numbers are even measuring. Noted here as a phase-2 candidate, not scoped now.

## Frontend (deferred)

Backend-only initially, exercised via Ariadne's built-in GraphiQL playground (served at `/graphql` in a browser) or `curl`. If this graduates past "backend POC" to an actual UI touchpoint later: a plain `fetch` POST to `/graphql` from a small `frontend/src/js/api/graphql-client.ts`, matching the existing lightweight wrapper style in `frontend/src/js/api/client.ts` — no Apollo/urql, no client-side cache/state machinery this app has no use for at its current scale.

## REST's role here: benchmark baseline, not a permanent parallel surface

Earlier drafts of this idea floated "GraphQL and REST living side by side long-term, each covering whatever domains suit them." Revised stance, in the interest of not accumulating cruft: for the Lore pilot slice specifically, REST is kept **only as long as it's needed to benchmark against** — it's the control group, not a permanent duplicate. It stays exactly as-is (nothing about `/api/v1/lore-*` changes) for the duration of the POC, since the frontend and MCP still depend on it and the whole benchmarking plan requires an unmodified baseline to compare against. But this isn't a commitment to maintain two parallel APIs for Lore forever. If the POC succeeds and Lore's GraphQL path actually replaces its REST usage in the frontend/MCP down the line, the REST Lore endpoints become the kind of dead, superseded surface the project's no-cruft policy says to remove — not something to keep around indefinitely "just in case." That's a decision for after the POC proves itself, not now; noted here so the intent is on record before it's forgotten.

## Exit criteria

- Nested-relation query (case 3 above) lands within roughly 2–3x of the REST equivalent, and SQL query count stays flat regardless of result set size — no linear-in-N query growth.
- The schema-first + thin-service + eager-load-on-measured-need pattern is clear enough to write up as a reusable recipe for a future work project. That's the actual deliverable — proving a transferable pattern, not chasing runtime performance on a personal SQLite pet project.
- If nested queries stay disproportionately slow even after `selectinload`, that finding — documented here — is still a successful outcome: it pins down what actually costs 10x instead of leaving "GraphQL is slow" as an unexamined belief.

## Non-goals

- No Apollo/urql client.
- No auth/permissions changes.
- No migration of chapters, characters, or timeline to GraphQL.
- ~~No mutations in this pass~~ — superseded: see "Phase 2: Mutations" below. Everything else on this list still holds.

## Scaffold status

The three prerequisite open questions below are resolved and implemented:

- **Env flag** — `ENVIRONMENT` turned out to already exist (`.env.example`, `compose.yml`), just unread by any code. It was also **duplicated**: the dev service set both `DEVELOPMENT=true` (unused anywhere) and `ENVIRONMENT=development`. Removed the redundant `DEVELOPMENT=true` line from `compose.yml` and standardized on `ENVIRONMENT` as the one flag. `api/main.py` now reads it once at module load: `IS_DEV = os.getenv("ENVIRONMENT", "development") != "production"`.
- **`ariadne` dependency** — added to `api/requirements.txt` (runtime, not dev-only — the import in `main.py` runs in every environment even though the mount itself is dev-gated).
- **The mount** — `api/graphql_app/` (named to avoid shadowing the real `graphql` package from `graphql-core`, a transitive dependency of ariadne, since `api/` is the import root) holds `schema.graphql` (currently just `type Query { ping: String! }`) and `resolvers.py` (sync `ping` resolver, per the "sync resolvers, not async" decision above). `main.py` mounts it behind `if IS_DEV:`.
- **Verified live**: rebuilt the dev container (`docker compose up -d --build api`) — `POST /graphql/ { ping }` → `{"data":{"ping":"pong"}}`; REST endpoints unaffected (still 200). Confirmed the gate actually gates: hitting `/graphql/` on the separately-running `api-prod` container (`ENVIRONMENT=production`) returns 404, REST still resolves there. Note: `curl POST /graphql` (no trailing slash) 307-redirects to `/graphql/` — expected Starlette `Mount` behavior, transparent to browsers/`fetch`, just needs the trailing slash for direct `curl` testing.
- **Unrelated finding, not touched**: `api-prod`'s REST calls into `/lore-documents` are currently 500ing — `sqlite3.OperationalError: no such column: lore_documents.is_archived`. Pre-existing, stale prod DB schema (missing an `is_archived` migration), unrelated to this POC and out of scope here — flagging so it isn't mistaken for something this change caused.

### Lore schema and resolvers

`api/graphql_app/schema.graphql` now defines `LoreFolder`, `LoreDocument`, `LoreSearchResult`, and a `DateTime` scalar, on top of the `ping` scaffold. `api/graphql_app/resolvers.py` implements them:

- **Session lifecycle** — a `DBSessionExtension` (using Ariadne's `Extension.request_started`/`request_finished` hooks) opens one `SessionLocal()` per GraphQL request and closes it at the end, matching REST's one-session-per-request lifecycle (`api/database.py`'s `get_db`). This matters for the benchmarking plan: without it, GraphQL would pay extra session-open overhead REST doesn't, skewing the timing comparison for reasons that have nothing to do with GraphQL itself.
- **Case conversion** — `make_executable_schema(..., convert_names_case=True)` (Ariadne 1.1.0's built-in mapper) handles camelCase field/argument names against snake_case Python attributes automatically, so most fields (`parentFolderId`, `isArchived`, etc.) needed no manual resolver at all.
- **One consistent backing type per GraphQL type** — every resolver that can produce a `LoreDocument` returns the same thing: the raw SQLAlchemy model. Initially `LoreFolder.documents` called the REST list endpoint's `read_lore_documents()` directly to avoid duplicating its filter logic, but that returns `LoreDocumentListResponse` (a Pydantic summary with `folder_id`, no `content`, no `folder` relationship) — inconsistent with `Query.loreDocument(id)`, which returns a raw ORM object. Caught before testing: a GraphQL type needs one consistent backing shape across every field that can produce it, so `LoreFolder.documents` now queries `LoreDocument` directly instead (a few duplicated filter lines, deliberately — see below).
- **`searchLore` reuses `search_lore_content()` directly** (`api/routes/lore_search.py:141`), unmodified — resolves the "avoid duplicating the scoring/snippet logic" open question in favor of reuse, since that function returns plain dicts (FastAPI's `response_model` does the Pydantic validation at the HTTP layer, not the function itself) which Ariadne's default resolver handles natively. `LoreSearchResult` is its own GraphQL type, not force-fit into `LoreDocument`, since a search hit (snippets, relevance) isn't the same shape as a document.
- **Naive by design** — `LoreFolder.subfolders`/`LoreDocument.folder` resolve via bare SQLAlchemy relationship lazy-loading (default resolver, zero custom code); `LoreFolder.documents`/`documentCount` are explicit per-folder queries. Nothing here does `selectinload` yet — intentional, per the "measure before optimizing" decision; the N+1 pattern this produces is exactly what the benchmarking plan needs to observe.

**Verified live** against real project data (the same "Locations" folder from the original pagination bug this whole exploration started from):

```graphql
{
  loreFolder(id: 12) {
    id
    name
    documentCount
    documents {
      id
      title
      contentPreview
      isArchived
      createdAt
      folder {
        id
        name
      }
    }
  }
}
```

→ correctly returns all 3 documents (Dave's Home, The Hanged Man Pub, The Agency — UK Office), `documentCount: 3`, working `DateTime` serialization, and the `folder` backreference resolving via lazy-load. Root `loreFolders(projectId: 1)` with nested `subfolders` and `searchLore(projectId: 1, query: "Hanged Man")` (reusing REST's scoring) both verified working too. REST endpoints unaffected (still 200), and all 45 existing lore pytest tests still pass.

One cosmetic note: `searchLore`'s `fullPath` field inherits a pre-existing REST bug (`api/routes/lore_search.py:208` concatenates folder path and title with no separator — `"...LocationsThe Hanged Man Pub"`). Left as-is since it's inherited via direct reuse, not introduced here, and fixing REST's search route is out of scope for this POC.

## Phase 2: Mutations (implemented and verified)

The read-only POC proved the pattern. This is the first real step past it — the query side can't be the whole story if GraphQL is meant to actually take over Lore's REST usage eventually. Planned before writing any code, per how every other phase here has gone: verify assumptions live, then build.

### Mutation set

One GraphQL mutation per existing REST write endpoint for Lore — no more, no less, so parity with what the frontend/MCP already rely on is the actual scope, not a redesign of the write surface:

```graphql
input LoreFolderCreateInput {
  projectId: ID!
  name: String!
  parentFolderId: ID
  position: Int
}

input LoreFolderUpdateInput {
  name: String
  parentFolderId: ID
  position: Int
}

input LoreDocumentCreateInput {
  projectId: ID!
  folderId: ID
  title: String!
  content: String
  position: Int
}

input LoreDocumentUpdateInput {
  title: String
  content: String
  folderId: ID
  position: Int
}

type Mutation {
  createLoreFolder(input: LoreFolderCreateInput!): LoreFolder!
  updateLoreFolder(id: ID!, input: LoreFolderUpdateInput!): LoreFolder!
  deleteLoreFolder(id: ID!): Boolean!

  createLoreDocument(input: LoreDocumentCreateInput!): LoreDocument!
  updateLoreDocument(id: ID!, input: LoreDocumentUpdateInput!): LoreDocument!
  archiveLoreDocument(id: ID!): LoreDocument!
  unarchiveLoreDocument(id: ID!): LoreDocument!
  deleteLoreDocument(id: ID!): Boolean!
}
```

Explicitly **excluded from this phase**: `create_lore_documents_batch` (bulk import — a distinct feature, not core CRUD) and `convert_lore_document_spelling` (a utility action, not a mutation in the usual sense). Neither blocks the frontend/MCP migration; both can follow later as their own small additions if actually needed, not built speculatively now.

### Why these resolvers write ORM code directly, not reuse the REST route functions

`searchLore` reused `search_lore_content()` directly because duplicating its relevance-scoring/snippet logic would've been real, costly duplication. The write endpoints don't have that problem — `create_lore_document`, `update_lore_document`, etc. are each a handful of field assignments plus `db.commit()`, not algorithmically interesting. What they _do_ have that blocks direct reuse: every REST write endpoint takes a `background_tasks: BackgroundTasks` parameter (FastAPI's DI-provided mechanism for deferring embedding/FTS-index updates past the response), and Ariadne resolvers aren't FastAPI route handlers — there's no `BackgroundTasks` being injected into them, and Ariadne has no first-class equivalent.

**Decision:** mutation resolvers implement the ORM logic directly (consistent with how the query resolvers already work straight against the ORM, not through REST), and call the same underlying indexing functions REST calls — but scheduled differently:

- `index_lore_document_fts()` (`services/fts_search.py`) is synchronous and fast (local FTS5 update, no network call) — call it inline, no deferral needed.
- `embed_lore_document()` (`services/embeddings.py`) is `async def` and calls out to Ollama — genuinely worth not blocking the mutation response on. REST defers it via `BackgroundTasks`; GraphQL mutations will fire it via `asyncio.create_task()` from the sync resolver instead, since Ariadne has no response-attached background-task mechanism to hook into. **Verified this actually works** (not assumed): a sync-context call to `asyncio.get_running_loop().create_task(...)`, with the task held in a module-level `set` and cleaned up via `add_done_callback` (the standard pattern to prevent a fire-and-forget task from being garbage-collected mid-flight — see [asyncio docs](https://docs.python.org/3/library/asyncio-task.html#asyncio.create_task)), correctly returns immediately and lets the coroutine finish independently afterward. This works because sync GraphQL resolvers execute directly on the event-loop thread (established back in the "sync resolvers, not async" section) — there's a live loop to schedule onto.

### Error handling

REST raises `HTTPException(404, ...)` for not-found IDs. GraphQL's nearest equivalent is raising `graphql.GraphQLError` from the resolver — it surfaces in the response's `errors` array (with `data` null for that field), which is closer to REST's "this failed" semantics than silently returning `null` for the mutated object would be. Decision: raise `GraphQLError(f"Lore folder {id} not found")` etc., matching each REST route's not-found message, rather than making 404 look like a successful empty result.

### The "move to root" null-vs-omitted question

REST's `update_lore_folder`/`update_lore_document` distinguish "argument not provided" from "argument explicitly set to null" via Pydantic's `model_fields_set`, specifically so a client can move a folder/document to root (`parent_folder_id: null`) without that being indistinguishable from "don't touch this field." GraphQL's spec has the same distinction at the AST level (an omitted argument vs. an argument explicitly passed as `null` are different things), and Ariadne resolvers should only receive omitted-optional arguments as absent from `kwargs` rather than as `None` — but this needs to be **verified against the actual running behavior before relying on it**, the same way every other assumption in this doc has been checked rather than presumed. First implementation step, before writing the rest of the resolver: confirm this empirically with a throwaway mutation call.

### Testing approach — this is real data, not a fixture DB

The read-only POC could verify directly against real project content (the "Locations" folder) with zero risk. Mutations can't be verified that way. Plan: create a clearly-labeled, disposable folder (e.g. `"GraphQL mutation test — safe to delete"`) via the new `createLoreFolder` mutation, exercise create/update/archive/delete against documents inside _that_ folder only, then delete the folder itself as cleanup at the end of the verification pass — never mutating existing real content. Full test suite (currently 286 tests) still gets run after, same as every other change in this branch.

### File/schema organization

Adds a `type Mutation { ... }` block to `schema.graphql` and a `mutation = MutationType()` in `resolvers.py`, registered alongside `query` in `make_executable_schema`. Still one file each per the earlier "no premature file-splitting" decision — mutations don't change that calculus, they're the same size order of magnitude as what's already there.

### Implementation results

Both plan-stage empirical checks confirmed exactly as expected before writing the real resolvers: an omitted input field is genuinely absent from the resolver's `input` dict (not present-as-`None`), and `convert_names_case=True` converts input _field_ names the same way it converts output field names (`parentFolderId` → `parent_folder_id` as the dict key). `"parent_folder_id" in input` correctly replicates REST's `model_fields_set` check.

All 8 mutations verified live against a disposable folder (`createLoreFolder` → `createLoreDocument` → `updateLoreDocument` incl. move-to-root via explicit `folderId: null` and move-back → `archiveLoreDocument`/`unarchiveLoreDocument` → `deleteLoreDocument` → `deleteLoreFolder`), plus not-found handling on both `updateLoreDocument`/`updateLoreFolder` with a bogus ID (correctly surfaces as a `GraphQLError` in the `errors` array, `data: null`, not a silent empty success). Cleaned up completely — real project data (148 lore documents, project 1) unchanged before and after. Full test suite (286 tests) passes; REST unaffected.

**A real bug, found only by testing, not by reasoning about it:** `deleteLoreDocument` initially used the raw GraphQL `id` argument (rather than `document.id`) when calling `delete_lore_document_embedding`/`delete_lore_document_fts` after deleting the row. Turns out GraphQL's `ID!` scalar delivers Python `str`, not `int`, regardless of the resolver's type hint (`id: int` is just documentation — graphql-core doesn't enforce it) — confirmed directly: `echoIdType(id: 259)` arrives in the resolver as `'259'` (`str`), not `259` (`int`). SQLAlchemy's typed ORM query layer (`LoreDocument.id == id`) coerces that transparently, so every lookup/filter worked fine throughout testing. But `delete_lore_document_fts`'s raw `text("DELETE FROM fts_lore_documents WHERE document_id = :did")` against FTS5's `UNINDEXED document_id` column does **not** get that coercion — SQLite's usual type-affinity coercion doesn't extend to FTS5 virtual table columns the same way. Result: the DELETE matched zero rows, silently — no exception, no error, nothing in the logs (a pre-existing, unrelated logging-formatter bug — `KeyError: 'request_id'` when logging outside a request context — would have masked a real exception here too, compounding the silence, though it turned out not to be the actual cause). The FTS row for a deleted document just... stayed, indefinitely, invisible unless someone thought to check.

Found by direct SQLite inspection after each mutation, not by inspecting the code — the code _looked_ correct. Fixed by capturing `document_id = document.id` (the ORM attribute, genuinely an `int`) before `db.delete(document)`, since `document` is unusable after that point. Worth calling out because it's exactly the kind of bug this project's whole "measure, don't guess" discipline exists to catch, and it very nearly shipped clean since every other resolver in this file happened to be protected by SQLAlchemy's query-layer coercion without that being a deliberate choice anywhere — the raw-SQL FTS calls were the one place that safety net didn't reach.

## Going always-on (no longer IS_DEV-gated)

Frontend/MCP migration was the next planned phase — but the frontend has two separate deployments, `frontend-dev` (→ `api`, `IS_DEV=true`) and `frontend-prod` (→ `api-prod`, `IS_DEV=false`). Wiring real Lore functionality to `/graphql` while it stayed dev-gated would have silently broken Lore in prod — there's no dev-only endpoint to fall back to. This forced the decision flagged as open since the very first scaffold commit: whether `/graphql` should ever leave dev.

**Decision: always-on, same posture as REST** (no auth on either surface today). `debug` stays tied to `IS_DEV` so error responses don't leak stack traces outside dev — verified live: prod's not-found error response omits the `extensions` debug detail dev's includes, while the actual `GraphQLError` message text (our own, e.g. "Lore folder 999999 not found") is intentional application text either way, not a leaked traceback. `/ping` and the `/debug/query-count/*` benchmark-support endpoints stay `IS_DEV`-only — they're diagnostic tooling for `graphql_benchmark.py`, not something the frontend/MCP will ever call.

Added `/graphql` proxying alongside the existing `/api`/`/uploads` rules in both places that route to the backend: `frontend/vite.config.cjs` (dev server + preview) and `frontend/docker/nginx.conf.template` (the prod frontend's actual reverse proxy, since prod serves built static files through nginx, not Vite's dev server).

### This forced open a real, unrelated production bug

Un-gating `/graphql` meant it would actually run against `api-prod`'s real database for the first time — and immediately hit the same `no such column: lore_documents.is_archived` error found (and left alone, as out of scope) back when this exploration started. `api-prod`'s database was one migration behind (`383d1c1decc8` vs. head `af41178c8202` — the migration that added `is_archived`, dated 2026-07-15). Not something this POC caused; something it made impossible to keep ignoring, since GraphQL would fail the exact same way REST already silently was.

Turned out to be bigger than a missing migration: prod's data was also stale relative to dev's (dev is where real writing/editing actually happens day to day). Decision, made explicitly rather than assumed: replace `api-prod`'s database wholesale with dev's, not just patch the schema gap — dev already covered by daily restic backups, so the operation had a safety net beyond the extra local pre-swap backup taken anyway.

**What was done**, in order: checkpointed dev's WAL into its main db file (`PRAGMA wal_checkpoint(TRUNCATE)`, via the running dev container's own engine — a clean, complete single-file snapshot, not a copy with in-flight WAL data left behind) → stopped `api-prod` → backed up its current (stale) database to `data/backups/novel_codex-preswap-<timestamp>.db` → copied dev's checkpointed `.db` over prod's, clearing the old `-wal`/`-shm` sidecar files → restarted `api-prod` → rebuilt its image (it was still running pre-mutations code) → verified: `alembic current` now matches head, REST 200s, GraphQL matches dev's data exactly (same 2 root folders, same 148 documents, same `Locations` folder contents), debug-mode error verbosity correctly differs between dev/prod, and no mutation-testing artifacts leaked into the copy.

## Phase 3: Frontend

`frontend/src/js/api/lore-folders.ts` and `lore-documents.ts` were rewritten **in place** — same exported function names, same signatures, same snake_case `LoreFolder`/`LoreDocument` return shapes as the REST versions they replace. Found by auditing every actual call site first (`PlannerPage.svelte`, `LoreEditor.svelte` — nothing else touches these modules): callers don't change at all, only the transport underneath does.

### Schema gaps found by writing the client, not by re-reading the schema

Three fields the read-only POC never needed turned out to be required once real frontend code needed to consume the data:

- **`loreFoldersFlat`/`loreDocuments`** (new top-level queries) — the frontend builds its own folder tree client-side from a flat list (`FolderItem.svelte` filters by `parent_folder_id`), not from GraphQL's nested `subfolders`/`documents` shape the benchmark queries were built around. `loreFolders` (root-only, nested) was the wrong query for this; these two flat, REST-shaped ones are the right ones, matching `/lore-folders/flat` and `/lore-documents/` respectively.
- **`LoreFolder.projectId`, `LoreDocument.projectId`/`folderId`, `LoreFolder.createdAt`/`updatedAt`** — the frontend's TS types require `project_id` on folders, and `LoreEditor.svelte` reads `folder_id`/`project_id` straight off a loaded document. `LoreFolder` was missing timestamps entirely (only `LoreDocument` had them from the original POC schema). All auto-mapped via `convert_names_case` once added — no resolver code needed, just SDL.
- **`LoreDocument.content`** (full, not just the 400-char `contentPreview`) — the editor needs real content to edit. Added as nullable (`String`, not `String!`): the DB column is nullable and the frontend's own defensive `loreDoc.content || ""` confirms it, despite the TS type claiming non-null.

### Design choices worth recording

- **Update mutations only send present keys.** `"folder_id" in data` (not `data.folder_id !== undefined`) decides whether a field goes into the GraphQL `input` object at all — an omitted key leaves the field untouched server-side, an explicit `folder_id: null` clears it. Same omitted-vs-null distinction the mutation resolvers already handle (verified earlier in Phase 2), now threaded through the client correctly instead of assumed to "just work."
- **List vs. single-item field selection differs on purpose.** List-returning functions (`getLoreDocumentsByProject`, `getLoreDocumentsByFolder`, `getRootLoreDocuments`) request `contentPreview` only; single-item fetch and every mutation request full `content`. Matches REST's own split (`LoreDocumentListResponse` vs. `LoreDocumentResponse`) — some documents run past 100k characters, not something to pull for every row of a list.
- **Dropped `getLoreFolders(params)`/`getLoreDocuments(params)`.** Generic, REST-query-param-shaped, and redundant with the `ByProject`/`ByFolder` variants that already covered every real call site — awkward to map onto GraphQL's typed arguments for no actual use. `index.ts`'s barrel exports updated to match. Kept `getRootLoreFolders`, `getRootLoreDocuments`, `getLoreDocumentsByFolder`, and `deleteLoreDocument` even though none are called by the UI today: real, meaningful, individually-mappable capabilities, not generic pass-through cruft.
- **`graphql-client.ts`** is a single `graphqlRequest<T>()` function — no Apollo/urql, matching `client.ts`'s plain-fetch style, per the original "Why" section's stance on client tooling.

### Verified

`tsc --noEmit` clean (same pre-existing, unrelated codemirror errors only), `eslint` clean on every changed file, and the Vite dev proxy (`/graphql` added alongside the existing `/api`/`/uploads` rules, plus the equivalent `location /graphql/` block in `frontend/docker/nginx.conf.template` for the prod frontend, which serves static files through nginx rather than Vite) correctly forwards a real `POST /graphql/` through to the backend end-to-end. Browser-level UI verification — actually clicking through Lore browsing/create/edit/archive/delete/move — was done by the user directly (not driven via headless Chromium here, per standing preference `[[feedback_no_chromium_verification]]`), and confirmed working.

## Phase 4: MCP

`mcp-server` is a fully separate process talking to the backend purely over HTTP (`mcp-server/novel_codex_mcp/utils.py`'s `api_call`) — confirmed all the way back when this exploration first assessed MCP's impact. That separation made this phase mechanically simple (swap the transport a handler calls, keep everything else identical) but the actual audit turned up more surface than either the frontend or Phase 2 had: 12 lore-related tools across four handler files, not a handful.

### Scope, decided before writing code

Migrated: `get_lore_document`, `search_lore_documents`, `create_lore_folder`, `create_lore_document`, `update_lore_document`, `archive_lore_document`, `unarchive_lore_document`, `get_lore_tree`, `browse_lore_folder`, `get_lore_documents_batch`, and `list_lore_folders`.

Stayed on REST, deliberately: `create_lore_documents_batch` (bulk import) and `convert_lore_document_spelling`/`check_lore_document_spelling` (utility actions) — same scope boundary Phase 2's mutations already drew, for the same reasons.

`list_lore_folders` got a more careful call. Its tool description ("list all lore folders") is thin next to `get_lore_tree`'s ("use this FIRST", paths + counts, lighter payload) and `browse_lore_folder`'s explicit step-two role — it looks functionally superseded, and the first instinct was to leave it on REST and "investigate later." Wrong move, caught before committing it: reverting working, already-tested code back to REST doesn't help answer whether the tool is actually used — that's a question about the tool itself (is it ever called?), completely independent of which transport backs it. Keeping it migrated costs nothing once written. So it's migrated like everything else; whether it's worth keeping _as a tool_ at all is the open follow-up, tracked separately.

### New schema surface this phase needed

- **`loreDocumentsByIds(ids: [ID!]!)`** — the actual point of this phase. `get_lore_documents_batch` looped N individual REST calls (one per document ID); this replaces it with one batched query.
- **`loreDocuments` extended with `folderId`/`skip`/`limit`** — `search_lore_documents` needed folder-scoped, paginated results the query didn't support yet. `limit` stayed nullable with no default, deliberately: a defaulted limit is exactly the bug that started this whole exploration, and every frontend call still omits it entirely.
- **`LoreFolder.path`** — `get_lore_tree`/`browse_lore_folder` both need the computed path string (`/worldbuilding/locations`) REST builds via `build_folder_path()`. Reused that function directly from the resolver rather than reimplementing the parent-chain walk — same pattern as `searchLore` reusing `search_lore_content()` in Phase 1. Confirmed it reproduces REST's exact output, quirks included (the same leading-slash artifact already seen from `searchLore`'s `fullPath`).

### A real, bounded limitation, stated plainly rather than glossed over

`get_lore_tree` is genuinely recursive in REST (`build_folder_tree` walks unbounded depth in Python). A GraphQL query can't express "however deep it goes" the way a recursive function can — the migrated version goes 3 levels of subfolders deep, hardcoded. That's one level of headroom past this project's actual real depth (2 levels, confirmed by the benchmark data earlier in this doc), not a true infinite-depth equivalent. Documented here so it's a known, deliberate tradeoff rather than something someone discovers by surprise on a much deeper project.

### Field-shape parity: GraphQL's camelCase back to REST's exact snake_case

Every migrated handler's result gets mapped back to REST's original field names (`lore_document_from_graphql`, `lore_document_summary_from_graphql`, `lore_folder_from_graphql` in `utils.py`) before returning. This isn't cosmetic — `filter_fields`/`apply_preview_mode` and any caller-supplied `fields` list were written against REST's snake_case names; skipping this step would have silently broken field filtering for every migrated tool the moment the underlying transport changed. Two document mapper variants matter: REST's list/preview endpoints only ever returned `content_preview` (some documents run past 100k characters), single-item/mutation endpoints returned full `content` — the same split already made for the frontend client in Phase 3.

### A finding that repeated the Phase 3 lesson

Benchmarking the batch fix's first sample showed it **slower** than the old N-calls loop (156ms vs. 55ms) — nearly reported that as the headline number. Recognized the shape immediately: identical to the 194ms REST app-time misread from Phase 3's Server-Timing work, a cold-start artifact from measuring exactly once. Ran 10 iterations before concluding anything this time. Real numbers: batched median **14.4ms** vs. old N-calls median **58.2ms** — roughly 4x faster, consistent across 9 non-outlier samples. The flagship-fix thesis (MCP's N+1 HTTP pattern being the strongest case for GraphQL) holds, but only because it got measured properly rather than trusted from one run.

### Verified

Full MCP test suite (45 tests) passes throughout — `test_lore_handlers.py`/`test_write_handlers.py` updated to mock `graphql_call` with realistic full-shape fake responses instead of `api_call` with minimal REST-shaped dicts, since the mappers access several fields without `.get()`. Live smoke tests against the real running API for every migrated handler, including `list_lore_folders`, a full disposable-folder create → update → conflict-check → archive → unarchive → delete cycle (optimistic concurrency via `expected_updated_at` preserved exactly), and the batch-fetch timing comparison above. Confirmed REST-only tools (`check_lore_document_spelling`, `create_lore_documents_batch`) untouched and still working. Backend test suite (286 tests) still passes throughout — no regressions from the accumulated schema additions.

**One gap found auditing this phase for retirement readiness**: `search_lore_text` (fuzzy search with snippets — distinct from `search_lore_documents`, a filtered list) had been missed entirely and still called REST's `/lore/search` directly. Migrated to `searchLore` (already built since the read-only POC) before retirement could proceed, since leaving it would have blocked removing that endpoint. A reminder that "migrate everything" audits need to actually enumerate every call site, not just the ones already top of mind.

## Phase 5: REST retirement (final phase)

With frontend and MCP both migrated, most of the REST Lore surface had no remaining consumer. Retiring it wasn't "delete everything" — a careful audit against every actual remaining caller (not just frontend/MCP, but the benchmark script and even a test fixture in an unrelated feature) determined exactly what could go.

### What stayed, and why

| Endpoint                                     | Kept for                                                                                                                                                                                 |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `POST /lore-documents/batch`                 | MCP's `create_lore_documents_batch` (bulk import, out of GraphQL scope since Phase 2)                                                                                                    |
| `GET /lore-documents/{id}/spelling-check`    | MCP's `check_lore_document_spelling`                                                                                                                                                     |
| `POST /lore-documents/{id}/convert-spelling` | MCP's `convert_lore_document_spelling`                                                                                                                                                   |
| `GET /lore-folders/`                         | `api/scripts/graphql_benchmark.py`'s REST comparison baseline — left byte-for-byte unchanged (same eager-load behavior) so the benchmark numbers already recorded in this doc stay valid |

Everything else — create/get/update/archive/unarchive/delete document, create/get/update/delete folder, `/lore-folders/flat`, `/lore/tree`, `/lore/search`, `/lore/browse/{id}` — had zero remaining callers and was removed.

### A real dependency found before deleting anything

`test_project_export.py` used `POST /lore-folders/`/`POST /lore-documents/` purely as test-data setup for an unrelated feature (the Markdown export), not to test lore itself. Removing those routes would have broken that test's fixtures. Found by grepping every REST lore call site across the whole `api/tests/` directory before touching routes, not discovered after the fact — reworked to create data directly via the ORM instead.

### `build_folder_path`/`search_lore_content`: decorator removed, not the function

Both live in `api/routes/lore_search.py`, both are directly imported and called by `api/graphql_app/resolvers.py` (`LoreFolder.path` and `searchLore` respectively). Retiring their REST routes meant removing the `@router.get(...)` decorators, not the functions — the module is now a plain "shared lore search/path-building helpers" file with no router at all, and its registration in `main.py` was removed accordingly (an `include_router()` call for a router with zero routes left would have been genuinely pointless).

Also verified before removing anything: history tracking (`store_lore_history`) is a real database-level trigger from an Alembic migration, not Python route logic — confirmed safe to remove routes without silently breaking version history for GraphQL-driven writes.

### What the removal orphaned, and cleaning it up properly

Route removal alone would have left real cruft behind:

- **8 Pydantic schemas** with zero remaining references (`LoreFolderCreate`/`Update`, `LoreDocumentUpdate`, `LoreFolderTreeNode`, `LoreDocumentSummary`, `LoreTreeResponse`, `LoreSearchResult`, `LoreFolderContents`) — removed. Caught one real bug this created before it shipped: a dangling `LoreFolderTreeNode.model_rebuild()` call left at the bottom of `schemas.py` that would have crashed the entire app at import time.
- **~26 REST tests** for the removed endpoints, across `test_lore_folders.py`, `test_lore_documents.py`, and `test_schemas.py` — removed, keeping only what still exercises a surviving endpoint.
- **`conftest.py`'s autouse `disable_embeddings` fixture** referenced `routes.lore_documents.delete_lore_document_embedding` by name — removing that import broke the fixture, which broke _every_ test in the suite (not just lore ones), not just the lore tests. Fixing it surfaced a second, independent gap: GraphQL's mutation resolvers bind `embed_lore_document`/`delete_lore_document_embedding` themselves for the same operations, and were never covered by this fixture's "disable background embedding for every test" guarantee at all — a latent hole that happened not to matter yet only because no pytest test currently exercises a GraphQL mutation. Fixed both in the same pass.

### Verified

Full backend suite (260 tests, down from 286 — exactly the ~26 removed), full MCP suite (45 tests), and the benchmark script all pass. A broad `ruff check .` sweep across the backend surfaced nothing lore-related beyond what was already fixed. Deployed and verified identically in `api-prod`: kept endpoint (`GET /lore-folders/`) still 200s, removed endpoints 404, GraphQL queries/mutations unaffected.

**Migration complete.** All five planned phases (POC → mutations → frontend → MCP → REST retirement) are done for the Lore domain.

## Phase 6: Project + Series + Book (next domain, in progress)

Lore was a bounded pilot by design (see "Proposed scope" above — "not... migrating any other domain" was explicit). Having proven the pattern (schema-first Ariadne, sync resolvers, selection-set-aware `selectinload`, phase-by-phase rollout with a check-in between each), the decision now is to extend it, one domain at a time, top-down: **Project → Book** first, since Project is trivial (flat CRUD, no relationships worth eager-loading) and Book is the next simplest — bigger than Lore's two-table pair in column count, but flatter in shape (one join to `Series` for a denormalized title, no multi-level tree).

**Series added mid-phase, not planned from the start.** The original scoping missed that `Series` sits between `Project` and `Book` in the entity hierarchy — caught only once the frontend pass was done and it became visible that `BookModal.svelte`/`SeriesModal.svelte` needed series data too, and REST's `/series` surface (`routes/series.py`) was still there, unmigrated, sitting right next to the two domains that had just been converted. Added for completeness once flagged, following the same read→mutations→frontend structure as Project/Book rather than being treated as an afterthought bolted on.

### Scope for this pass (read-only schema + resolvers only — Phase 1 of this sub-migration, naming continues from where Lore's phases left off numerically at the top level but restarts as "Phase 1" for this domain internally)

**In:** `Project` (`id`, `title`, `description`, `createdAt`) and `Book` (all scalar columns plus `project`/`seriesTitle` relations, reusing the `outerjoin(Series, Book.series_id == Series.id)` shape `routes/books.py` already uses so `seriesTitle` doesn't cost a second query per book). Queries: `projects`, `project(id)`, `books(projectId, search, skip, limit)`, `book(id)`, `searchBooksByTitle`.

**Explicitly deferred**, each its own future scope decision rather than assumed in-scope now:

- Cover image upload/delete (multipart file I/O) and ePub/Markdown export (binary streaming + blob download) — GraphQL doesn't do either cleanly; REST-permanent, same posture as the 4 endpoints Lore kept in Phase 5.
- Book↔Character relationship reads/writes — touches the Character domain, which hasn't been planned yet. No `characters`/`characterIds` field on `Book` this pass, to avoid quietly widening scope into a domain that hasn't had its own scoping conversation.
- `Book.chapters` — same reasoning, Chapters domain out of scope for now.
- Mutations, frontend (`projects.ts`/`books.ts`), MCP (`list_projects`, `list_books`, `get_book_details`, `search_books_by_title`, `search_series_by_title`) — follow as separate phases once this read-only slice is verified, matching the check-in cadence Lore used between its own phases.

### File layout, reconsidered

Lore's "Open questions" section flagged file-splitting (`schema.graphql`/`resolvers.py` into per-domain files) as a decision deferred specifically until "a second domain arrives" — which is now. Reconsidered rather than reflexively deferred again: at this pass's scope (roughly +60 lines SDL, +80–100 lines resolvers), the combined files land around ~200 lines of SDL and ~550 lines of resolvers — still comfortably one-screen-ish, and splitting now would be structuring for a problem (an unwieldy multi-domain file) that hasn't actually arrived yet, the same premature-abstraction failure mode this project generally avoids. Staying single-file for this pass; revisiting for real once a third domain lands or either file actually gets hard to navigate, whichever comes first.

### Status

**Read-only schema + resolvers done and verified.** `Project` (`id`, `title`, `description`, `createdAt`) and `Book` (all scalar columns + `project`/`seriesTitle` relations) added to `schema.graphql`; `projects`, `project(id)`, `books(projectId, search, skip, limit)`, `book(id)`, `searchBooksByTitle` resolvers added to `resolvers.py`, wired into `main.py`'s `make_executable_schema`. `Book.project`/`Book.seriesTitle` resolve via `selectinload(Book.project)`/`selectinload(Book.series)` applied unconditionally on every books/book/searchBooksByTitle query — simpler than Lore's selection-set-aware recursion since these are flat one-hop relations, not a tree, and the extra batched query per relation is cheap regardless of whether the field was actually requested.

**A real, non-obvious bug found writing the first-ever GraphQL test** (`api/tests/test_graphql_books.py`) — flagged as a known gap in the Phase 5 write-up ("no pytest test currently exercises a GraphQL mutation... a latent hole") but it turned out to affect queries too, and nobody had hit it until now: `DBSessionExtension.request_started` (`api/graphql_app/resolvers.py`) calls `SessionLocal()` directly rather than going through FastAPI's `Depends(get_db)`, so `app.dependency_overrides[get_db]` — the mechanism the test suite's `client` fixture uses to redirect every REST request to an isolated in-memory test database — never applied to GraphQL at all. Every GraphQL query in a test was silently hitting the real dev database and returning real project/book data instead of each test's fixtures; tests only caught this because the returned titles ("Dave", "The Congo Conspiracy") obviously weren't the fixture data being asserted on. Fixed in `conftest.py`'s `client` fixture: monkeypatches `DBSessionExtension.request_started`/`request_finished` for the duration of each test so GraphQL requests share the exact same `db_session`/transaction REST requests already get, rather than opening a second, unrelated session. `request_finished` becomes a no-op under test since the `db_session` fixture's own teardown (rollback + close) owns that session's lifecycle.

9 new tests, full backend suite 269 passed (up from 260), `ruff check`/`ruff format` clean on all changed files. Verified this pass: `test_graphql_books.py` covers `projects`/`project` (including not-found), `books` with and without a series join, the `search` filter, `book`/`searchBooksByTitle`, and confirms `seriesTitle`/`project` resolve correctly through the eager-loaded relations.

### Mutations (implemented and verified)

`createProject`/`updateProject`/`deleteProject` and `createBook`/`updateBook`/`deleteBook` added — one mutation per existing REST write endpoint, same scoping principle as Lore's Phase 2. Cover image upload/delete stay REST-only (not exposed through `BookCreateInput`/`BookUpdateInput` at all), so there's no second, inconsistent path to that data.

**Field semantics matched to REST exactly, not to Lore's pattern.** Lore's update mutations use an omitted-vs-explicit-null distinction (`"field" in input`) because Lore's REST endpoints support partial updates via `model_fields_set`. Project/Book's REST `PUT` endpoints (`routes/projects.py`, `routes/books.py`) don't — `update_project` and `update_book` are full-replace: `title`/`synopsis`/`dedication`/`asin`/`isbn`/`goodreadsId`/`publishedDate`/`publishToWeb`/`ageRating`/`genres` are _always_ overwritten (even to null/false) on every call, while only `wordCount`/`seriesId`/`seriesNumber` are skip-if-not-provided (REST's own `_apply_optional_book_fields` helper). Checked the actual REST route bodies line by line before writing the mutation resolvers, rather than assuming Lore's pattern generalized — it doesn't. `updateProject`/`updateBook` resolvers replicate this exact hybrid (`input["field"]`/`input.get("field")` for always-overwrite fields, `if input.get("field") is not None` for skip-if-none fields).

**A real, inherited REST gap, not fixed here**: because `seriesId` is skip-if-none, there is no way to _clear_ a book's series through `updateBook` — same limitation REST already has. Noted rather than silently fixed, matching Lore's stance on inherited gaps ("parity, not a redesign pass").

**`wordCount`/`publishToWeb` use SDL-level defaults** (`Int = 0`, `Boolean = false`) on `BookCreateInput` rather than resolver-side null-coalescing — `Book.word_count` is a `NOT NULL` column with a Python-side default that only applies when the attribute is left _unset_; explicitly constructing `Book(word_count=None)` (what REST's own `create_book` does when a caller omits the field, since `BookBase.word_count: int | None = None`) would raise an `IntegrityError` at flush. GraphQL's input-coercion applies SDL defaults before the resolver ever sees the dict, sidestepping the issue entirely rather than replicating a latent crash REST already has.

**`_not_found` generalized**: previously hardcoded `f"Lore {kind} {object_id} not found"`; now takes the full prefix (`_not_found("Lore folder", id)`, `_not_found("Project", id)`) so the same helper works across domains. Existing Lore call sites updated to pass `"Lore folder"`/`"Lore document"` — error text unchanged.

**A second, previously-uncaught behavior found writing the first automated GraphQL mutation tests**: not-found errors on `Project!`/`Book!`/`Boolean!`-returning mutations produce HTTP **400**, not 200 — confirmed live via `curl` (`{"data":null,"errors":[...]}`, status 400). This is standard GraphQL null-propagation (a non-nullable field's resolver error nullifies the entire `data` object, and Ariadne maps a fully-null `data` to 400), and it equally applies to Lore's existing mutations (`updateLoreFolder(...): LoreFolder!`, etc.) — but since Phase 5's retrospective already noted no pytest test had ever exercised a GraphQL mutation, nobody had hit it before. Query-side not-found (`project(id)`/`book(id)`, both nullable) still returns 200 with `data: {field: null}`, matching the behavior Lore's read-only POC already relied on. Test helper updated to accept either status and assert on the `errors` array instead.

Because the `DBSessionExtension` test-isolation fix (found in the read-only pass, above) was already in place, these mutation tests run against the fully isolated in-memory test database directly — unlike Lore's Phase 2, which had no such isolation yet and had to exercise a disposable, clearly-labeled folder against real project data instead.

12 new tests (21 total for this file), full backend suite 281 passed (up from 269), lint/format clean.

### Frontend (implemented and verified)

`frontend/src/js/api/projects.ts` and `books.ts` rewritten in place — same exported function names, signatures, and snake_case `Project`/`Book` return shapes as the REST versions they replace, same as Lore's Phase 3. Every call site (`ProjectsPage.svelte`, `ProjectsModal.svelte`, `BookModal.svelte`, `SeriesModal.svelte`, `SearchPalette.svelte`, `TimespanEditorModal.svelte`, `PlannerPage.svelte`, and the domain-scoped `getProject`/`getProjects` reads in `TimelinePage.svelte`/`NameRegistryPage.svelte`/`LoreEditor.svelte`/`CharacterEditor.svelte`/`ChapterEditor.svelte`) needed zero changes — confirmed by grep across `frontend/src` before touching anything, matching Lore's Phase 3 approach.

`books.ts`'s cover image upload/delete and ePub/Markdown export functions are untouched (still REST, `apiClient`/raw `fetch`), per this phase's scope. `getBooksBySeries` stays a client-side filter over `getBooks()` (never its own REST/GraphQL endpoint), now transparently GraphQL-backed underneath.

**A schema gap found by writing the client, not by re-reading the schema.** `graphql-client.ts` (shared across every GraphQL domain, not Lore-specific — its header comment updated to reflect that) had a real bug that predates this phase: `graphqlRequest()` checked `response.ok` before parsing the response body, so the HTTP 400 that Ariadne returns for a not-found error on any non-nullable mutation field (`Project!`, `Book!`, `Boolean!` — see the mutations subsection above) discarded the real server message ("Book 5 not found") in favor of a generic "GraphQL request failed: HTTP 400". This affected Lore's existing mutations too, silently, since nothing had exercised a not-found path through the frontend client before. Fixed: parse JSON first, check the `errors` array (present and meaningful on both 200 and 400 responses) before falling back to a generic HTTP-status error.

**A second, unrelated type mismatch found the same way**: the frontend's `Project` TypeScript interface (`frontend/src/types/api.types.ts`) claimed `updated_at`/`created_by` fields that don't exist anywhere in the backend — `Project`'s SQLAlchemy model has no `updated_at` column at all, and `created_by` isn't a field on any Project-related schema. REST's untyped `apiClient.get<Project>()` cast never caught this (no object-literal construction to type-check against), but writing `mapProject()` — which does construct a literal — immediately failed to compile. Grepped every frontend call site for `.created_by`/`.updated_at` on a project first: zero hits, confirming this was a latent, harmless mismatch, not something relied upon. Fixed by correcting the `Project` interface to match backend reality (`id`, `title`, `description`, `created_at` only) rather than inventing fake values to satisfy the old, wrong type.

**Verified**: `tsc --noEmit` clean, `eslint` clean on every changed file, full backend suite still 281 passed (frontend changes don't touch the backend, included here for completeness), `trunk check` clean (no new issues) across every file touched this phase. The `/graphql` dev/prod proxy rules (`vite.config.cjs`, `nginx.conf.template`) already existed from Lore's Phase 3 and needed no changes beyond a comment update to stop saying "(Lore)" specifically. Browser-level UI verification (creating/editing/deleting projects and books through the actual Svelte UI) not done here — per standing preference `[[feedback_no_chromium_verification]]`, that's for the user to confirm directly.

### Series (implemented and verified)

Added the full read + mutations + frontend slice in one pass rather than three separate check-ins, since the pattern was by then well-established across Project and Book and Series's REST surface (`routes/series.py`) is simpler than either: `create_series`/`read_series`/`search_series_by_title`/`read_single_series`/`update_series`/`delete_series`, plus cover image upload/delete (stays REST, same reasoning as Book's cover).

**Schema**: `Series` type (`id`, `projectId`, `title`, `description`, `coverImage`, `genres`, `rating`, `createdAt` — no `updatedAt`, the model has no such column). Queries: `seriesList(projectId, search, skip, limit)`, `series(id)`, `searchSeriesByTitle(projectId, query, skip, limit)`. English's singular/plural invariance for "series" meant the `books`/`book` naming convention couldn't carry over directly — REST disambiguates via HTTP path (`GET /series/` vs `GET /series/{id}`), GraphQL needs distinct field names, so the list query is `seriesList` rather than `series` (kept for the singular lookup, matching `project`/`book`'s naming). No `Book.series`/`Series.books` relation fields added — nothing consumes them yet (frontend only ever needs the flat `seriesTitle` scalar already on `Book`, or a project-scoped series list), so not built speculatively.

**Mutations are simpler than Book's.** REST's `update_series` (unlike `update_book`) is a uniform partial update — every field is skip-if-not-provided (`if series.field is not None`), no always-overwrite fields at all. `SeriesUpdateInput` doesn't need Book's "required title, always-clear the rest" hybrid; every resolver check is `if input.get("field") is not None`. `deleteSeries` also doesn't clean up the cover image file on delete — checked `routes/series.py`'s `delete_series` directly and confirmed REST itself doesn't either (unlike `delete_book`, which does), so this is an inherited REST gap matched as-is, not a new one introduced here.

**A real naming collision, caught by an import-time crash, not a lint pass.** `main.py` already imports `routes.series` (the FastAPI router module) as bare `series` in its big `from routes import (...)` block. Adding `from graphql_app.resolvers import series` for the new `Series` `ObjectType` silently shadowed it — Python doesn't error on the redefinition, it just makes whichever import ran last win. The failure surfaced downstream and cryptically: `make_executable_schema()` calling `issubclass(bindable, Enum)` and raising `TypeError: issubclass() arg 1 must be a class`, because `series` inside `main.py` now pointed at the `routes.series` _module_ object, not the `ObjectType` instance, by the time it reached the schema-building call. Fixed by aliasing the import (`from graphql_app.resolvers import series as graphql_series`), the same pattern already used for `mutation as graphql_mutation`/`query as graphql_query` — this collision is exactly why those two are already aliased, a detail that wasn't obviously relevant until a third same-named thing showed up.

**Frontend**: `frontend/src/js/api/series.ts` rewritten in place, same signatures (`getSeries`, `getSeriesById`, `createSeries`, `updateSeries`, `deleteSeries`, `getSeriesByProject`), `uploadSeriesCover` untouched on REST. Same `Project`-class TS type bug found and fixed here too: `Series` wrongly `extends TimestampFields`, claiming an `updated_at` the backend model doesn't have — grepped every call site first (only type-level `Omit<...>` references, no runtime reads), then corrected the interface.

10 new backend tests (`test_graphql_series.py`), full backend suite 291 passed (up from 281), `tsc --noEmit`/`eslint`/`trunk check` all clean.

Frontend done for all three domains (Project, Series, Book).

### MCP (implemented and verified)

Migrated: `list_projects`, `list_books`, `get_book_details` (`handlers/simple.py`), `search_books_by_title`, `search_series_by_title` (`handlers/books.py`), `create_book`, `update_book` (`handlers/write.py`). Stayed on REST, deliberately: `get_book_characters`, `get_character_with_books` — both fundamentally Character-domain tools (return book/character relationship data), and Characters hasn't had its own scoping conversation, same boundary drawn throughout this phase.

Three new mapper functions in `utils.py` (`project_from_graphql`, `series_from_graphql`, `book_from_graphql`), following `lore_document_from_graphql`'s established pattern exactly: map GraphQL's camelCase shape back to REST's snake_case field names, so `filter_fields`/`apply_preview_mode`/caller-supplied `fields` lists (written against REST's names) keep working unchanged.

**A real naming collision, caught by a crash at first call, not a review pass.** `handle_update_book`'s optimistic-concurrency check (`_conflict`) only ever reads `current.get("updated_at")` — building a full `book_from_graphql`-shaped dict for the pre-update GraphQL query response would have been correct but wasteful, so the conflict check was called with a minimal one-key dict (`{"updated_at": current["updatedAt"]}`) instead. Worth noting as a small, deliberate divergence from the "always map through the shared mapper" pattern, not an oversight: the mapper exists to keep REST-shaped consumers (`filter_fields` etc.) working, and this internal check was never one of those consumers.

**GraphQL input made `update_book`'s MCP handler simpler than its REST-era version, not just a transport swap.** REST's `update_book` PUT endpoint required a full replacement body, so the old handler had to explicitly resend `cover_image`/`cover_x`/`cover_y`/`cover_zoom`/`word_count` from the current record on every update, purely to avoid clobbering them (even though REST's own route already treated those as skip-if-not-provided via `_apply_optional_book_fields` — the resend was defensive, not strictly required). `BookUpdateInput` doesn't expose any of those fields at all (cover management stays REST-only; word count is chapter-derived), so the new handler can't resend them even if it wanted to — and doesn't need to, since the resolver never touches them regardless of what's sent. Net result: less code, not just different code.

**A real, already-shipped bug found wiring up `create_book`/`update_book`, not introduced by them.** The `DateTime` scalar (`api/graphql_app/resolvers.py`) had a `serializer` for output but no `value_parser` for input. `publishedDate` was added to `BookCreateInput`/`BookUpdateInput` back in the mutations pass, but nothing had ever actually sent a non-null value through it — the Phase 6 mutation tests never set it, and while the frontend's `books.ts` does send `data.published_date` on every book save, `BookModal.svelte` only sends a non-empty value when the user fills in a published date, which nobody had done yet in practice. MCP's `update_book`/`create_book` were about to become the first _tested_ path to actually exercise it. Verified live via `curl` before writing any handler code: `createBook(input: {publishedDate: "2026-01-15T00:00:00", ...})` crashed with `sqlalchemy.exc.StatementError: (builtins.TypeError) SQLite DateTime type only accepts Python datetime and date objects as input` — the raw JSON string was reaching `db_book.published_date = input["published_date"]` unparsed. Fixed by adding `value_parser=lambda value: datetime.fromisoformat(value)` to the scalar (graphql-core's default `parse_literal` falls back to `parse_value` when no separate `literal_parser` is set, so this covers both variable-passed and inline-literal input). Re-verified the same `curl` call live, added a regression test (`test_create_book_published_date_input` in `test_graphql_books.py`), then confirmed the full 292-test backend suite still passes. This was live on `main` via Phase 6's earlier commits before being caught here — a real, if narrow, latent bug that predates this MCP pass, not something this pass caused.

### Verified

MCP test suite grew from 45 to 52 tests: 3 existing `write.py` book tests (`test_create_book_passes_only_provided_optional_fields`, `test_update_book_merges_unspecified_fields`, `test_update_book_conflict_rejected`) rewritten to mock `graphql_call` instead of `api_call` (they were silently passing against a mock that no longer intercepted anything — `graphql_call` was going out over the real network to the dev API until these were fixed, caught by running the suite immediately after the transport swap rather than assuming the old mocks still applied); 7 new tests cover the previously-untested `list_projects`, `list_books`, `get_book_details` (`test_simple_handlers.py`) and `search_books_by_title`, `search_series_by_title` (new `test_books_handlers.py`). Full MCP suite (52 tests) and full backend suite (292 tests, including the DateTime regression test) both pass. `trunk check` clean across every file touched this pass.

MCP migration done for Project/Series/Book (except the two Character-domain-adjacent tools); REST retirement remains a separate future phase — not started.

### Benchmark: does the unconditional eager-load cost anything measurable?

The earlier scoping decision for `Book.project`/`Book.seriesTitle` (see "Scope for this pass" above) chose to always `selectinload(Book.project)`/`selectinload(Book.series)` on every `books`/`book`/`searchBooksByTitle` query, rather than Lore's selection-set-aware conditional eager-loading — reasoned through qualitatively at the time as "cheap... trivial cost" for a flat, one-hop relation. Asked to actually measure it rather than leave that as an assumption, so `api/scripts/graphql_benchmark.py` gained three new cases (5–7) for Project/Book, run the same way as the original Lore cases: 30 runs each, real dev data (project 1: 6 projects total, 14 books).

| Case                                                       | REST median | REST q/req | GraphQL median | GraphQL q/req | GraphQL/REST |
| ---------------------------------------------------------- | ----------- | ---------- | -------------- | ------------- | ------------ |
| 5. Projects list (`id`, `title` only)                      | 43.1ms      | 1          | 44.0ms         | 1             | 1.02x        |
| 6. Books list (`id`, `title` only — project/series unused) | 44.0ms      | 1          | 47.1ms         | 3             | 1.07x        |
| 7. Books list (full REST-equivalent shape + `seriesTitle`) | 44.5ms      | 1          | 48.5ms–50.0ms  | 3             | 1.09–1.11x   |

Reproduced across two separate 30-run passes; numbers held within about 2ms and 0.02x of each other both times.

**The cost is real and exactly where the design decision said it would be, but small in absolute terms.** REST's single outer-join query does everything in one round trip (1 query, flat). GraphQL's unconditional `selectinload` fires 3 queries regardless of what the query selects — 1 for the books themselves, +1 batched `selectinload` for `project`, +1 for `series` — even in case 6, which asks for neither field. That's the literal shape of the tradeoff called out when the decision was made: "always eager-load both relations... rather than worth the extra code to make conditional." Measured now: 3x the query count, but only ~3–5ms of absolute latency and a 1.07–1.11x ratio — nowhere near Lore's original naive-nesting failure mode (which hit 12 queries and only stayed cheap because of this project's small data size). At project 1's actual scale (14 books), this isn't a problem worth chasing further; the selection-set-aware conditional version Lore uses would eliminate cases 5/6's wasted queries entirely, but isn't worth the extra code for a cost this small — same "measure before optimizing" call already made once, now backed by a number instead of a guess.

**Projects (case 5) show no measurable difference** — no relations to eager-load, REST and GraphQL do the identical single flat query, and the ~1ms gap is noise (smaller than the ~2ms run-to-run variance seen elsewhere).

Command: `docker exec novel-codex-api-1 python scripts/graphql_benchmark.py --project-id 1 --runs 30` (dev container, `IS_DEV` required for `/debug/query-count/*`).

## Phase 7: Character (bite-sized, in progress)

With Project + Series + Book done, the next candidates were Chapters and Characters — both meaningfully bigger than anything migrated so far: both carry embeddings (semantic search), FTS indexing, AI drafting (Chapters), and several join tables (`BookCharacter`, `ChapterCharacter`), meaning mutations need to replicate background-indexing side effects the way Lore's Phase 2 did, not just reassign fields. That's real, new risk this migration hasn't had to handle since Lore. Decision: **Characters before Chapters** (smaller surface, no AI-drafting subprocess to reason about), and split into small, separately-verified bites rather than one large pass — "eat the elephant" one bite at a time, each bite getting its own commit and check-in, same discipline as Phase 6's sub-phases just applied more granularly given the higher risk.

### Bite 1: read-only queries (this bite)

**Schema**: `Character` type — `id`, `projectId`, `name`, `aliases`, `description`, `skipInCharacterFinder`, `isFavourite`, `portraitImage`, `portraitX/Y/Zoom`, `americanSpellingsCount`, `createdAt`, `updatedAt`. Queries: `characters(projectId, skip, limit)`, `character(id)`.

**No `searchCharactersByTitle`.** Checked before assuming one was needed: REST has no `/characters/search` route at all. MCP's `search_characters` tool is misleadingly named — its handler (`mcp-server/novel_codex_mcp/handlers/characters.py`) just calls the plain list endpoint (`GET /characters`) with a `project_id` filter, no title query. Building a search query that REST itself doesn't have would've been scope creep, caught by reading the handler rather than trusting the tool's name.

**`americanSpellingsCount` reuses `count_american_spellings()` directly** (`api/services/spelling.py`), same reuse-not-reimplement pattern as `searchLore`/`Lore.path`. Not a stored column — REST computes it fresh on every read (`routes/characters.py`'s `read_character`/`update_character`), and the GraphQL field resolver does the same. Worth knowing for anyone touching this later: `count_american_spellings()` isn't a pure offline dictionary lookup, it calls a real LanguageTool HTTP service (`languagetool:8010`, confirmed live watching the test suite's request log) — so `test_graphql_characters.py`'s spelling-count test asserts "found something real" (`> 0`) rather than a guessed exact count, since the exact number depends on that external service's matching behavior, not just this code.

**Ordering matches REST exactly**: `characters` resolver replicates `read_characters`'s `ORDER BY is_favourite DESC, name ASC` (favourites first) rather than leaving default ordering, checked against the actual REST route before writing the resolver rather than assumed.

### Verified

6 new tests (`test_graphql_characters.py`): list ordering (favourites first), list without a project filter, single lookup + not-found, `americanSpellingsCount` with a real description and with `None` (REST's `count_american_spellings(None)` returns `0`, matched here). Full backend suite 298 passed (up from 292). `trunk check` clean.

### Bite 2: mutations (implemented and verified)

`createCharacter`/`updateCharacter`/`deleteCharacter`. First mutations outside Lore to trigger embedding/FTS side effects — reused Lore's Phase 2 split exactly rather than reinventing it: `embed_character` (async, calls Ollama) fires via `_fire_and_forget()`/`asyncio.create_task()`, `index_character_fts` (sync, local FTS5) is called inline with no deferral. Both already existed as reusable functions in `services/embeddings.py`/`services/fts_search.py`, written for REST's `BackgroundTasks` call sites — no new indexing code, just a different scheduling mechanism, identical to how Lore's document mutations already work.

**`CharacterCreateInput` deliberately omits `isFavourite`/`portraitX`/`Y`/`Zoom`.** Checked REST's `create_character` route body field-by-field before writing the schema: its request schema (`CharacterCreate`, inherited from `CharacterBase`) technically accepts all four, but the route only ever assigns `name`/`aliases`/`description`/`skipInCharacterFinder` to the new row — REST silently discards the rest, always falling back to the model's defaults (`is_favourite=False`, `portrait_x=50.0`, `portrait_y=20.0`, `portrait_zoom=1.0`). Matched by leaving those fields out of the input type entirely rather than accepting-and-discarding them the way REST does — a client asking "did my `isFavourite: true` take effect?" gets a clear "that field doesn't exist" from GraphQL's schema instead of REST's silent no-op.

**`updateCharacter` has REST's exact split**: `name`/`aliases`/`description`/`skipInCharacterFinder`/`isFavourite` always overwritten (even to null/false, SDL defaults `Boolean = false` on the two booleans so an omitted value still resolves the same way REST's Pydantic-default-then-always-assign does); `portraitX`/`Y`/`Zoom` only applied when explicitly non-null, checked against the actual route body rather than assumed to match Book's pattern.

**Portrait file cleanup on delete: a small, deliberate duplication, not an oversight.** REST's `delete_character` cleans up the portrait image file via `_delete_portrait_file()` (`routes/characters.py`) before deleting the row — unlike `delete_series`, which doesn't clean up its cover image at all (an inherited gap matched as-is in the Series mutations). Since `_delete_portrait_file` is underscore-prefixed (module-private by convention) and only 4 lines, `resolve_delete_character` duplicates it locally as `_delete_character_portrait_file` rather than importing a private name across modules — a different call than Book's `delete_old_cover_image` (already public, already shared, actually worth reusing). Small enough that the duplication costs less than breaking another module's privacy signal.

**`disable_embeddings`'s test-isolation fixture (`conftest.py`) needed updating**, same class of gap Phase 6's read-only pass found for GraphQL's DB session: the fixture patched `embed_character`/`delete_character_embedding` on `routes.characters` and the canonical `services.embeddings` module, but had no reason to know about `graphql_app.resolvers`' own bindings of those same names until this bite created them. Added both patches before writing any mutation test — caught by re-reading the fixture's own docstring ("disable it everywhere," not "everywhere a test happens to reach today") rather than by a test actually firing a real Ollama call first.

12 tests total in `test_graphql_characters.py` (6 read-only + 6 new mutation tests: create, always-overwrite semantics, portrait skip-if-none, not-found for update/delete, delete). Full backend suite 304 passed (up from 298). `trunk check` clean.

### Bite 3: frontend (implemented and verified)

`frontend/src/js/api/characters.ts` rewritten in place — same exported function names, signatures, and snake_case `Character` shape as the REST version it replaces, so its four call sites (`PlannerPage.svelte`, `CharacterEditor.svelte`, `CharacterCard.svelte`, `AddCharacterToBookModal.svelte`) needed zero changes, confirmed by grep before touching anything, same as every prior frontend bite.

Unlike `Project`/`Series`, the `Character` TS interface needed no fix — checked before assuming it would (Project and Series both had a latent `extends TimestampFields` bug caught in Phase 6): the backend's `Character` model genuinely has both `created_at` and `updated_at` columns, so the interface was already correct.

`createCharacter`'s payload construction confirmed something already decided at the schema level: `CharacterEditor.svelte` sends `is_favourite`/`portrait_x/y/zoom` on every save call, including create — REST already silently discarded these on create, and the frontend client now simply doesn't forward them to `CharacterCreateInput` at all (which doesn't have the fields), rather than sending values the mutation has nowhere to put. No frontend change needed to stop sending them; they're just no longer read out of `data` on the create path.

Portrait upload/delete untouched (still REST/`apiClient`), same reasoning as Book's cover image.

**Verified**: `tsc --noEmit` clean, `eslint` clean, `trunk check` clean.

### Bite 4: MCP (implemented and verified)

Migrated `get_character_details`, `search_characters` (really the list endpoint, per Bite 1), `create_character`, `update_character`. Not this pass, unchanged: `find_characters_in_text`, `semantic_search_characters`, `fts_search_characters`, `hybrid_search_characters`, `create_characters_batch`, spelling tools — vector/FTS-infrastructure tools, a transport question orthogonal to REST-vs-GraphQL, same as Lore's `searchLore` staying a thin wrapper over reused REST scoring logic.

`get_characters_batch` was also left unchanged here (grouped with the above as "a batch-shaped tool"), but that framing turned out to be wrong — unlike the vector/FTS tools, it had a real N+1 problem (see "A related finding worth tracking as a follow-on" above), the exact one `loreDocumentsByIds` already fixed for lore documents at a different boundary. Fixed 2026-08-08 with a matching `charactersByIds` query, once the live access logs made the N individual round trips visible.

**`americanSpellingsCount` is selected in exactly one place, deliberately.** `character_from_graphql` (`utils.py`) always includes the key (matching REST's `CharacterResponse.american_spellings_count: int | None = None`, always present, just null when not computed) — but the GraphQL _query strings_ control whether the field resolver (which calls a real LanguageTool HTTP service, per Bite 1's finding) ever actually runs. `search_characters`/`get_character_details` don't select it at all, matching REST's `read_characters`/`read_character` exactly (neither ever computes it). `create_character`/`update_character` do select it, matching REST's create/update routes, which do — and `update_character`'s tool description explicitly promises the field. Selecting it in the list query would have silently made every `search_characters` call N LanguageTool round-trips slower for zero REST-parity benefit; checked each REST route individually rather than assuming a uniform field set across all four tools.

**`update_character` is the one place this migration required extra care to avoid a silent regression**, not just a transport swap. `update_character`'s MCP tool only exposes `name`/`aliases`/`description`/`expected_updated_at` as arguments — `skipInCharacterFinder`/`isFavourite` aren't parameters at all. REST's old handler always resent `current.get("skip_in_character_finder", False)`/`current.get("is_favourite", False)` to _preserve_ them (REST's route always overwrites these fields, so omitting them from the PUT body isn't an option). GraphQL's `updateCharacter` resolver has the identical always-overwrite semantics, with `CharacterUpdateInput`'s `Boolean = false` SDL default filling in when a field is omitted — so naively dropping `skipInCharacterFinder`/`isFavourite` from the mutation input (the simplification that worked cleanly for Book's `wordCount`/cover fields in Phase 6) would have silently reset both to `false` on _every_ `update_character` call. Caught by checking the resolver's exact field-by-field semantics before writing the handler, not by a failing test: `portraitX`/`Y`/`Zoom` genuinely can be dropped (skip-if-none, not exposed as arguments either), but `skipInCharacterFinder`/`isFavourite` must be explicitly re-sent from the current-state query. Test coverage added specifically for this (`test_update_character_merges_unspecified_fields` asserts both stay `True` after an update that only touches `description`).

**`create_character`'s optional book-linking stays REST**, unaffected by the transport swap — `BookCharacter` is a relationship table, deliberately out of scope throughout this migration (see the Phase 6 deferral list and Bite 1's "later" note). The handler is now a genuine hybrid: GraphQL for character creation, REST for the follow-up link POST, same function.

**Test suite**: 2 existing `write.py` character tests rewritten to mock `graphql_call` (same "tests had gone stale, caught by running the suite" pattern as Phase 6's MCP bite); 1 new test (`test_update_character_conflict_rejected` — didn't exist before, a real coverage gap); 5 new tests in a new `test_characters_handlers.py` (search summary/full-field modes, get-details not-found/mapping/field-filter — `search_characters`/`get_character_details` had zero test coverage before this bite, same gap Book's MCP bite found and fixed for its own tools).

MCP suite: 52 → 58 passed. Backend suite: 304 passed (unchanged — this bite is MCP-only). `trunk check` clean (one formatting autofix applied to `characters.py`/a test file, both reformatted and re-verified).

**Phase 7 (Character) complete**: all 4 bites done — read-only queries, mutations, frontend, MCP. `BookCharacter`/`ChapterCharacter` relationship tools remain deliberately on REST, better tackled once Chapters exists too rather than half-migrated now.

## Phase 8: Act (implemented and verified)

Picked deliberately as "the tiny part" before tackling Chapters proper: `Act` (`routes/acts.py`) organizes chapters within a book into acts/sections, but is small and flat — no embeddings, no FTS, no file uploads, and (confirmed by grepping `tools.py` before starting) **no MCP tool surface at all**. Acts are a frontend-only concept. That combination meant this domain didn't need Character's multi-bite treatment — schema, resolvers, mutations, and frontend all landed in one pass.

**Schema**: `Act` type (`id`, `bookId`, `title`, `sequence`, `startsAtChapter`, `description`, `createdAt`, `updatedAt`). Queries: `acts(bookId, skip, limit)`, `act(id)`. Mutations: `createAct`/`updateAct`/`deleteAct`. `updateAct` is a uniform skip-if-none partial update, same shape as `updateSeries` — checked `routes/acts.py`'s `update_act` first rather than assuming.

**No `Act` `ObjectType()` binding needed.** Every other type so far (`Project`, `Series`, `Book`, `Character`) got one, but Act has zero custom field resolvers — no relations exposed (`Act.book` isn't on the type, same "nothing consumes it yet" reasoning as `Book.series`/`Series.books` in Phase 6), so `convert_names_case`'s default snake_case-to-camelCase attribute resolution covers every field without one. Skipped rather than added for consistency with the other types — an empty `ObjectType()` binding would be inert code with nothing to register on it.

**`createAct` replicates REST's explicit book-existence check** (`_not_found("Book", ...)`) rather than letting a missing `book_id` surface as a raw FK-constraint error — matches `create_act`'s own `HTTPException(404, "Book not found")` behavior exactly.

**Frontend**: `frontend/src/js/api/acts.ts` rewritten in place, same signatures; `PlannerPage.svelte` (its only caller) needed no changes.

**Verified**: 10 new backend tests (`test_graphql_acts.py`) — list ordering, list without a book filter, single lookup + not-found, create + book-not-found, update skip-if-none, delete + not-found. Full backend suite 314 passed (up from 304). `tsc --noEmit`/`eslint`/`trunk check` all clean.

## Phase 9: Chapter (bite-sized, in progress)

The last big domain. `routes/chapters.py` is the largest REST surface migrated so far — not because the `Chapter` model is complex (it's actually flatter than `Book`/`Character`: `sequence`, `book_id`, `title`, `content`, `word_count`, timestamps), but because chapter writes carry real cross-entity side effects: every create/update/delete recomputes the owning book's total `word_count` (`update_book_word_count`), and changing a chapter's `sequence` triggers a full reorder of every other chapter in the book (`reorder_chapter_sequence`) — logic Character and Book's own mutations never had to replicate. Split into bites again, same reasoning as Character: the mutations bite carries real risk, worth its own careful pass rather than bundling with the read-only schema work.

### Bite 1: read-only queries (this bite)

**Schema**: `Chapter` type — `id`, `bookId`, `sequence`, `title`, `content`, `contentPreview`, `wordCount`, `americanSpellingsCount`, `createdAt`, `updatedAt`. One type carrying both `content` and `contentPreview` (a client selects what it needs), rather than REST's two separate response shapes (`ChapterResponse` for the single-item GET, `ChapterListResponse` for the list) — same pattern `LoreDocument` already established in Lore's Phase 1. Queries: `chapters(bookId, search, skip, limit)`, `chapter(id)`, `searchChaptersByTitle(query, projectId, bookId, skip, limit)`.

**`content_search` (a parameter on REST's list endpoint) isn't replicated.** Grepped the frontend and MCP server first: zero references anywhere. It's REST-only dead surface as far as any real consumer is concerned — building a GraphQL equivalent for a parameter nothing calls would have been speculative, not migration.

**`searchChaptersByTitle`'s `bookId`/`projectId` filters are independent, not `if/elif`** — checked `search_chapters_by_title` (`routes/chapters.py`) line by line: it's two separate `if` statements, so both filters apply together if both arguments are given (redundant in practice since a book implies its project, but matched exactly rather than assumed to collapse into a cleaner `elif`).

**`americanSpellingsCount` reuses `count_american_spellings()` directly**, same pattern as Character's Bite 1 — not selected by `chapters`/`searchChaptersByTitle` at the SDL level would have been the REST-parity choice (REST's list/search endpoints never compute it either), but since this bite only defines the schema and doesn't yet build the frontend/MCP query strings that decide what to select, that call is deferred to Bites 3/4, matching whichever REST behavior each concrete caller replaces.

**Verified**: 8 new tests (`test_graphql_chapters.py`) — list ordering, search filter, `content` vs `contentPreview` (present and absent), not-found, `americanSpellingsCount`, `searchChaptersByTitle` both book-scoped and project-scoped. Full backend suite 322 passed (up from 314). `trunk check` clean (one formatting autofix, re-verified).

### Bite 2: mutations (implemented and verified)

`createChapter`/`updateChapter`/`deleteChapter`. `update_book_word_count` and `reorder_chapter_sequence` (both real, non-trivial logic — an aggregate query and conditional shift math) are imported directly from `routes/chapters.py` rather than reimplemented, same reuse precedent as `delete_old_cover_image`/`build_folder_path` — unlike Character's tiny 4-line `_delete_portrait_file`, which was cheaper to duplicate than import. Both functions commit their own changes, so the resolvers match REST's exact two-commit sequence (chapter first, then the book's recomputed `word_count`) rather than trying to fold everything into one transaction.

**Reorder happens before the sequence field is overwritten**, matching REST's `update_chapter` ordering exactly: `reorder_chapter_sequence` is called using `chapter_obj.sequence`'s pre-update value, and only afterward does `chapter_obj.sequence = new_sequence` run. Getting this backwards would have reordered relative to the _new_ position instead of the old one, silently corrupting every other chapter's sequence in the book. Checked the REST route's line order specifically for this before writing the resolver.

**`ChapterUpdateInput` is a uniform skip-if-none partial update** — REST's `update_chapter` has no always-overwrite fields (unlike `update_book`'s hybrid), so this matches `Series`/`Act`'s shape, not `Book`'s.

**`smarten_quotes()` reused directly** (`utils/smart_quotes.py`) on both create and update, exactly where REST applies it — not reimplemented, not skipped.

**`wordCount` uses the same `Int = 0` SDL-default protection** `Book.wordCount` needed in Phase 6 — `Chapter.word_count` is a `NOT NULL` column with a Python-side default that only fires when the attribute is left unset; an explicit `None` (what an omitted GraphQL argument with no default would coerce to) would crash SQLAlchemy at flush, same failure mode already found and fixed once.

**Verified**: 8 new mutation tests (16 total in `test_graphql_chapters.py`) — word-count cascade on create/update/delete (checked against the actual recomputed book total, not just that _a_ recompute happened), the `Int = 0` default, `smarten_quotes()` actually transforming content, sequence reorder shifting the _other_ two chapters correctly (not just the one being moved), not-found on update/delete. One test-writing mistake caught immediately by the test itself: initially asserted a direct ORM-inserted chapter's `word_count` would already be reflected in the book's total — wrong, since the cascade is mutation-resolver logic, not a DB trigger; fixed by setting the book's `word_count` directly in that test's setup to simulate the state a real `createChapter` call would have left, rather than asserting on behavior the test wasn't actually exercising. Full backend suite 330 passed (up from 322). `trunk check` clean (one formatting autofix, re-verified). `disable_embeddings` fixture (`conftest.py`) updated for the new `embed_chapter`/`delete_chapter_embedding` bindings on `graphql_app.resolvers`, same gap pattern Character's Bite 2 already found and fixed for its own embedding functions.

### Bite 3: frontend (implemented and verified)

`frontend/src/js/api/chapters.ts` rewritten in place — same exported function names, signatures, and snake_case shapes. `searchChapterContent` untouched (still REST). `getChaptersByAct` removed entirely rather than kept: a fresh grep confirmed it (still) had zero callers anywhere, and it was the only reader of the `act`/`content_hash` fields flagged as a removal candidate when Bite 1 scoped this out — with the function gone, so was the reason to keep faking those fields.

**Two real type mismatches fixed, found by constructing the mapper's object literal** (same discovery mechanism as every prior instance of this in the migration): `ChapterSummary` claimed `act: number | null` and `content_hash: string | null`, neither present anywhere in the backend schema — removed, along with the now-dead `getChaptersByAct`. `Chapter.content` was typed as `string` (non-nullable) despite the backend column being nullable and `ChapterEditor.svelte` already defensively coding `chapter.content || ""` — fixed to `string | null`. That second fix had one real downstream consequence: `PlannerPage.svelte`'s import-conflict-detection flow called `computeHash(fullChapter.content)` with no guard, which only ever "worked" because the REST client's untyped cast hid the possibility of `null` from the compiler. Fixed with the same `|| ""` guard `ChapterEditor.svelte` already uses, rather than loosening `computeHash`'s own signature — a one-line fix a stricter, honest type surfaced immediately as a compile error, not a fresh bug introduced by the type change.

**List vs. single-item field selection differs on purpose**, same pattern already established for Lore's frontend client: `getChapters` (list) requests `contentPreview`, `getChapter`/mutations (single-item) request full `content` — matching REST's own `ChapterListResponse`/`ChapterResponse` split exactly, not a redesign.

**`renumberChapters()`'s two-phase temp-sequence dance worked unmodified** against the new GraphQL-backed `updateChapter` — the real end-to-end test that Bite 2's sequence-reorder replication was correct, since this function specifically exists to route _around_ the backend's auto-reordering by staging every chapter through temporary high sequence numbers first.

**Verified**: `tsc --noEmit` clean, `eslint` clean on `chapters.ts`/`api.types.ts` (the 11 pre-existing `PlannerPage.svelte` lint errors were confirmed unrelated — identical count with this session's one-line change stashed out), `trunk check` clean, backend suite still 330 passed (unaffected, frontend-only bite).

### Bite 4: MCP (implemented and verified)

Migrated `list_chapters`, `get_chapter_content`, `search_chapters_by_title`, `create_chapter`, `update_chapter_content`. Unchanged: `search_chapter_content` (regex/literal cross-chapter search), `find_pronoun_mismatches`, `get_chapters_batch`, spelling tools, `semantic_search_chapters`/`fts_search_chapters`/`hybrid_search_chapters` — vector/FTS/complex-text-processing infrastructure, same reasoning as Character's equivalents.

**`get_chapter_content`'s `include_content=false` fetches full content anyway, then nulls it client-side** — matches REST's `read_chapter` exactly (it always loads the full ORM row, then does `chapter.content = None` in Python before returning when the flag is false). Not a new inefficiency introduced by the migration, just the same REST-established behavior carried over faithfully rather than "optimized" into a leaner GraphQL query that would have behaved differently.

**`create_chapter`'s internal sequence-lookup swapped from a REST book-scoped-chapters call to the same `chapters(bookId)` GraphQL query `list_chapters` already uses** — this tool computes the next sequence number itself (`max(existing sequences) + 1`) when the caller doesn't supply one, previously by calling `/books/{id}/chapters` (a different REST route, in `routes/books.py`, than the one this tool otherwise migrates). Since Bite 1 already built a GraphQL query that does the identical job, reusing it here was more consistent than leaving one isolated REST call behind inside an otherwise-fully-migrated handler.

**`update_chapter_content` only needs `updatedAt` from its pre-write lookup** — REST's version fetched the whole chapter (via `include_content=False`) purely to read `updated_at` for the optimistic-concurrency check; nothing else about the fetched object was ever used. The GraphQL version queries just that one field, a small simplification the switch made natural to notice, not something REST's shape had ever forced into the open.

**Test suite**: 4 existing `write.py` chapter tests rewritten to mock `graphql_call` instead of `api_call` (same "went stale, caught by running the suite" pattern as every prior MCP bite); 5 new tests for the previously-uncovered `list_chapters`/`get_chapter_content` (`test_simple_handlers.py`) and `search_chapters_by_title` (`test_books_handlers.py`).

MCP suite: 58 → 63 passed. Backend suite: unaffected, still 330 passed. `trunk check` clean (one formatting autofix, re-verified).

**Phase 9 (Chapter) complete**: all 4 bites done — read-only queries, mutations (word-count cascade + sequence reorder, the real risk), frontend, MCP.

### Later (not scoped)

- `set_chapter_temporal_marker` — timeline-adjacent, its own scoping conversation.

## Phase 10: Book/Chapter Character relationships (complete)

The last deferred item from every prior phase — `BookCharacter` and `ChapterCharacter`, the join tables connecting Character to Book and Chapter respectively. Left until both Character and Chapter existed as GraphQL domains, since these relationships touch two domains at once.

### A real dead-code finding, changing the actual scope

Before writing any schema, checked what actually calls the REST surface for both relationships — and `routes/book_characters.py` (the generic `/book-characters/*` router: full CRUD, `/by-ids/{book_id}/{character_id}` variants, everything) turned out to have **zero real callers anywhere**, frontend or MCP. `frontend/src/js/api/index.ts` defines a `bookCharactersAPI` wrapper around it, but nothing imports or calls that wrapper — confirmed by grep, not assumed from the wrapper's mere existence. It even has a live bug: `create_book_character`'s route body reads `book_character.book_id`, a field that doesn't exist on `BookCharacterCreate`'s own schema (`role`/`notes`/`character_id` only) — would raise `AttributeError` if anything ever actually called it, which nothing does. The real, live `BookCharacter` surface is entirely routed through `routes/books.py`'s book-scoped endpoints instead (`/books/{id}/characters*`), which frontend and MCP both actually use.

This changed the scope for the better: no GraphQL equivalent needed for the generic router at all (nothing to migrate, since nothing calls it), and it's now a flagged candidate for the REST-retirement pass — genuinely dead code, not just superseded. `get_batch_book_characters` (`POST /books/characters/batch`) turned out the same way: defined in `index.ts`, called nowhere.

`ChapterCharacter`'s generic router (`routes/chapter_characters.py`) is a mix — `create`, `batch`, and `delete-by-ids` are real, live consumers (`chapterCharactersAPI.create`/`.getBatch`/`.delete` in `PlannerPage.svelte`/`CharacterFinderModal.svelte`, plus MCP's `get_chapter_characters` tool for the list-by-`chapter_id` path); the single-item GET/PUT/DELETE-by-id and generic list-by-`character_id` paths are not. Migrated only the real subset.

### Schema and resolvers (implemented and verified)

`BookCharacter` (`id`, `bookId`, `characterId`, `role`, `notes`, `createdAt`) and `ChapterCharacter` (`id`, `chapterId`, `characterId`, `notes`, `createdAt`) — flat rows, no nested `book`/`chapter`/`character` relation fields, matching the "nothing consumes nested shapes yet" reasoning already applied to `Book.series`/`Series.books` in Phase 6. No `ObjectType()` bindings needed, same as `Act` in Phase 8 — neither type has a custom field resolver.

Queries: `bookCharacters(bookId)`, `chapterCharacters(chapterId)`, `chapterCharactersBatch(chapterIds)` (no `bookCharactersBatch` — nothing calls REST's equivalent either, per the dead-code finding above).

Mutations: `addCharacterToBook`/`updateBookCharacterRole`/`removeCharacterFromBook`, `addCharacterToChapter`/`removeCharacterFromChapter`. `addCharacterToBook`/`addCharacterToChapter` replicate REST's existence checks (book/chapter and character must both exist) and duplicate-association check exactly, including REST's literal error text ("This character is already associated with this book/chapter") rather than a generic message.

**`updateBookCharacterRole` is full-replace, not skip-if-none** — checked `routes/books.py`'s `update_book_character` body directly rather than assuming: it always overwrites both `role` and `notes` unconditionally. This has a real, pre-existing behavioral consequence carried over faithfully: `booksAPI.updateCharacterRole` (frontend) only ever sends `role`, never `notes` — meaning every real "change this character's role" call already silently clears any existing notes on that relationship, before this migration and after it. Not a bug introduced here, and not fixed here — matched, per this whole migration's "parity, not a redesign pass" stance.

**Error messages match REST's literal text**, not the `_not_found()` helper's `"{kind} {id} not found"` format — `routes/books.py`/`routes/chapter_characters.py` identify these relationships by their `book_id`/`character_id` (or `chapter_id`/`character_id`) pair, not a relationship id a caller would ever see, so `"Book-character relationship not found"` is the honest match, not a reformatted version of it.

**Verified**: 15 new tests (`test_graphql_character_relationships.py`) — list queries for both relationship types, the batch query, add/update/remove for both, duplicate-association rejection, not-found on every mutation, and the full-replace-clears-notes behavior specifically. Full backend suite 345 passed (up from 330). `trunk check` clean (one formatting autofix, re-verified).

### Frontend + MCP (implemented and verified)

**Frontend**: `booksAPI`'s relationship methods (`getBookCharacters`, `addCharacterToBook`, `removeCharacterFromBook`, `updateCharacterRole`, inline in `index.ts`) and `chapterCharactersAPI.create`/`.getBatch`/`.delete` (`chapter-characters.ts`) rewritten to call GraphQL. `bookCharactersAPI` (the dead generic wrapper), `getBatchBookCharacters`, and `chapterCharactersAPI.getAll`/`.getByChapter`/`.getByCharacter` (confirmed unused, same as the backend-pass finding) left untouched on REST — no reason to migrate code nothing calls.

Two more of the same latent TS-type mismatch already seen repeatedly this migration: `ChapterCharacter` wrongly `extends TimestampFields` (no `updated_at` in the backend), and `BookCharacterRelationship` was missing `id`/`notes`/`created_at` entirely while declaring `role: string` non-nullable when the backend column allows null. Both fixed the same way as every prior instance — found by constructing the mapper's literal, confirmed safe by checking real call sites first.

`chapterCharactersAPI.create`/`.getBatch` previously wrapped their REST calls in try/catch blocks treating a 404 as "no associations yet, return empty" — a defensive pattern that made sense for REST (an endpoint that might not exist yet during setup) but not for GraphQL (`/graphql` is always mounted; "no results" is just an empty array, not an error). Dropped rather than ported: `graphqlRequest` errors now propagate with the real server message intact instead of a generic fallback.

**MCP**: `get_book_characters` (now the real `bookCharacters` query, not the dead router) and `get_chapter_characters` migrated in `handlers/simple.py`, with `book_character_from_graphql`/`chapter_character_from_graphql` mappers added to `utils.py`. No MCP tool exists for adding/updating/removing these relationships at all — both are read-only on the MCP side, so there was no mutation surface to migrate here. 2 existing tests rewritten to mock `graphql_call`; no new tests needed since both tools already had coverage (unlike Book/Character's initial gaps).

MCP suite: unaffected, still 63 passed (2 rewritten, not added). Backend suite: unaffected, still 345 passed. `tsc`/`eslint`/`trunk check` all clean.

**Phase 10 complete.** This closes out the full top-down migration: Project → Series → Book → Character → Act → Chapter → their relationship tables, all fully on GraphQL for queries, mutations, frontend, and MCP (except the deliberately-REST-permanent surfaces: cover/portrait image uploads, ePub/Markdown export, regex/pronoun/content search, spelling tools, vector/FTS/hybrid search, and batch-shaped tools with no GraphQL equivalent built). REST retirement — auditing and removing what now has zero remaining callers across everything migrated, mirroring Lore's Phase 5 — is the one remaining piece, not started.

## Phase 11: REST retirement (complete)

Mirrors Lore's own Phase 5 — audit every REST endpoint across the domains just migrated (Project, Series, Book, Character, Act, Chapter, `BookCharacter`, `ChapterCharacter`) and remove what genuinely has zero remaining callers, while leaving alone anything still reachable from frontend or MCP.

### Audit method

Read every `@router.<verb>(...)` in `projects.py`, `series.py`, `books.py`, `characters.py`, `acts.py`, `chapters.py`, `book_characters.py`, `chapter_characters.py`, then grepped every `apiClient.*` call site in `frontend/src/js/api/*.ts` (including `.svelte` consumers of those wrappers) and every `api_call(...)` in `mcp-server/novel_codex_mcp/handlers/*.py` for a matching path. 74 endpoints total; 53 dead, 17 deliberately REST-permanent by design (file uploads, exports, regex/pronoun/content search, spelling tools, batch reads), and — the part a naive "grep frontend only" pass would have missed — **4 endpoints alive purely through MCP**, with no frontend caller at all:

- `GET /projects/` — `mcp-server/.../handlers/name_registry.py` calls it directly for `check_name_availability`/`search_name_registry`, unrelated to the `list_projects` tool (which is fully GraphQL).
- `GET /characters/{character_id}` — `handlers/batch.py`'s `get_characters_batch` tool.
- `POST /characters/batch` — `handlers/write.py`'s `create_characters_batch` tool.
- `POST /books/{book_id}/characters` — `handlers/write.py`'s `create_character` tool, optional book-link sub-call.

Also alive purely through MCP with a now-dead frontend wrapper on top: `GET /characters/{character_id}/with-books` (MCP's `get_character_with_books` tool calls it; the frontend's own `projectsAPI.getWithBooks` wrapper — misnamed, it actually calls the characters endpoint — had zero callers and was deleted, the route itself stayed).

This is why the audit was done as a standalone pass with an Explore agent rather than assumed from the frontend migration work alone: several of this migration's own prior phases explicitly deferred to "no reason to migrate code nothing calls," and that same reasoning cuts the other way here — a REST endpoint frontend doesn't need isn't necessarily dead, if MCP still needs it.

### What was removed

**Whole files deleted** (all endpoints dead): `routes/acts.py` (+ `tests/test_acts.py`), `routes/chapter_characters.py` (no test file existed), `routes/book_characters.py` (+ `tests/test_book_characters.py` — the live-bug find from Phase 10 stays retired: `create_book_character`'s `book_character.book_id` reference to a nonexistent schema field is now simply gone, not patched). `tests/test_series.py` also deleted outright — every test in it targeted a since-removed endpoint, and `test_graphql_series.py` already covers the same ground.

**Partial retirement** (endpoint-by-endpoint, keeping the still-alive subset):

| File            | Removed                                                                                                                                                 | Kept                                                                                                           |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `projects.py`   | create, read-one, update, delete                                                                                                                        | list (MCP `name_registry`)                                                                                     |
| `series.py`     | create, list, search, read-one, update, delete, delete-cover-image                                                                                      | upload-cover-image                                                                                             |
| `books.py`      | create, list, search, read-one, with-characters, characters-batch, plain characters/chapters list, update/delete-character-relationship, update, delete | export-epub, export-markdown, add-character-to-book (MCP), upload/delete-cover-image                           |
| `characters.py` | create, list, `/{id}/books`, update, delete                                                                                                             | batch-create (MCP), read-one (MCP), with-books (MCP), spelling-check, convert-spelling, portrait upload/delete |
| `chapters.py`   | create, list, search, read-one, update, update-content, delete, legacy `/search`                                                                        | search-content, pronoun-check, batch, spelling-check, convert-spelling                                         |

`DELETE /series/{id}/cover-image` was a genuine surprise: asymmetric with Book's cover-delete (which has a frontend wrapper), Series never had one at all — confirmed via `SeriesModal.svelte` and `series.ts`, not just assumed from the naming gap. Removed; nothing in the UI could have reached it.

### Test-file surgery beyond simple deletion

Several test files mixed coverage of dead and alive endpoints, or used a dead endpoint purely as setup scaffolding for testing something else:

- `test_books.py` trimmed from 26 functions to the 4 that actually exercise the still-alive `add_character_to_book` (the other 22 duplicated coverage already present in `test_graphql_books.py`/`test_graphql_character_relationships.py`/`test_graphql_chapters.py`).
- `test_characters.py` / `test_chapters.py` similarly trimmed to just the REST-permanent spelling/batch/with-books surface, with their remaining setup rewritten from `client.post(...)` to direct ORM construction (`Character(...)`/`Chapter(...)` + `db_session.add`/`commit`) — the same pattern the codebase had already established for Lore's own retired endpoints (see `test_project_export.py`'s pre-existing comment on this).
- `test_project_export.py` and `test_character_finder.py` both built their fixture data via the now-dead `POST /projects/`, `/books/`, `/chapters/`, `/characters/` endpoints purely as setup, unrelated to what either file actually tests (Markdown export, character-finder detection). Rewrote both to construct ORM objects directly instead of adding back-compat shims for endpoints nothing else needs.
- `test_chapters.py`'s `test_word_count_aggregation` used to fetch the book via `GET /books/{id}` just to read `word_count` back — switched to `db_session.refresh(sample_book)`.
- `tests/conftest.py`'s `disable_embeddings` fixture patched `routes.characters.delete_character_embedding` and `routes.chapters.delete_chapter_embedding` — both names only existed because the now-removed `delete_character`/`delete_chapter` REST handlers imported them. Removed those two `monkeypatch.setattr` lines; GraphQL's own `deleteCharacter`/`deleteChapter` mutations already get patched separately via `graphql_app.resolvers`, so isolation coverage didn't shrink, just the redundant REST-side patch.

### Frontend cleanup

Dead wrappers with zero callers, deleted outright rather than left as unreachable code: `booksAPI.getWithCharacters`, `booksAPI.getBatchBookCharacters`, the entire `bookCharactersAPI` object (`index.ts`), `projectsAPI.getWithBooks` (`index.ts` — the misnamed with-books wrapper mentioned above), and `chapterCharactersAPI.getAll`/`.getByChapter`/`.getByCharacter` (`chapter-characters.ts`, already flagged unused back in Phase 10's own frontend pass but left in place until this retirement sweep).

### Verification

Backend suite went 345 → 265 passed across the whole phase (52 tests removed for genuinely dead REST paths, 26 net removed after accounting for the trimmed-not-deleted files) — no failures at any step, checked after every single file's edit rather than batched at the end. MCP suite unaffected: still 63 passed (nothing in `mcp-server/` touches a retired endpoint). `trunk check` clean on every touched file (a few pure import-order autofixes on unrelated Lore route files picked up incidentally from a directory-wide check, not functional changes).

**This closes out the full REST-to-GraphQL migration.** Every domain — Lore (Phases 1-5) and Project/Series/Book/Character/Act/Chapter/relationships (Phases 6-11) — is now on GraphQL for queries, mutations, frontend, and MCP, with only the deliberately-permanent REST surfaces remaining: file uploads (covers, portraits), binary exports (ePub, Markdown, Hugo), regex/pronoun/content search, spelling tools, vector/FTS/hybrid search, name registry, temporal markers/timeline, tags, and history — none of which had a clear GraphQL benefit at any point in this migration, and none of which were ever in scope.

## Query joins: `Chapter.historyCount` (implemented and verified)

A post-migration follow-up, not its own phase: a discussion of where GraphQL's field-selection model could still collapse separate REST round trips into one query. `PlannerPage.svelte` called REST's `POST /chapter-history/batch-counts` separately, after every single chapter list refresh (create, update, delete, reorder, restore-from-history, import — ~10 call sites), purely to populate a `historyCounts: Map<number, number>` used for a per-chapter badge. That's a textbook case for a join: fold the count directly onto the `Chapter` type so it rides along with the `chapters(bookId)` fetch that already happens at every one of those points, instead of a second network round trip each time.

### A related idea that turned out not to apply

The same conversation raised the Lore folder tree as a possible second example — could `LoreFolder` expose a cheap `hasChildren`/count field instead of eagerly fetching subfolders just to know whether to show an expand icon? Checked before building anything: `FolderItem.svelte` already receives a flat `allFolders` array for the whole project (fetched once), and derives `hasChildren` client-side by filtering on `parent_folder_id` — no per-folder query happens today, so there was no N+1 to fix. (`LoreFolder.documentCount: Int!` already exists for the equivalent document-side case, for what it's worth — the pattern is established in this schema, just not needed here.) Also considered and set aside: `tags.ts`'s `getBatchChapterTags`/`getBatchCharacterTags` follow the exact same shape as the history-count call, but grep showed zero UI callers for either — `TagInput.svelte` only uses the singular per-entity `getChapterTags`/`getCharacterTags`. Building a GraphQL `tags` field for Chapter/Character now would have been speculative schema for a feature that doesn't exist in the UI, which this migration has consistently avoided (no schema without a real caller behind it, going back to Phase 1's scope decisions).

### Implementation

`Chapter.historyCount: Int!` added to the schema. The naive implementation — a `@chapter.field("historyCount")` resolver doing one `COUNT` query per chapter object — would have reintroduced exactly the N+1 problem this was meant to fix, since Ariadne calls field resolvers once per object in a result set, not once per list. Instead, matching the "SQLAlchemy eager loading, not a ported DataLoader" stance from this doc's own architecture-decisions section: `resolve_chapters`/`resolve_chapter`/`resolve_search_chapters_by_title` each inspect their query's selection set (reusing `_child_fields`, the same helper Lore's `selectinload` experiment introduced) and, only if `historyCount` was actually requested, run a single grouped `COUNT(...) GROUP BY chapter_id` query for every chapter in the result and stash the count as an instance attribute on each ORM object. `@chapter.field("historyCount")` then just reads that attribute back — falling back to a live single-row count only for chapters produced somewhere else entirely (e.g. a mutation's return value), where a lone query carries no N+1 risk since it's one object.

Net effect: a query that doesn't select `historyCount` costs nothing extra (same as before); one that does costs exactly one additional query, batched across however many chapters were returned, matching REST's own `GROUP BY` batch-counts implementation query-for-query rather than improving on it computationally — the win here is purely in collapsing two HTTP round trips into one, not in making the count itself cheaper.

### Frontend

`chapters.ts` adds `historyCount` to both the summary and full field sets and maps it to a new `history_count: number` field on `ChapterSummary`. `PlannerPage.svelte` lost its `historyCounts` state, the `refreshHistoryCounts()` function, and all ~10 call sites that awaited it after a chapter-list refresh — `appState.chapters` now carries the count directly, since every one of those refreshes already re-fetches the chapter list. `ChaptersTab.svelte` dropped the `historyCounts` prop and reads `chapter.history_count` directly when building each `ChapterCard`, which itself needed no changes (its `historyCount` prop was already a plain number).

### REST retirement

With the frontend's only caller gone, `POST /chapter-history/batch-counts` (`routes/chapter_history.py`) became dead code by the same standard as Phase 11's own audit — checked for MCP callers too (none) before removing. `GET /chapter-history/` (used by `ChapterHistoryModal.svelte` for the full history list) stays REST; no reason to touch it.

### Verification

4 new tests in `test_graphql_chapters.py`: zero-history default, a chapter with several history rows, a list query proving per-chapter counts are correctly attributed (not shared or N+1-derived) across multiple chapters with different counts, and a regression check that omitting `historyCount` from the selection doesn't affect other fields. Backend suite: 265 → 269 passed. MCP suite unaffected at 63 passed. `tsc --noEmit`, `eslint`, and `trunk check` all clean on every touched frontend/backend file (a handful of pre-existing lint warnings/errors in `PlannerPage.svelte`/`ChaptersTab.svelte` confirmed unrelated to this change — none fall within the edited diff hunks).

## Field-selection audit: fetching only what's used (implemented and verified)

Follow-up to the `historyCount` discussion above, prompted by a direct question: `chapterCharactersBatch` queries were returning `notes`/`createdAt` alongside `chapterId`/`characterId`, and nothing consumed the two extra fields. GraphQL's whole value proposition is selecting only what's needed — over-fetching columns nobody reads is exactly the kind of waste this migration is supposed to eliminate, so this became a full audit of every field-selection constant across `frontend/src/js/api/*.ts` (11 total), not just the one flagged case.

### Method

For each field in each constant (`CHAPTER_CHARACTER_FIELDS`, `BOOK_CHARACTER_FIELDS`, `ACT_FIELDS`, `PROJECT_FIELDS`, `SERIES_FIELDS`, `CHAPTER_SUMMARY_FIELDS`/`CHAPTER_FULL_FIELDS`, `CHARACTER_FIELDS`, `BOOK_FIELDS`, `FOLDER_FIELDS`, `DOCUMENT_LIST_FIELDS`/`DOCUMENT_FULL_FIELDS`), grepped every component for actual property reads on the mapped result type, and separately checked whether the field is genuinely needed as create/update _input_ even if never read back from a fetched object (a field can be legitimately unused-as-output but real as input — see the `Act.book_id`/`sequence` case below). A field only counts as used if some component reads it or some real caller supplies it as input; being present in a TypeScript interface doesn't count.

### What was trimmed (10 of 11 field sets had waste; `BOOK_FIELDS` didn't)

- **`ChapterCharacter`** (`chapter-characters.ts`): dropped `id`/`notes`/`createdAt` — only `chapter_id`/`character_id` are ever read (grep across every `.getBatch()` call site). `create()`'s mutation return value is discarded by its only caller (`CharacterFinderModal.svelte`, fire-and-forget via `Promise.all`), so it now returns `void` and selects just `id` — the GraphQL minimum on a non-scalar mutation return — without mapping it.
- **`BookCharacterRelationship`** (`index.ts`): dropped `id`/`book_id`/`notes`/`created_at` — only `character_id`/`role` are read. `addCharacterToBook`/`updateCharacterRole` mutations also had discarded returns, same `void` + minimal-selection treatment.
- **`Act`**: dropped `created_at`/`updated_at` (unused anywhere, already excluded from create/update input). Kept `book_id`/`sequence` even though no _fetched_ Act object's `.book_id`/`.sequence` is ever read — a real caller (`PlannerPage.svelte`'s `handleCreateAct`) does construct literal objects with both fields as create-mutation input. Distinguishing "unused as output" from "used as input" mattered here: naively removing these would have broken act creation, not just trimmed a harmless field.
- **`Project`**: dropped `description`/`created_at` entirely — `description` isn't just unread, it's never actually _supplied_ by any real caller either (every `createProject`/`updateProject` call site passes `{title}` only), so it carries zero information today despite the function signatures technically allowing it.
- **`Series`**: dropped `rating`/`created_at` — same "never read, never supplied" pattern as Project's description. `cover_image`/`genres`/`description`/`project_id` all stay, genuinely read or genuinely supplied.
- **`ChapterSummary`/`Chapter`**: dropped `created_at`/`updated_at` (unused, already excluded from input).
- **`Character`**: dropped `created_at`/`updated_at` (unused, already excluded from input).
- **`LoreFolder`**: dropped `created_at`/`updated_at` (unused, already excluded from input).
- **`LoreDocumentSummary`/`LoreDocument`**: dropped `created_at`/`updated_at` (unused, already excluded from input).
- **`Book`**: audited, nothing trimmed — all 22 fields including `created_at`/`updated_at` are genuinely read (`ProjectsPage.svelte` sorts the novel list by both as fallback/primary sort keys). The one type in this pass where the REST-era kitchen-sink field list turned out to already be exactly right.

Every `created_at`/`updated_at` removal followed the same check already used earlier in this migration for `Project`/`Series`/`Chapter` type mismatches: don't just drop the field, verify with a real grep first, and only then decide whether the type should stop `extends TimestampFields` entirely (all seven did).

### Two real bugs this audit surfaced, unrelated to over-fetching itself

Trimming `Act`'s `created_at`/`updated_at` and `BookCharacterRelationship`'s shape from the type system turned up two **pre-existing, now-exposed** type mismatches in `PlannerPage.svelte` that plain `tsc --noEmit` did not catch:

1. `defaultAct` (the synthetic "Act 1" fallback object built when a book has no acts yet) was still constructing `created_at`/`updated_at` properties — now excess properties on the trimmed `Act` type.
2. A local `BookCharacterRel` interface (`{ character_id: number; role?: string }`) duplicated the real `BookCharacterRelationship` type with an incompatible `role` (optional non-null `string` vs. the real nullable `string | null`), used to type three `.forEach()` callbacks.

**Neither was caught by `tsc --noEmit`, because plain `tsc` cannot parse `.svelte` file syntax** — despite `tsconfig.json`'s `include` listing `src/**/*.svelte`, the compiler silently produces zero diagnostics for anything inside a `<script>` block that a `.svelte` file's non-TS template syntax would otherwise block it from parsing. This was true throughout the _entire_ migration, not just this pass: every `tsc --noEmit` verification claimed in this document for `.svelte`-touching changes only ever checked the `.ts` files, not the Svelte components consuming them. `svelte-check` (already available via `npx svelte-check`, no new dependency) is the real tool for this — it caught both bugs immediately on first run. **`svelte-check` should be used for all frontend verification from here on, not `tsc --noEmit` alone**, whenever a change touches a `.svelte` file or a type a `.svelte` file consumes.

Fixed both: `defaultAct`'s literal dropped the two excess properties, and the local `BookCharacterRel` interface was deleted in favor of importing the real `BookCharacterRelationship` type (removing a duplicate-type-definition problem, not just a bug).

### Dead state cleanup found along the way

While tracing `BookCharacterRelationship`'s consumers, found `types/state.types.ts`'s entire `PlannerState` interface (`bookCharacterRelationships`, `chapterTagsCache`, `chapterHistoryCountCache`, plus three view-type aliases `PlannerViewType`/`ChapterViewType`/`CharacterViewType` only referenced from within it) was declared, exported from the barrel file, and never imported or used anywhere to type real application state — `PlannerPage.svelte` manages its state via individual `$state()` runes, not this interface. Removed the whole thing rather than leave it as unreachable scaffolding.

### Verification

`svelte-check` clean (164 files, 0 errors beyond the 15 pre-existing `@codemirror`/`@lezer` module-resolution errors — missing packages in the dev environment, unrelated to any file touched this migration). `eslint`/`trunk check` clean on every touched `.ts` file (pre-existing warnings in the two `.svelte` files touched confirmed outside this diff's hunks, same standard as every prior verification in this document). Backend suite unaffected at 269 passed — this was a frontend-only client-side selection change, the GraphQL schema and resolvers are untouched.

## Phase 12: The remaining REST surface (planning)

Prior phases deliberately scoped Lore and Project/Series/Book/Character/Act/Chapter as the migration's boundary, leaving everything else on REST without individually assessing each domain. This phase closes that gap: audit and migrate whatever's left that's actually a good GraphQL fit, and get explicit reasons on record for whatever isn't — prompted directly by "we should move everything remaining to graphql unless you have a reason not to."

### Surprising dead code found during the audit (not migration candidates — just cruft)

- ~~`routes/lore_folders.py`'s `GET /` — zero real callers in frontend or MCP~~ — **correction, this was wrong**: checked again while resolving this list and found Phase 5 (see "REST retirement" above, `GET /lore-folders/` kept table) had already established, correctly, that this endpoint is deliberately kept as `api/scripts/graphql_benchmark.py`'s REST comparison baseline — the benchmark script calls it directly (verified by grep), and its eager-loading behavior is left byte-for-byte unchanged so this doc's own recorded benchmark numbers stay valid. Not dead code; not touched. The Phase 12 planning pass that first wrote this line skipped re-checking dev-tooling scripts as real callers, the same category of gap Phase 11's audit specifically called out for MCP.
- `routes/backups.py` (both endpoints) — zero callers _from inside this app_ (no frontend/MCP caller), but not dead: confirmed with the user to be called by an external cron, producing real daily `.db` snapshots on disk (`api/backups/novel_codex-YYYYMMDD-HHMMSS.db`). Kept, untouched — "zero _internal_ callers" isn't the same question as "zero callers" when the real caller lives outside the app's own request graph.
- `routes/ai_draft.py` (`/draft`, `/revise`) — zero callers anywhere, confirmed by the user to be genuinely unused (the feature was built but never adopted). **Removed** (see "Phase 16: Remove AI drafting" below).

Neither was deleted at the time this was first written — both read as plausible work-in-progress features (a real backup retention/pruning implementation; an SSE-streaming AI draft/revise flow gated behind an `AI_DRAFTING_ENABLED` flag) rather than obvious REST leftovers like Lore's own dead endpoints were, so "zero callers" alone wasn't enough evidence here the way it was for the domains already retired. Asked the user directly rather than guessing either way; both questions are now resolved.

### Staying REST — with reasons, not by default

- **File I/O**: cover/portrait image upload+delete (books/series/characters), ePub/Markdown/Hugo export — multipart and binary streaming, established throughout this migration as a poor GraphQL fit.
- **Search**: `fts_search.py` (BM25), `semantic_search.py` (vector), `hybrid_search.py` (RRF fusion), `chapters.py`'s `search-content`/`pronoun-check`, `character_finder.py` — regex/heuristic/vector operations, not field-selection queries. Same reasoning as Lore's `searchLore` staying a thin REST wrapper since Phase 1.
- **Spelling tools**: `spelling-check`/`convert-spelling` on chapters/characters/lore documents — thin wrappers over `services/spelling.py`, not something a resolver should reimplement.
- **MCP-only-alive endpoints** (Phase 11's finding, still true): `GET /projects/`, `GET /characters/{id}`, `POST /characters/batch`, `POST /books/{id}/characters`.
- **`lore-documents/batch`**: real MCP-only caller (`create_lore_documents_batch` tool), same batch-tool precedent as the four above.
- **`timeline.py`'s computed views** (chronological order, book spans, conflict detection with gap/unmarked-marker warnings, `recalculate`): genuinely non-trivial server-side computation (marker-error collection, gap-warning collection, a solver run), not simple reads — assessed individually per task #73 rather than assumed migratable just because the domain sounds CRUD-adjacent.

### Migration candidates (bite-sized, one domain per task)

1. **History** (`chapter_history.py`/`character_history.py`/`lore_history.py`): three structurally identical read-only `GET /` list-by-parent-id endpoints, backed by DB-trigger-populated snapshot tables (`ChapterHistory`/`CharacterHistory`/`LoreHistory`). Lowest-risk, most mechanical bite — start here.
2. **Name Registry** (`name_registry.py`): list, availability-check, update-ignored-flag. Small, but MCP's `check_name_availability`/`search_name_registry` tools call these REST endpoints directly — needs the same "check MCP callers before assuming frontend-only" discipline Phase 11 established.
3. **Tags** (`tags.py`): the largest remaining domain by endpoint count — full CRUD on `Tag` plus four association types (book/chapter/character/series). Assumed `TagInput.svelte` was a real UI consumer at planning time (the REST batch-tag variants were already found dead and removed during the field-selection audit above); turned out on closer inspection to be entirely dead — see Bite 3 below.
4. **Temporal Markers** (`temporal_markers.py`): CRUD plus a `recalculate` action — assess whether recalculate's solver logic belongs in a resolver or should stay a REST-style thin wrapper before committing to full migration.
5. **Timeline Events** (`timeline_events.py`): straightforward CRUD, no computed logic.
6. **Timeline computed views** (`timeline.py`): per the "staying REST" reasoning above, likely stays REST — included as its own task to make that assessment explicit rather than assumed.

### Plan

Same cadence as every prior phase: one domain, fully verified (backend tests, frontend `svelte-check`/`eslint`/`trunk check`, MCP suite where relevant) and documented before moving to the next, then a dedicated REST-retirement pass across all of Phase 12 once every domain is migrated — not per-domain, since several of these (name registry, tags) have MCP callers that need checking against the _final_ state of all changes, not each one in isolation.

### Bite 1: History (implemented and verified)

Checking real callers before writing schema (same discipline as every domain so far) collapsed this bite from three domains to one: `character_history.py` and `lore_history.py` both had **zero callers anywhere** — no frontend UI, no MCP tool. The version-history feature (diff view, restore-from-history) was only ever built for chapters; the backend REST endpoints for characters and lore documents exist and are backed by live DB triggers (`store_character_history`/`store_lore_history` still populate their tables on every edit) but nothing ever reads them back through the API. Not migration candidates — genuinely dead REST surface for a UI feature that doesn't exist for those two entity types. Deleted both route files outright rather than build speculative GraphQL for them, same standard as every "no schema without a real caller" decision earlier in this migration.

Only `chapter_history.py`'s `GET /` (used by `ChapterHistoryModal.svelte` via `chapterHistoryAPI.getByChapter`) got migrated. Its unfiltered form (`chapterHistoryAPI.getAll`, no `chapter_id`) also turned out to have zero callers — dropped rather than ported.

**Schema**: `ChapterHistory { id, title, content, wordCount, historyCreatedAt }` — only the five fields `ChapterHistoryModal.svelte` actually reads (`id`/`content`/`title`/`word_count`/`history_created_at`); `chapterId`/`bookId`/`sequence`/`createdAt`/`updatedAt` are all fetched-but-unused, same trimming discipline as the field-selection audit above. `chapterHistory(chapterId: ID!): [ChapterHistory!]!` — no unfiltered list query, matching the confirmed-dead `getAll`.

**A real ordering bug found by the new test, not by inspection**: the resolver initially ported REST's exact `ORDER BY history_created_at DESC` — and a test asserting "newest first" across two records inserted back-to-back in the same test failed, because SQLite's `history_created_at` (a `server_default=func.now()` timestamp) doesn't have enough resolution to guarantee two rapid inserts land in different values. REST's original endpoint had the identical gap — a single-column sort with no tiebreaker — and never had a test that inserted more than one history row, so it went unnoticed. Fixed by adding `id DESC` as a secondary sort key (auto-increment `id` is a reliable insertion-order proxy when timestamps tie). A genuine correctness improvement carried along by the migration, not just a port.

**Frontend**: new `chapter-history.ts` (previously inline in `index.ts` alongside the `BookCharacter` GraphQL logic — broken out into its own file to match the one-file-per-domain convention every other API client module already follows). `ChapterHistoryModal.svelte` itself needed zero changes — `chapterHistoryAPI.getByChapter`'s signature is unchanged, only its implementation moved from REST to GraphQL.

**Also removed**: the three now-fully-unused Pydantic response schemas (`ChapterHistoryResponse`, `CharacterHistoryResponse`, `LoreHistoryResponse`) from `schemas.py`, and their structural tests (`test_history.py` entirely, plus `test_schemas.py`'s two references) — nothing constructs or returns them anymore.

**Verification**: 3 new tests in `test_graphql_chapters.py` (empty case, ordering with the tiebreaker fix, scoped-to-one-chapter isolation) replacing the 2 REST tests removed from `test_history.py`; net test count unchanged at 269 after accounting for the 1 schema test also removed. MCP suite unaffected at 63. `svelte-check` clean (165 files, only the 15 pre-existing `@codemirror` errors). `eslint`/`trunk check` clean (one pre-existing warning/error in `ChapterHistoryModal.svelte` confirmed via `git diff` to be outside this change entirely — the file itself was never touched).

### Bite 2: Name Registry (implemented and verified)

Unlike History, this domain genuinely needed the full stack: `GET /name-registry/` and `PATCH /{id}` (list, toggle-ignored) are used by `NameRegistryPage.svelte`; `POST /name-registry/check` (check availability) is used **only** by MCP's `check_name_availability`/`search_name_registry` tools, calling REST directly via `api_call`. Every prior phase's MCP work migrated the MCP side alongside the frontend when a domain got a GraphQL surface — applied the same standard here rather than leaving MCP on REST just because "MCP-only-alive" was the pattern Phase 11 happened to find (that was a leftover from REST retirement timing, not a deliberate "MCP stays on REST" design decision).

**Schema is deliberately NOT trimmed to frontend usage, unlike every other type in this migration.** `NameRegistryEntry` keeps all 11 REST fields (`id`, `projectId`, `name`, `occurrences`, `status`, `matchedCharacterId`, `matchedCharacterName`, `firstSeen`, `ignored`, `createdAt`, `updatedAt`) even though `NameRegistryPage.svelte` only reads 7 of them — because `search_name_registry`'s MCP handler passes its GraphQL result straight through to the LLM caller without picking fields, the same way REST's response used to. The frontend's own query selection (`name-registry.ts`) _is_ trimmed to its actual 7 fields, same as everywhere else — GraphQL naturally supports two callers selecting different subsets of one type; only the schema type itself needed to stay at REST's full shape, since MCP is the caller that needs it.

**`checkNameAvailability` is a query, not a mutation**, despite REST using `POST` — `classify_name`/`find_seen_candidate` (reused directly, not reimplemented, same as every prior domain's "don't rewrite real logic in a resolver" stance) are pure reads. REST's `POST` was about carrying a structured request body, not about mutating state.

**Read-modify-write batching pattern reused, not reinvented**: `matchedCharacterName` isn't a column on `CharacterNameCandidate` — it's resolved via a join to `Character.name`. A naive per-object field resolver would query once per candidate, the same N+1 shape `historyCount` avoided earlier. Ported REST's own `_names_by_character_id` batching helper (one grouped query for the whole list) as `_attach_matched_character_names`, stashing the result as an instance attribute the field resolver reads back — identical structure to `_attach_history_counts`.

**A second REST endpoint retired as a side effect**: migrating `_check_name_across_all_projects` (MCP's `check_name_availability` with `all_projects=true`) to GraphQL meant its `api_call("/projects")` call became `graphql_call` too — and that was the _only_ remaining caller of `GET /projects/`, the one endpoint Phase 11 explicitly kept on REST for this exact handler. With it gone, `GET /projects/` is fully dead; removed `routes/projects.py` entirely, along with `schemas.ProjectResponse`/`ProjectCreate`/`ProjectBase` (already-orphaned since Phase 11 removed the endpoints that used them, just never cleaned up at the time) and their tests. A domain that looked self-contained turned out to unblock retirement of a completely different one.

**Verification**: 8 new tests in `test_graphql_name_registry.py`, 1:1 porting `test_name_registry.py`'s REST scenarios (name classification: new/same-forename/known-surname-match/previously-seen-candidate; list with matched-name join; ignored filtering; toggle mutation; not-found). 5 MCP handler tests rewritten to mock `graphql_call`. Backend suite: 269 → 265 (net: -8 REST-domain tests, -3 dead Project-schema tests, +8 new GraphQL tests, both `routes/projects.py` and `routes/name_registry.py` fully removed). MCP suite unaffected at 63. `svelte-check`/`eslint`/`trunk check` all clean.

### Bite 3: Tags — deleted as cruft, not migrated (implemented and verified)

The plan listed Tags as "the largest remaining domain — full CRUD on `Tag` plus four association types," with `TagInput.svelte` named as its one real UI consumer. Checking that claim properly, the same way every prior bite checked its own assumptions, found it was wrong: `TagInput.svelte` was fully built (label input, colour picker, autocomplete) but **never mounted by any page or parent component anywhere in the frontend** — a dead leaf component, not a live consumer. With that gone, the entire domain had zero real callers: `routes/tags.py`'s 17 endpoints (Tag CRUD + book/chapter/character/series association CRUD), `frontend/src/js/api/tags.ts`'s `tagsAPI` wrapper, and `TagInput.svelte` itself all trace back to nothing. No MCP tool references tags either.

This changed the task from "migrate to GraphQL" to "delete as cruft" — the same category of finding as `character_history.py`/`lore_history.py` in Bite 1 and `GET /projects/`-before-Bite-2's-side-effect in Bite 2, just larger in surface area. Per standing project preference (confirmed-dead code gets deleted immediately when found, not flagged for later confirmation), proceeded directly to deletion rather than pausing to ask.

**Two more dead artifacts found while tracing every reference, both one level removed from the obvious REST/frontend pair**:

- `CharacterCard.svelte` had a `tags?: Tag[]` prop (default `[]`) and a `{#each tags as tag}` badge-rendering block — the component was built to display tags, but every real caller either omitted the prop or (in `CharactersTab.svelte`'s case) passed a hardcoded `tags={[]}` literal, meaning the rendering block was provably unreachable dead code, not just unused-by-convention.
- `TagInputOptions` (`types/common.types.ts`) — a configuration interface (`maxTags`/`allowDuplicates`/`autocomplete`/`suggestions`) clearly written to configure `TagInput.svelte`, itself never imported or referenced anywhere.

**Removed**: `api/routes/tags.py`; all 15 `Tag*`/`TagBook*`/`TagChapter*`/`TagCharacter*`/`TagSeries*` Pydantic schemas from `schemas.py`; the `tags` import, `include_router` call, and `"Tags"` `openapi_tags` entry from `main.py`; `frontend/src/components/TagInput.svelte`; `frontend/src/js/api/tags.ts`; the `tagsAPI` export and its import from `index.ts`; the `Tag` interface from `api.types.ts` and its barrel export; `TagInputOptions` from `common.types.ts` and its barrel export; `CharacterCard.svelte`'s `tags` prop, its `Tag` type import, its now-unused `getContrastColor` import, and the badge-rendering block; `CharactersTab.svelte`'s `tags={[]}` literal at its `CharacterCard` call site. `test_schemas.py`'s `response_classes` list and its ORM-inheritance example swapped from the now-deleted `ProjectResponse`/`Tag*Response` classes to `SeriesResponse`.

**Verification**: backend suite unaffected at 265 passed (tags had zero pre-existing test coverage, so nothing to remove or replace). `svelte-check` caught one real regression this deletion introduced: `CharactersTab.svelte`'s `tags={[]}` literal became an excess-property error once `CharacterCard`'s prop type dropped `tags` — fixed by deleting the now-meaningless literal, not by keeping the prop around to satisfy it. `eslint` clean (pre-existing `prefer-const` warnings in both touched `.svelte` files confirmed unchanged before/after via a stash-and-compare, not part of this diff). `trunk check` clean. MCP suite unaffected at 63 passed. Final grep sweep for `Tag`/`tagsAPI`/`TagInput`/`TagInputOptions` across `frontend/src`, `api`, and `mcp-server`: zero remaining references.

### Bite 4: Temporal Markers (implemented and verified)

Unlike Tags, this domain was real — but the frontend had a genuine performance bug in it, flagged independently by the user in their own notes before this bite started: opening the chapter editor's timespan badge fetched **371 temporal markers** (the whole project) just to find the one belonging to the open chapter. `ChapterEditor.svelte`'s `loadChapterMarker()` called `getTemporalMarkers(projectId)` and filtered the result client-side (`markers.find((m) => m.chapter_id === itemId)`) — REST already had the right endpoint for this (`GET /temporal-markers/chapter/{chapter_id}`), the frontend simply never used it. Migrating this domain was the natural place to fix that, not a separate cleanup pass.

**Two queries, not a port of REST's one list endpoint**: `chapterTemporalMarker(chapterId: ID!): ChapterTemporalMarker` is new schema surface (no REST equivalent was ever called by any frontend consumer, only by MCP) — the actual fix, returning exactly the one row `ChapterEditor.svelte` needs. `temporalMarkers(projectId: ID!): [ChapterTemporalMarker!]!` stays project-scoped and unbounded (no `skip`/`limit`, matching `loreDocuments`' "omitting it returns everything" precedent) — `TimelinePage.svelte`'s Gantt view genuinely needs every marker in the project at once to build its per-chapter map, so this one wasn't the bug.

**Real GraphQL enums, a first for this schema.** Every prior domain avoided enums entirely (nothing needed one). `RelationType`/`DurationUnit`/`PrecisionType`/`ConfidenceLevel` are real Python `enum.Enum` classes on the backend (`models/__init__.py`), and Ariadne's `EnumType` binds directly to a Python enum class as its value map — `EnumType("RelationType", RelationType)` — so resolvers pass/receive the actual enum members SQLAlchemy's `Enum(...)` columns already expect, no manual `.value`/`EnumClass(str(...))` conversion needed at any read or write site. Verified live via the new test suite before trusting it, not assumed from the Ariadne docs.

**Schema kept at REST's full field shape, same exception as `NameRegistryEntry`** (Bite 2): `ChapterTemporalMarker` carries all 23 REST fields even though no single frontend query selects more than 12 of them, because `handle_set_chapter_temporal_marker` (`mcp-server/.../handlers/temporal.py`) passes its mutation result straight through to the LLM caller without picking fields. The frontend's own type (`timeline.types.ts`) and query selection (`temporal-markers.ts`) _are_ trimmed to the 12 fields actually read across `ChapterEditor.svelte`/`TimespanEditorModal.svelte`/`TimelinePage.svelte` (grep-verified) — same "one schema type, two callers selecting different subsets" pattern as `NameRegistryEntry`.

**Mutation resolvers reuse the solver directly, not reimplemented**: `createTemporalMarker`/`updateTemporalMarker` call `validate_temporal_marker`/`recalculate_chapter` from `services/temporal_calculator.py` unchanged — the same real, non-trivial logic (dependency-graph cascade, cross-book reference checks) this migration has consistently imported rather than ported everywhere it appears (`update_book_word_count`, `reorder_chapter_sequence`, `classify_name`, etc.). `_apply_marker_update`'s explicit-field-check style and `_recalculate_and_refresh`'s swallow-and-persist-the-error behavior both match REST's own helpers of the same name field-by-field, not just in spirit.

**Frontend**: marker CRUD split out of `timeline.ts` into a new `temporal-markers.ts` (GraphQL-backed) — `timeline.ts` keeps only the REST computed views (chronological order, book spans, conflicts, recalculate), which stay REST as genuinely non-trivial solver/conflict-detection logic per this phase's original "staying REST" list, not something this bite touches. `ChapterEditor.svelte`'s `loadChapterMarker()` simplified to call `getChapterTemporalMarker(itemId)` directly — no project ID needed anymore, and the function's signature dropped the now-unnecessary `forProjectId` parameter entirely rather than keeping it unused.

**MCP**: `handle_set_chapter_temporal_marker` rewritten to call `graphql_call` for its existing-marker lookup (`chapterTemporalMarker`) and its create/update mutations, with a `chapter_temporal_marker_from_graphql` mapper added to `utils.py` (full-shape, same reasoning as `name_registry_entry_from_graphql`). The rest of `handlers/temporal.py` (`create_timeline_event`, `update_timeline_event`, `get_timeline`, `get_timeline_conflicts`, `recalculate_timeline`) is untouched in this bite — `create_timeline_event`/`update_timeline_event`/`get_timeline`'s event-fetching migrate in Bite 5 below, since they belong to the Timeline Events domain, not Temporal Markers; `get_timeline_conflicts`/`recalculate_timeline` stay REST permanently, per the "staying REST" computed-views reasoning.

**Verification**: 12 new backend tests (`test_graphql_temporal_markers.py`) — chapter-scoped lookup (present/absent/scoped-correctly), project-scoped list, create with solver-computed `calculatedStartDay`, duplicate-marker rejection, relation-target validation errors, partial update (skip-if-none), `clearRelationTarget`, not-found on update/delete, delete. Full backend suite 265 → 277 passed. 4 of the file's existing MCP tests rewritten to mock `graphql_call` instead of `api_call` (same "went stale, caught by running the suite" pattern as every prior MCP bite); the other 4 (timeline-events/timeline-conflict tests, sharing the file) untouched and still passing, confirming the REST-backed siblings weren't disturbed. MCP suite unaffected at 63 passed. `svelte-check` clean (only the 15 pre-existing `@codemirror` errors). `eslint` output identical before/after via stash-compare (pre-existing `prefer-const`/`SvelteMap` warnings in `TimespanEditorModal.svelte`/`TimelinePage.svelte`, unrelated to this diff). `trunk check` clean on every touched file across all three languages.

### Bite 5: Timeline Events (implemented and verified)

Straightforward CRUD, as the original Phase 12 plan predicted — the only real design decision was what REST surface actually has callers. `timeline_events.py` has 5 REST endpoints (create, list, single-get, update, delete); tracing every caller found the frontend only ever lists (`getTimelineEvents(projectId)` in `TimelinePage.svelte` — no create/update/delete UI exists anywhere), while MCP is the only writer (`create_timeline_event`/`update_timeline_event` tools) and the only caller of the single-get form (as `update_timeline_event`'s pre-update fetch). `DELETE /timeline-events/{id}` has zero callers on either side — not built as a GraphQL mutation, matching this migration's "no schema without a real caller" standard.

**Schema kept at REST's full shape**, same reasoning as every other domain in this phase: MCP's `create_timeline_event` embeds a full event object in its duplicate-name-rejection error (`"existing_event": event`), and both create/update return their result straight through to the LLM caller.

**`timelineEvents(projectId, seriesId, bookId)` mirrors all three of REST's real filters**, not just the one the frontend uses — `series_id`/`book_id` are MCP-only (`handle_get_timeline` forwards whichever scope arguments the caller passed), confirmed by reading that handler before assuming `project_id` alone was enough, the same "check MCP too" discipline Phase 11's audit established.

**`isAnchor: Boolean = false` on the create input** — same NOT NULL-with-Python-default protection this migration has now needed three times (`Book.wordCount`, `Chapter.wordCount`, this): the column has `default=False` at the SQLAlchemy level, but an omitted GraphQL argument with no SDL default arrives as `None`, which would crash at flush rather than falling back to the Python default.

**Frontend**: new `timeline-events.ts` (GraphQL-backed, read-only) replaces `timeline.ts`'s REST-backed `getTimelineEvents`. `TimelineEvent` (`timeline.types.ts`) trimmed from 10 fields to the 5 `TimelinePage.svelte` actually reads (`id`/`name`/`calculated_day`/`is_anchor`/`source_chapter_id`) — `project_id`/`series_id`/`description`/`created_at`/`updated_at` dropped, same trimming discipline as every prior frontend type in this migration.

**MCP**: `create_timeline_event`'s duplicate-name check (list events, case-insensitive name match) and `update_timeline_event`'s optimistic-concurrency check (fetch current, compare `updated_at`) both ported unchanged in logic, just swapped from `api_call` to `graphql_call` plus a `timeline_event_from_graphql` mapper (full REST shape, same as `chapter_temporal_marker_from_graphql`/`name_registry_entry_from_graphql`). `get_timeline`'s events sub-fetch (previously `api_call("/timeline-events/", ...)`) now calls the same `timelineEvents` GraphQL query and maps the result list — its two REST sub-calls (`chronological`, `unplaced`) are untouched, still genuinely non-trivial solver output.

**Verification**: 10 new backend tests (`test_graphql_timeline_events.py`) — project scoping, day ordering, `book_id` join filter (via a real `Chapter.book_id` join, matching REST's `join(Chapter, ...)` exactly), single lookup + not-found, create with the `isAnchor` default, project-not-found, partial update, not-found on update. Full backend suite 277 → 287 passed. 4 existing MCP tests rewritten to mock `graphql_call` (one test-writing mistake caught immediately: an overly broad substring check — `"TimelineEvent(" in query` — matched both the single-event query _and_ the update mutation, since `UpdateTimelineEvent(` contains `TimelineEvent(` as a substring; tightened to `"query TimelineEvent(" in query`), plus 2 new tests for `create_timeline_event` (previously uncovered — duplicate rejection, successful creation with field mapping verified). MCP suite: 63 → 65 passed. `svelte-check`/`eslint`/`trunk check` all clean.

**Phase 12's migration-candidate list is now fully resolved**: History (Bite 1), Name Registry (Bite 2), Tags (Bite 3, deleted as cruft rather than migrated), Temporal Markers (Bite 4), Timeline Events (Bite 5) all done. Only task 6 from the original plan — Timeline's computed views (`timeline.py`) — remains, and the plan already flagged that one as "likely stays REST."

### Bite 6: Timeline computed views — assessed, staying REST

The plan's last open question, made explicit rather than assumed: read all 346 lines of `routes/timeline.py` before deciding. Five endpoints, none of them field-selection queries over a stored shape:

- `get_chronological_timeline` — joins markers→chapters→books, groups by `calculated_start_day` into day buckets, builds a nested `TimelineDayGroup[]` structure.
- `get_book_temporal_spans` — aggregates per-book min/max day and placed/total chapter counts across the same joined rows.
- `get_timeline_conflicts` — three cooperating helpers (`_collect_marker_errors`, `_collect_gap_warnings`, `_collect_unmarked_warnings`) doing broken-reference detection, gap-threshold math over a sorted sequence, and a full project chapter scan for missing markers.
- `get_unplaced_chapters` — an outer join plus per-row branching to classify each chapter's placement state.
- `recalculate_project_timeline` (via `POST /recalculate`) — a real mutation with wide side effects, invoking the solver (`services/temporal_calculator.py`) across every marker in a project in one transaction.

None of this is REST over-fetching a stored row shape the way `Book`/`Chapter`/every other migrated domain was — it's aggregation, grouping, and multi-pass conflict analysis computed fresh per request, the same category of "real logic, not a thin CRUD wrapper" that kept `fts_search.py`/`semantic_search.py`/`character_finder.py`/spelling tools on REST throughout this whole migration. Porting it into resolvers would mean relocating ~250 lines of Python aggregation logic into `resolvers.py`, not writing new field-selection queries.

**The one place GraphQL's round-trip-collapsing case is real**: `TimelinePage.svelte`'s `loadAll()` already fires all 7 of these calls (`getProject`, `getChronologicalTimeline`, `getTemporalMarkers`, `getTimelineEvents`, `getBookTemporalSpans`, `getUnplacedChapters`, `getTimelineConflicts`) via one `Promise.all` on page load — a single GraphQL document requesting all 7 top-level fields could genuinely collapse that into one HTTP round trip, a real instance of the `historyCount`-style win. Weighed against the cost (porting the full aggregation/conflict logic, none of which is reused as a callable service function the way `validate_temporal_marker`/`update_book_word_count` were for every prior mutation-heavy domain) and the absence of any reported performance complaint about `TimelinePage`'s load (unlike the 371-marker bug that motivated Bite 4), this isn't a bite-sized change — it's a rewrite of the timeline solver's presentation layer. Staying REST, matching the plan's own prediction, now confirmed by reading the code rather than assumed from the domain's name.

## Phase 12 REST retirement (complete)

Mirrors Phase 11's own retirement pass, scoped to the two domains this phase fully migrated. Audited every real caller (frontend + MCP) one more time against the _final_ state of all Phase 12 bites, not each bite's state in isolation — the same reasoning Bite 2's name-registry work already used once (checking MCP callers before assuming frontend-only), applied here across the whole phase.

**Result: both `routes/temporal_markers.py` (7 endpoints) and `routes/timeline_events.py` (5 endpoints) are now entirely dead** — every real caller on both frontend and MCP goes through the GraphQL-backed `.ts`/`graphql_call` modules built in Bites 4–5, confirmed by grepping for the REST URL paths (`temporal-markers`, `timeline-events`) across `frontend/src` and `mcp-server/novel_codex_mcp`: zero remaining hits outside comments referencing the old REST behavior for parity documentation. Both files deleted whole, along with their `include_router` calls, `openapi_tags` entries ("Temporal Markers", "Timeline Events"), and their orphaned Pydantic schemas (`TimelineEventBase`/`Create`/`Update`/`Response`, `ChapterTemporalMarkerBase`/`Create`/`Update`/`Response`) from `schemas.py` — `TimelineChapterEntry` onward in that same section stays, backing `routes/timeline.py`'s surviving computed views.

This includes two endpoints that were dead even before Phase 12 started and were never migrated in the first place: `GET /temporal-markers/{marker_id}` (single lookup by marker ID, as opposed to by chapter) and `POST /temporal-markers/{marker_id}/recalculate` (a standalone per-marker recalculate action — never needed since create/update already trigger recalculation internally) and `DELETE /timeline-events/{id}` (no frontend delete UI, no MCP tool). All three simply disappear along with the rest of their files, closing out findings flagged as far back as this phase's own opening plan.

**Test-file surgery**: `test_temporal.py` mixed pure solver-service tests (untouched — they call `services/temporal_calculator.py` directly, no REST dependency) with REST client tests for both the now-dead CRUD domains _and_ the surviving `routes/timeline.py` computed views, the latter using the dead `POST /temporal-markers/` endpoint purely as test-data setup. Six tests targeting dead REST behavior removed outright (`test_create_marker_via_api`, `test_one_marker_per_chapter`, `test_marker_for_missing_chapter_404`, `test_invalid_enum_rejected`, `test_update_and_recalculate`, `test_timeline_event_crud_and_delete_guard` — all already covered 1:1 by `test_graphql_temporal_markers.py`/`test_graphql_timeline_events.py`, except the delete-guard behavior, which had no GraphQL equivalent to lose since no `deleteTimelineEvent` mutation was ever built). The three remaining REST-endpoint tests (`test_chronological_and_conflicts`, `test_unplaced_chapters_respects_book_scope`, `test_project_recalculate_endpoint`) rewritten to build `ChapterTemporalMarker` rows directly via the file's own pre-existing `_marker()` helper plus explicit `recalculate_chapter(...)` calls in creation order — mirroring exactly what REST's now-deleted create endpoint used to trigger automatically via `_recalculate_and_refresh`, not a behavioral change, just moving the trigger point from an HTTP call to a direct function call. Same "test-file surgery beyond simple deletion" pattern Phase 11 already established for `test_project_export.py`/`test_character_finder.py`.

**Verification**: backend suite 287 → 281 passed (6 dead-REST tests removed, 0 added — the 3 rewritten tests kept their existing names and assertions). `trunk check` clean (one autofix: `DurationUnit` became an unused import in `schemas.py` once `ChapterTemporalMarkerCreate`/`Update` were removed). Final grep sweep for `temporal_markers`/`timeline_events` across `api/` found only expected hits: DB table names/column references in `models/__init__.py` and the original Alembic migration (untouched — dropping database tables is a separate, more destructive class of action than deleting application code, out of scope here) plus this migration's own doc comments.

**Phase 12 is now fully complete end-to-end**: every migration candidate assessed and resolved — migrated (History, Name Registry, Temporal Markers, Timeline Events), deleted as dead code (Tags), or kept on REST with a stated reason (Timeline's computed views) — and every now-superseded REST endpoint retired.

## Phase 13: Tool/query-surface audit (complete)

The `list_lore_folders`-vs-`get_lore_tree` follow-up from Phase 4 asked one narrow question: is `list_lore_folders` actually used, given it looks superseded by a richer sibling tool? Broadened before starting: the same shape — a thin function sitting next to a richer one that turns out to duplicate or already cover it — can show up anywhere in the stack, not just MCP's tool list. So this pass checked `mcp-server/novel_codex_mcp/tools.py`, `api/graphql_app/schema.graphql`/`resolvers.py`, and `frontend/src/js/api/*.ts` together, tracing each candidate pair down to its actual resolver/handler body rather than judging by name or description alone — the same discipline every migration phase in this doc already used for "is this a real caller" questions, just pointed at "is this a real _second_ implementation of the same thing" instead.

### Confirmed: `searchBooksByTitle`/`searchSeriesByTitle` were duplicate resolvers, not duplicate tools

`books(projectId, search, ...)` and `seriesList(projectId, search, ...)` already did `Book.title.ilike(f"%{search}%")`/`Series.title.ilike(f"%{search}%")` scoped by `project_id` — identical, statement-for-statement, to what the dedicated `searchBooksByTitle`/`searchSeriesByTitle` query fields did. Confirmed by reading both resolver bodies side by side, then confirmed the `search` param wasn't dead capability on the `books`/`seriesList` side either — `frontend/src/js/api/books.ts`'s `getBooks()` already plumbs it through (no call site passes a non-empty value today, but the parameter and resolver logic are live, tested code, not aspirational). Grepped `frontend/src`, `api/`, and `mcp-server/` for both dedicated field names first: the only caller of either was MCP's `search_books_by_title`/`search_series_by_title` tools (`mcp-server/novel_codex_mcp/handlers/books.py`).

Removed `searchBooksByTitle`/`searchSeriesByTitle` from `schema.graphql` and their resolvers from `resolvers.py`. Repointed the two MCP handlers' GraphQL query strings at `books(search:)`/`seriesList(search:)` instead (same variables, same response shape after mapping — only the field name in the query and the response dict key changed). Rewrote the two backend tests that exercised the deleted fields directly (`test_search_books_by_title`/`test_search_series_by_title` in `test_graphql_books.py`/`test_graphql_series.py`) to exercise `books(search:)`/`seriesList(search:)` instead, and updated the two MCP unit tests' mocked response keys (`test_books_handlers.py`) to match.

**Deliberately not touched**: `chapters(bookId, search)` vs `searchChaptersByTitle(query, projectId, bookId, ...)` looks like the same pair at first glance but isn't — `chapters` has no `projectId` parameter at all, so it can't do what `searchChaptersByTitle` does (search titles across every book in a project without knowing which book). Checked the resolver bodies before assuming the pattern generalized; it doesn't here, so both stay.

### Confirmed: `get_character_with_books` was a strict superset of `get_character_details`, migrated backwards

`get_character_details`'s own tool description claimed to return "name, aliases, description, and which books they appear in" — but its GraphQL query (`_GET_CHARACTER_QUERY`) never selected any book data, and never had (REST's `CharacterResponse`, which it replaced 1:1 in Phase 7, never had a `books` field either — only the separate `CharacterWithBooksResponse` subclass did). The description was simply wrong, and had been since Phase 7 migrated `get_character_details` to GraphQL without noticing `get_character_with_books` sitting right next to it.

`get_character_with_books` (`GET /characters/{id}/with-books`) was never migrated in Phase 7 at all — still a straight REST passthrough in `simple.py`'s dispatch table, with zero MCP-side test coverage (confirmed by grep: no test file mentions it). Its REST schema, `CharacterWithBooksResponse(CharacterResponse)`, is every field `CharacterResponse` has plus `books: list[int]` — a strict superset of what `get_character_details` returned, achieved by being the _less_-migrated of the two tools, backwards from what the naming suggests.

Fixed by folding the capability in rather than migrating the REST endpoint as-is:

- Added `Character.bookIds: [ID!]!` to `schema.graphql`, resolved via a `BookCharacter` join (`resolve_character_book_ids` in `resolvers.py`) — selected only by `get_character_details`'s single-character query, not by `search_characters`'s list query, the same N+1-avoidance precedent `americanSpellingsCount` already established for this exact type.
- `handle_get_character_details` (`characters.py`) now adds `result["books"] = [int(id) for id in character["bookIds"]]` unconditionally — REST's `books` field name preserved for shape continuity.
- Retired `get_character_with_books` as a separate tool: removed from `tools.py`, removed its dispatch entry from `simple.py`, deleted the REST route and its now-solely-used `CharacterWithBooksResponse` schema class, updated the "stays REST" header comment in `routes/characters.py`.
- Updated `get_character_details`'s tool description to match what it now actually returns, updated `api/services/ai_draft.py`'s `ALLOWED_READ_TOOLS` allowlist and `mcp-server/README.md`'s feature list (both still referenced the retired tool name).
- New tests: `test_character_book_ids`/`test_character_book_ids_empty_when_unlinked` in `test_graphql_characters.py`; updated `test_get_character_details_maps_response`/`test_get_character_details_applies_field_filter` in `test_characters_handlers.py` to assert on `books`. Removed the REST-only `test_get_character_with_books` from `test_characters.py` and its now-orphaned schema tests from `test_schemas.py`.

### Dead code found along the way, unrelated to either finding above

`BookWithCharactersResponse`/`ChapterWithCharactersResponse` in `schemas.py` were already fully orphaned before this pass started — the `/books/{id}/with-characters` and equivalent chapter route they backed were retired in an earlier REST-retirement phase, but the two Pydantic classes (and `test_schemas.py`'s tests for them) were left behind. Deleted both, plus their tests — confirmed dead by grep (only hit: the tests asserting the schema's own default values, no route referencing either class).

### Investigated, resolved as "not redundant"

- **`list_lore_folders` vs `get_lore_tree`/`browse_lore_folder`** (the original Phase 4 follow-up this pass grew out of): re-examined the actual payload shapes rather than just the descriptions this time. `list_lore_folders` returns full nested folder+document data (titles, previews) three levels deep; `get_lore_tree` returns only paths and document _counts_ below the root, no document listing at any depth. Neither is a strict superset of the other — genuinely different response shapes for genuinely different needs (browse everything with previews vs. get oriented cheaply). The structural half of the original question is answered: no, it isn't secretly redundant. Whether it's ever actually _called_ remains unknowable without usage telemetry, which this project doesn't have — that half stays open, same as before, but it's no longer conflated with a redundancy question that turned out to have a different answer.
- **`search_characters`'s name**: already flagged in `schema.graphql`'s own comment (predating this audit) as "actually just this list query with a misleading name" — there's no `list_characters` tool it duplicates, so this is a naming-clarity issue, not a tool-surface redundancy. Not renamed: an MCP tool name is part of its protocol contract, and renaming it would break any external client already configured against the old name for a clarity fix with no functional upside. Noted here in case a future pass wants to revisit tool naming as its own scoped task.

### Verification

Backend suite: 279 passed (was 281 before the two `WithCharactersResponse` schema tests and one REST `with-books` test were removed, 2 new GraphQL tests added net). MCP suite: 65 passed. `trunk check` on every changed file: clean, 3 autofixes (formatting only — a multi-line dict/call collapsed onto one line each in `resolvers.py`, `books.py` handler, and a test file). `svelte-check`: 0 errors (frontend was never touched by this pass — confirmed by grep that no `.ts` file referenced any of the removed schema fields before starting). Live-verified against the running dev API rather than trusting the test suite alone: `{ characters(limit: 1) { bookIds } }` returned real linked book IDs for an existing character; `{ searchBooksByTitle(...) }` now 400s with GraphQL's own "did you mean 'searchChaptersByTitle'" error, confirming the field is actually gone from the schema, not just unused; `books(projectId: ..., search: "a")` returned real matching titles from the dev database.

## Phase 14: Timeline computed views (complete)

Revisits Phase 12's "Bite 6" call to keep `routes/timeline.py`'s five endpoints (chronological order, book spans, conflicts, unplaced chapters, recalculate) on REST — real aggregation/conflict-analysis logic, not thin field-selection wrappers, so the porting cost was judged not worth it absent a concrete problem. The user asked to revisit it directly after noticing `book-spans` was still REST. Re-reading Bite 6's own write-up surfaced the concrete problem it had already named but not chased: `TimelinePage.svelte`'s `loadAll()` fires all 7 of `getProject`/`getChronologicalTimeline`/`getTemporalMarkers`/`getTimelineEvents`/`getBookTemporalSpans`/`getUnplacedChapters`/`getTimelineConflicts` via one `Promise.all` on every page load — a real, standing round-trip-collapsing opportunity, not a hypothetical one. That's what tipped the earlier deferred cost/benefit call.

### Backend: schema + resolvers

Added seven types to `schema.graphql` mirroring `routes/timeline.py`'s Pydantic response models field-for-field (`TimelineChapterEntry`, `TimelineDayGroup`, `BookTemporalSpan`, `TimelineFinding`, `TimelineConflicts`, `UnplacedChapterEntry`, `RecalculationError`/`RecalculationResult`), plus four query fields (`chronologicalTimeline`, `bookTemporalSpans`, `timelineConflicts`, `unplacedChapters`) and one mutation (`recalculateTimeline`). None of these needed a dedicated `ObjectType()` binding — they're plain dict-returning fields, same pattern `NameAvailabilityCheck`/`resolve_check_name_availability` already established for non-ORM-backed GraphQL types, not a new pattern.

Resolvers in `resolvers.py` are a **direct port**, not a rewrite: `_placed_markers_query`, `_collect_marker_errors`, `_collect_gap_warnings`, `_collect_unmarked_warnings` are the same functions `routes/timeline.py` had, unchanged except for building plain dicts instead of Pydantic model instances as the return shape. `resolve_recalculate_timeline` reuses `recalculate_project_timeline` from `services/temporal_calculator.py` directly, same reuse-not-reimplement precedent as every other mutation-heavy domain in this migration.

**A real, caught-before-shipping bug**: `timelineConflicts(gapWarningDays: Int = 180)` has an SDL default. The MCP handler's first draft built its variables dict as `{"projectId": project_id, "gapWarningDays": arguments.get("gap_warning_days")}` — when the caller omits `gap_warning_days`, that's `None`, which gets JSON-serialized as an _explicit_ `null` variable, not an omitted one. GraphQL's rule is that an explicit null variable overrides an SDL default rather than falling back to it — the exact "omitted vs. explicit null" pitfall this codebase has hit before (`Book.wordCount`/`Chapter.wordCount`'s NOT NULL-with-Python-default issue, and Lore's `parentFolderId`/`folderId` move-to-root semantics). Caught by reasoning through the schema before shipping, not discovered live: fixed by only including `gapWarningDays` in the variables dict `if arguments.get("gap_warning_days") is not None`, matching the same pattern `_MARKER_FIELD_TO_GRAPHQL`/`_EVENT_FIELD_TO_GRAPHQL` already use. Regression-tested explicitly (`test_get_timeline_conflicts_omits_gap_warning_days_when_not_provided`) rather than trusted from the fix alone, and confirmed live: `gap_warning_days=30` returns more warnings (41) than the default 180 (37) against the same project, proving the parameter is actually reaching the resolver.

### Frontend

`timeline.ts` rewritten GraphQL-backed, same exported function names/signatures/snake_case return shapes as before — every call site (`TimelinePage.svelte`) needed zero changes. No field-selection trim in this pass (unlike `temporal-markers.ts`'s deliberate trim in Phase 12) — every field these five REST endpoints returned is mirrored 1:1, matching how most domains were first migrated in this codebase before a later, separate field-selection audit phase; that audit is a candidate follow-up here too but out of scope for this bite.

### MCP

`get_timeline`, `get_timeline_conflicts`, `recalculate_timeline` all migrated off `api_call`. `get_timeline` collapses what used to be two REST calls (chronological, unplaced) plus one GraphQL call (events) into **one GraphQL document with three top-level fields sharing the same `(projectId, seriesId, bookId)` scope** — the actual round-trip-collapsing win this phase exists to capture, realized on the MCP side even before the frontend's own `Promise.all` gets touched (it didn't need to; GraphQL's request-level batching isn't something the frontend's per-function API shape currently exposes, a genuine follow-up if that win is wanted there too — see below). New mapper functions added to `utils.py` (`timeline_chapter_entry_from_graphql`, `timeline_finding_from_graphql`, `unplaced_chapter_from_graphql`) following the established full-REST-shape-preserved pattern for MCP pass-through types. **No `book_temporal_span_from_graphql` mapper was added** — grepped `tools.py` first and confirmed there's no MCP tool exposing book spans at all (it's a `TimelinePage.svelte`-only Gantt-lane concept), so a mapper with no caller would have been exactly the kind of dead code this migration's own discipline exists to avoid adding.

### REST retirement

Zero remaining callers confirmed by grep across `frontend/src`, `mcp-server/`, and `api/` before deleting anything (the one hit, `ProjectsPage.svelte`'s `#/timeline/${id}` hash route, is client-side navigation to the Svelte page, not an API call). Deleted whole: `routes/timeline.py` (all 5 endpoints), its `include_router`/`openapi_tags` entries in `main.py`, and its now-orphaned Pydantic schemas in `schemas.py` (`TimelineChapterEntry` through `RecalculationResponse` — the whole tail of the temporal-system section, confirmed unreferenced anywhere outside `schemas.py` itself before removal). `test_temporal.py` trimmed to solver-only tests (the pure `services/temporal_calculator.py` coverage, never REST-dependent); its former "REST surface" section (`test_chronological_and_conflicts`, `test_unplaced_chapters_respects_book_scope`, `test_project_recalculate_endpoint`) moved to a new `test_graphql_timeline_views.py`, rewritten against GraphQL with the same assertions and scenarios, not weakened.

### Verified

Backend suite: 279 passed throughout (3 REST tests removed, 3 GraphQL tests added net). MCP suite: 68 passed (was 65 — the one existing `get_timeline` test rewritten, 3 new tests added for previously REST-only, untested-at-the-MCP-layer `get_timeline_conflicts`/`recalculate_timeline`). `trunk check`: clean, autofixes only (formatting, plus one unused-import removal in `schemas.py` once `RelationType`/`PrecisionType`/`ConfidenceLevel` lost their last caller there). `svelte-check`: 0 errors. `eslint` on the changed frontend file: clean (pre-existing, unrelated warnings in the untouched `TimelinePage.svelte` confirmed via `git status` to predate this phase). Live-verified against the running dev API and MCP server throughout, not just the test suites: every GraphQL query/mutation cross-checked number-for-number against its REST predecessor before retirement (223 chronological days, 12 book spans, 37 conflict warnings, 34 unplaced chapters, 372/0 recalculate success/error — identical on both sides), then re-verified identical after retirement and after `trunk`'s autofixes; confirmed the REST endpoint actually 404s post-deletion rather than just being unused.

### Follow-up, tracked separately on purpose

The frontend side of the round-trip-collapsing case that motivated revisiting this phase was **not realized in this bite** — `TimelinePage.svelte` still fired 7 separate calls via `Promise.all`, each hitting `/graphql` instead of a mix of REST and GraphQL, but still 7 HTTP round trips, not 1. Deliberately kept as a separate, later change to keep the transport migration and the request-batching optimization independently verifiable — see "Phase 15: TimelinePage single-query load" below, done as its own bite.

## Phase 15: TimelinePage.svelte single-query load (complete)

Closes the follow-up Phase 14 left open. `TimelinePage.svelte`'s `loadAll()` called `getProject`, `getChronologicalTimeline`, `getTemporalMarkers`, `getTimelineEvents`, `getBookTemporalSpans`, `getUnplacedChapters`, `getTimelineConflicts` — 7 separate domain functions across 4 different `.ts` files (`projects.ts`, `timeline.ts`, `temporal-markers.ts`, `timeline-events.ts`) — via one `Promise.all`, meaning 7 HTTP round trips on every page load even after all 7 were GraphQL-backed. GraphQL's actual round-trip-collapsing property (one document, many top-level fields, one response) was never exercised because nothing asked for it in one document.

### Implementation

Added `getTimelinePageData(projectId)` to `timeline.ts` — one `graphqlRequest` call with all 7 fields (`project`, `chronologicalTimeline`, `temporalMarkers`, `timelineEvents`, `bookTemporalSpans`, `unplacedChapters`, `timelineConflicts`) under a single `$projectId` variable, returning one shaped `TimelinePageData` object. `TimelinePage.svelte`'s `loadAll()` now calls this once instead of `Promise.all`-ing 7 functions.

**Field selections and mapping functions are reused, not duplicated.** Rather than hand-copying `PROJECT_FIELDS`, `MARKER_FIELDS`, and the timeline-events field list into `timeline.ts` (real risk: three field lists silently drifting from the ones each domain's own single-item function still uses), `projects.ts`/`temporal-markers.ts`/`timeline-events.ts` each export their previously-module-private field-selection constant, GraphQL response interface, and mapping function (`mapProject`, `mapMarker`, `mapEvent`). `timeline.ts` imports all three and reuses them verbatim inside the combined query and its response mapping — the combined query and each individual `getProject`/`getTemporalMarkers`/`getTimelineEvents` call are now structurally guaranteed to select and map the same fields, not just written to match today.

**A real dead-code finding, caught before it shipped as a false claim**: the first draft of this write-up said the individual per-domain functions were "kept, not removed" because `TimespanEditorModal.svelte` supposedly still called `getTemporalMarkers`/`getTimelineEvents` independently. Grepped to confirm before committing to that claim, and it's wrong — `TimespanEditorModal.svelte` only imports `createTemporalMarker`/`updateTemporalMarker`/`deleteTemporalMarker` (mutations, no reads at all); the actual remaining reader of chapter-scoped marker data is `ChapterEditor.svelte`, and it calls the _chapter_-scoped `getChapterTemporalMarker`, not the project-scoped `getTemporalMarkers`. A full grep across `frontend/src` for each of the 7 pre-existing function names turned up **zero remaining callers** for `getChronologicalTimeline`, `getBookTemporalSpans`, `getUnplacedChapters`, `getTemporalMarkers`, and `getTimelineEvents` outside their own definition files — `TimelinePage.svelte` was every one of their only caller, and switching it to `getTimelinePageData` made all five genuinely dead. Deleted all five rather than leaving them to rot (this codebase's standing practice). `getTimelineConflicts` and `getProject` were confirmed to have real remaining callers (`ChapterEditor.svelte`'s own conflict check; `CharacterEditor.svelte`/`LoreEditor.svelte`/`SearchPalette.svelte`/`NameRegistryPage.svelte` for `getProject`) and were kept unchanged. The building blocks each deleted function depended on (`MARKER_FIELDS`/`mapMarker` in `temporal-markers.ts`, `TIMELINE_EVENT_FIELDS`/`mapEvent` in `timeline-events.ts`) stay, now exported purely for `getTimelinePageData` to reuse — `timeline-events.ts` in particular now has no standalone fetch function of its own left, its exports existing solely as `timeline.ts`'s dependency, and its header comment was updated to say so plainly rather than leave a reader to wonder why a "reads" file has no read function.

**Not-found parity preserved**: `getProject` throws `Error("Project ${id} not found")` when the GraphQL `project` field resolves to `null`; `getTimelinePageData` replicates that exact check and message before mapping the rest of the response, so callers that relied on that error (there weren't any beyond `TimelinePage.svelte` itself, grep-verified, but the behavior is preserved regardless) see identical behavior.

### Verified

`svelte-check`: 0 errors, both before and after deleting the five dead functions. `eslint` on every changed API file: clean; `TimelinePage.svelte`'s own pre-existing warnings (unrelated `prefer-const`/`svelte/prefer-svelte-reactivity` issues elsewhere in the file, confirmed via `git status` to predate this change) are untouched — the changed import block and `loadAll()` body introduce none of their own. Live-verified against the running dev API: one request with all 7 fields returns identical counts to Phase 14's per-field verification (223 chronological days, 372 markers, 32 events, 12 book spans, 34 unplaced chapters, 37 conflict warnings, all from a single HTTP round trip), and a nonexistent project ID resolves `project: null` exactly as `getProject`'s existing not-found path expects. Final grep sweep for all 5 deleted function names across `frontend/src` after deletion: zero hits outside explanatory comments.

## Phase 16: Remove AI drafting (complete)

Resolves the `routes/ai_draft.py`/`backups.py` question Phase 12 explicitly deferred rather than guessed at. Asked the user directly; answer for each was different, not a blanket "delete both":

- **AI drafting: confirmed genuinely unused, removed entirely.** Not disabled further, not left behind — deleted.
- **`backups.py`: confirmed real, kept untouched.** An external cron calls it; `api/backups/` has real daily `.db` snapshots on disk (`novel_codex-YYYYMMDD-HHMMSS.db`, one per day for the past week as of this check) proving it. "Zero callers from inside this app's own request graph" was never the same claim as "zero callers" — the real caller was just outside what a code-only audit could see.

### What was removed

An SSE-streaming draft/revise feature (`api/services/ai_draft.py`, `api/routes/ai_draft.py`) that spawned a headless `claude -p` subprocess per request with an `ALLOWED_READ_TOOLS` allowlist of ~30 MCP tool names, gated behind `AI_DRAFTING_ENABLED`. Confirmed before deleting: zero frontend consumer (no API client call, no UI panel — the feature was built server-side and never wired up), zero MCP references, zero test coverage. Deleted:

- `api/routes/ai_draft.py`, `api/services/ai_draft.py`, `api/ai-draft-mcp.json` — whole files.
- `schemas.AIDraftRequest`/`AIReviseRequest` from `api/schemas.py` (the shared `MAX_CHAPTER_CONTENT_LENGTH` constant they referenced stays — used elsewhere).
- The `ai_draft` import and `include_router` call in `api/main.py` (no `openapi_tags` entry existed to clean up — the router set its own tag inline, never registered app-wide).

### A real Docker/build-context cleanup, not just Python

The feature's footprint went beyond application code: `compose.yml`'s `api`/`api-prod` services set `build.context: .` (repo root, not `./api`) _specifically_ so `api/Dockerfile` could `COPY` in `mcp-server/novel_codex_mcp` — letting the headless `claude -p` subprocess spawn its own local MCP server instead of reaching the sibling `novel-codex-mcp` container. The compose file's own comment said as much plainly. With the feature gone, that justification is gone too, so this pass reverted the whole context, not just the ai_draft-specific COPY line:

- `api/Dockerfile`: removed the Node/npm/`@anthropic-ai/claude-code` install layer, the `novel_codex_mcp` COPY/`uv pip install` block, and `curl` from the apt layer (grepped first — nothing in `api/` actually shells out to `curl`; it was bundled into the same "for AI drafting" apt-get line the Dockerfile's own comment grouped it under, no other justification found).
- `compose.yml`: `context: .` → `context: ./api` for both `api` and `api-prod` (with `dockerfile: api/Dockerfile` dropped — no longer needed once the context is `./api` itself), and the `env_file: ~/.novel-codex-secrets/claude-headless.env` block removed from both services (that file held `CLAUDE_CODE_OAUTH_TOKEN`/`AI_DRAFTING_ENABLED`, nothing else needed it).
- `api/Dockerfile`'s `COPY` paths reverted from `api/requirements.txt`/`api/` (accommodating the repo-root context) back to plain `requirements.txt`/`.` (correct once the context is `./api` again).

This is a bigger, more infrastructure-touching change than a typical "delete a dead Python file" pass, so it got a correspondingly heavier verification step below rather than being trusted on read-through alone.

### Verified

Backend suite: 279 passed, unchanged (confirms the agent's finding that `ai_draft` had zero test coverage — nothing to lose). `trunk check` on every changed file: clean (`api/Dockerfile`/`compose.yml` show 7 pre-existing, unrelated issues, no new ones). Final grep sweep for `ai_draft`/`AI_DRAFTING`/`AIDraftRequest`/`AIReviseRequest` across `api/`, `compose.yml`, `mcp-server/`, and `frontend/src`: zero hits anywhere. **Actually built the Docker image** with the new context (`docker build -f api/Dockerfile ./api`) rather than trusting the YAML/Dockerfile edits on read-through — succeeded cleanly, and a fresh container from that image imports `main` without error. The live running dev container (bind-mounted, not rebuilt) was separately confirmed via `pytest`/`import main` to keep working throughout, so the source-level changes were verified against the running system before the build-context change was verified against a fresh one.

## Open questions / follow-ups

- **Done**: the `selectinload` experiment — see "The selectinload experiment" above. Query count went from 1 → 3 → 12 (naive) to 1 → 2 → 4 (selection-set-aware eager loading), beating REST's flat 7 in every case.
- Whether the latency gap would actually open up at meaningfully larger tree sizes (10x the folders/documents) — untested here; case 4 only proves the query-count growth is real, not what it costs at scale.
- **Resolved, not left open**: the initial "REST spends ~194ms in app time, probably serialization" reading didn't hold up on repeat measurement (see the corrected write-up in the Server-Timing section) — real cost is ~10–20ms/request, dominated by SQLAlchemy's statement cache-key generation and hydrating all 165 folder+document objects in the project regardless of what's returned, not Pydantic. Whether that unconditional full-project eager load in `api/routes/lore_folders.py` is worth trimming (e.g., dropping the 3rd/4th selectinload level, since this project's real tree is only 2 levels deep) is a separate, low-urgency REST cleanup — ~10ms isn't costing anything today, not chased down further here.
- **File layout**: `schema.graphql` and `resolvers.py` are single files (now ~100 lines of SDL and ~380 lines of resolvers including all 8 mutations) — still one domain, so the earlier "split only once a second domain arrives" decision still holds; the file grew, but the reason to split hasn't changed. Same deferral as before.
- **Done**: the structured-logging `request_id` bug noticed while debugging the FTS delete issue — the log formatter (`api/main.py`) expected a `request_id` attribute on every record, set by the `add_request_id` middleware mutating a process-wide `logging.setLogRecordFactory` per request. Any log call outside an active request (background asyncio work, e.g. `resolvers.py`'s `_fire_and_forget` embedding calls, or app-startup logging) hit a record with no `request_id` at all, and the formatter's `%(request_id)s` raised `KeyError` — silently swallowed by Python logging's default error handling, meaning a real `logger.exception(...)` elsewhere could vanish with no trace. The global-factory-swap was also not concurrency-safe: two in-flight requests both mutated the same global, so a request's log calls could pick up a different request's id, and one request's `finally`-block revert could stomp on another's still-in-progress swap. Fixed by replacing the whole mechanism with a `contextvars.ContextVar` (per-asyncio-task, and copied into any child task spawned via `asyncio.create_task()` — so fire-and-forget background work still correctly attributes to the request that spawned it, even after that request has returned) read via `.get(default="-")`, so a log record always has _some_ `request_id` and the formatter can never `KeyError`. Verified live: reproduced the original crash (a log call with no active request, captured stderr, confirmed the "Logging error" swallow), confirmed it's gone post-fix, confirmed 5 concurrent simulated requests keep isolated ids under `asyncio.gather`, confirmed `X-Request-ID` still comes back correctly on a real HTTP request. Backend suite unaffected at 281 passed, `trunk check` clean.
- **Done**: REST retirement across the whole migration — see "Phase 11: REST retirement" above. No phases left.
- **Done**: the tool/query-surface audit broadened from "is `list_lore_folders` used" — see "Phase 13: Tool/query-surface audit" above. Two real findings fixed (`searchBooksByTitle`/`searchSeriesByTitle` duplicate resolvers removed; `get_character_with_books` folded into `get_character_details` via a new `Character.bookIds` field), one dead-code finding fixed along the way (`BookWithCharactersResponse`/`ChapterWithCharactersResponse`), and `list_lore_folders`/`get_lore_tree` re-examined and confirmed _not_ redundant (different payload shapes, not a superset relationship) — closing the structural half of the original question; real usage data remains unknowable without telemetry this project doesn't have.
