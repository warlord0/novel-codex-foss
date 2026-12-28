import { defineConfig } from "blume";

// Cloudflare Pages sets CF_PAGES=1 during every build on its platform.
// Server mode (the /mcp endpoint, the Try It CORS proxy) only makes sense
// self-hosted, where a live API is actually reachable at localhost -- a
// public static deploy has neither, so it drops both rather than ship a
// broken Try It button and an MCP endpoint nobody can use. Interactive
// testing there falls back to Swagger UI / the GraphQL Playground on
// whichever instance a reader is actually running.
const isStaticBuild = Boolean(process.env.CF_PAGES);

export default defineConfig({
  title: "Novel Codex",
  description: "A comprehensive novel writing management tool",
  theme: {
    accent: "lime",
    radius: "sm",
    mode: "system",
    fonts: {
      display: "inter",
      body: "inter",
      mono: "ibm-plex-mono",
    },
  },
  github: {
    owner: "warlord0",
    repo: "novel-codex-foss",
  },
  ...(isStaticBuild
    ? {}
    : {
        deployment: {
          output: "server",
          adapter: "node",
        },
        ai: {
          mcp: {
            enabled: true,
            route: "/mcp",
          },
        },
      }),
  openapi: {
    enabled: true,
    route: "/api-reference",
    spec: "./api/openapi.json",
    playground: isStaticBuild ? false : { proxy: true },
  },
  graphql: {
    enabled: true,
    route: "/graphql-reference",
    spec: "./api/graphql_app/schema.graphql",
    // Docker dev server (compose.yml's `api` service maps 8000 -> host
    // 8001) -- confirmed via `docker compose ps` that nothing listens on
    // host 8000 in this dev setup, so that address 502'd Try It with
    // "fetch failed". See api/export_openapi.py's `servers` for the REST
    // side, which supports both Docker (8001) and native (8000).
    endpoint: "http://localhost:8001/graphql",
    playground: isStaticBuild ? false : { proxy: true },
  },
  navigation: {
    tabs: [
      { label: "GraphQL", path: "/graphql-reference" },
      { label: "REST API", path: "/api-reference" },
    ],
  },
});
