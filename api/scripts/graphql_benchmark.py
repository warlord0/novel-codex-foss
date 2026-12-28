"""Benchmark GraphQL vs REST for the Lore POC (see the "Benchmarking plan"
section of archive/graphql-poc-proposal.md).

Run inside the API container, against the already-running dev server:
    python scripts/graphql_benchmark.py [--project-id 1] [--runs 20]

Requires IS_DEV (the /graphql mount, /ping, and /debug/query-count/* are
all dev-only -- see api/main.py). Not meant to run against api-prod.

For each of the three cases from the proposal doc, this resets the SQL
query counter, fires the REST call and the GraphQL call `--runs` times
each, and reports: min/median wall-clock time and the SQL query count
(query count is deterministic across runs for these cases, so it's read
once rather than per-run).
"""

import argparse
import statistics
import sys
import time
from collections.abc import Callable

import httpx

BASE_URL = "http://localhost:8000"


def reset_query_count(client: httpx.Client) -> None:
    client.post(f"{BASE_URL}/debug/query-count/reset").raise_for_status()


def read_query_count(client: httpx.Client) -> int:
    response = client.get(f"{BASE_URL}/debug/query-count")
    response.raise_for_status()
    return int(response.json()["count"])


def time_calls(
    client: httpx.Client, make_request: Callable[[], httpx.Response], runs: int
) -> list[float]:
    durations = []
    for _ in range(runs):
        start = time.perf_counter()
        response = make_request()
        response.raise_for_status()
        durations.append(time.perf_counter() - start)
    return durations


def report(label: str, durations: list[float], total_queries: int, runs: int) -> None:
    # total_queries accumulates across all `runs` calls (the counter is only
    # reset once, before the loop) -- report per-request, the number that's
    # actually comparable between REST and GraphQL.
    print(
        f"{label:<40} min={min(durations) * 1000:7.2f}ms  "
        f"median={statistics.median(durations) * 1000:7.2f}ms  "
        f"queries/request={total_queries / runs:.1f}"
    )


def run_case(
    client: httpx.Client,
    name: str,
    rest_request: Callable[[], httpx.Response],
    graphql_query: str,
    runs: int,
) -> None:
    print(f"\n== {name} ==")

    reset_query_count(client)
    rest_durations = time_calls(client, rest_request, runs)
    rest_queries = read_query_count(client)
    report("REST", rest_durations, rest_queries, runs)

    reset_query_count(client)
    graphql_durations = time_calls(
        client,
        lambda: client.post(f"{BASE_URL}/graphql/", json={"query": graphql_query}),
        runs,
    )
    graphql_queries = read_query_count(client)
    report("GraphQL", graphql_durations, graphql_queries, runs)

    ratio = statistics.median(graphql_durations) / statistics.median(rest_durations)
    print(f"{'GraphQL / REST (median)':<40} {ratio:.2f}x")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-id", type=int, default=1)
    parser.add_argument("--runs", type=int, default=20)
    args = parser.parse_args()

    with httpx.Client(timeout=10.0) as client:
        try:
            client.get(f"{BASE_URL}/ping").raise_for_status()
        except httpx.HTTPError as exc:
            print(f"Server not reachable at {BASE_URL} (is IS_DEV set?): {exc}", file=sys.stderr)
            raise SystemExit(1) from exc

        run_case(
            client,
            "Case 1: scalar baseline (ping)",
            lambda: client.get(f"{BASE_URL}/ping"),
            "{ ping }",
            args.runs,
        )

        run_case(
            client,
            "Case 2: flat list, no nesting (loreFolders, id+name only)",
            lambda: client.get(
                f"{BASE_URL}/api/v1/lore-folders/", params={"project_id": args.project_id}
            ),
            f"{{ loreFolders(projectId: {args.project_id}) {{ id name }} }}",
            args.runs,
        )

        run_case(
            client,
            "Case 3: nested relation (loreFolders + documents)",
            lambda: client.get(
                f"{BASE_URL}/api/v1/lore-folders/", params={"project_id": args.project_id}
            ),
            f"{{ loreFolders(projectId: {args.project_id}) {{ id name documents {{ id title }} }} }}",
            args.runs,
        )

        # Case 3 only exercises the root level (2 folders here) -- too
        # shallow to show N+1 actually compounding. This walks a second
        # level (each root folder's subfolders + each subfolder's own
        # documents) so the naive resolver's per-folder query pattern has
        # enough fan-out to demonstrate linear-in-tree-size growth, which
        # is what the proposal doc's exit criteria is actually checking for.
        run_case(
            client,
            "Case 4: two levels deep (subfolders + their documents)",
            lambda: client.get(
                f"{BASE_URL}/api/v1/lore-folders/", params={"project_id": args.project_id}
            ),
            f"""{{ loreFolders(projectId: {args.project_id}) {{
                id name documents {{ id title }}
                subfolders {{ id name documents {{ id title }} }}
            }} }}""",
            args.runs,
        )

        # Cases 5-7: Project + Book (Phase 6 -- see the proposal doc's
        # "Phase 6: Project + Series + Book" section). Unlike Lore's tree,
        # these are flat, one-hop relations -- no N+1 trap to demonstrate,
        # so the interesting question here is different: does
        # unconditionally eager-loading Book.project/Book.series on every
        # books query (rather than Lore's selection-set-aware conditional
        # selectinload) cost anything measurable, even when a query doesn't
        # select those fields at all?

        run_case(
            client,
            "Case 5: Projects list, flat (id+title only)",
            lambda: client.get(f"{BASE_URL}/api/v1/projects/"),
            "{ projects { id title } }",
            args.runs,
        )

        run_case(
            client,
            "Case 6: Books list, id+title only (Book.project/.series eager-loaded regardless, unused)",
            lambda: client.get(f"{BASE_URL}/api/v1/books/", params={"project_id": args.project_id}),
            f"{{ books(projectId: {args.project_id}) {{ id title }} }}",
            args.runs,
        )

        run_case(
            client,
            "Case 7: Books list, full REST-equivalent shape (+ seriesTitle join)",
            lambda: client.get(f"{BASE_URL}/api/v1/books/", params={"project_id": args.project_id}),
            f"""{{ books(projectId: {args.project_id}) {{
                id title synopsis dedication wordCount seriesId seriesNumber seriesTitle
                coverImage coverImageThumbnail coverX coverY coverZoom asin isbn goodreadsId
                publishedDate publishToWeb ageRating genres createdAt updatedAt
            }} }}""",
            args.runs,
        )


if __name__ == "__main__":
    main()
