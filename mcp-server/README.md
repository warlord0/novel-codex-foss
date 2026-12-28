# Novel Codex MCP Server

MCP (Model Context Protocol) server that provides Claude Code with direct access to your Novel Codex worldbuilding database while you write.

## Features

The MCP server provides Claude Code with these capabilities:

### Character Management

- **search_characters** - Search and browse characters by project
- **get_character_details** - Get complete character information including aliases, descriptions, and the books they appear in
- **find_characters_in_text** - Intelligent character detection in prose

### Book & Chapter Management

- **list_books** - Browse books with metadata, word counts, and series info
- **get_book_details** - Detailed information about a specific book
- **list_chapters** - List chapters with previews (first 150 characters)
- **get_chapter_content** - Read full chapter text
- **get_chapter_characters** - See which characters appear in a chapter
- **get_book_characters** - Get the full cast of a book

### Worldbuilding & Lore

- **search_lore_documents** - Search worldbuilding notes and documents
- **get_lore_document** - Read detailed lore documents
- **list_lore_folders** - Browse the hierarchical lore folder structure
- **get_lore_tree** - Get the full lore hierarchy in one call
- **browse_lore_folder** - List the documents in one folder
- **search_lore_text** - Fuzzy text search across lore titles and content

### Project Management

- **list_projects** - List all available writing projects

### Writing Into the Codex (write tools)

All writes go through the REST API, so the FTS and semantic indexes refresh
automatically and the database history triggers snapshot the previous version
of anything updated — AI edits are reversible from the app's History UI.

- **create_chapter** - File drafted prose as a new chapter (sequence auto-appends, word count computed)
- **update_chapter_content** - Replace a chapter's content/title (previous version snapshotted)
- **delete_chapter** - Delete a chapter (requires its exact title and updated_at)
- **edit_chapter_content** - Patch a chapter with exact-match edits / insert_after / append instead of a full rewrite
- **create_lore_folder** - Create (optionally nested) lore folders, e.g. `Chapter Guides/Book 2`
- **create_lore_document** - Crystallise ideas into searchable lore/reference documents
- **update_lore_document** - Update guides and notes (previous version snapshotted)
- **edit_lore_document** - Patch a lore document with exact-match edits / insert_after / append instead of a full rewrite
- **create_character** - Bring a character to life as a searchable profile (optionally linked to a book)
- **update_character** - Update a profile; unspecified fields preserved (previous version snapshotted)

Update tools accept `expected_updated_at` (the `updated_at` from your last
read). If the item changed since — for example the author saved from the
editor — the write is rejected with a conflict so newer work is never
clobbered. Always pass it.

## Quick start

You need the Novel Codex API running (`docker compose up -d` in the repository root
serves it at <http://localhost:8000>) and [uv](https://docs.astral.sh/uv/) installed.
The MCP server is a small Python package that talks to the API over HTTP, so it
runs on your machine with no container of its own:

Create an API token in the web app (**Account > API token**) and pass it in:

```bash
claude mcp add novel-codex \
  -e NOVEL_CODEX_URL=http://localhost:8000 \
  -e NOVEL_CODEX_API_TOKEN=nc_... \
  -- uvx --from /path/to/novel-codex/mcp-server novel-codex-mcp
```

Any MCP client that can launch a stdio command works the same way: the command
is `uvx --from <path to this folder> novel-codex-mcp`.

| Variable                | Default                 | Purpose                                                                   |
| ----------------------- | ----------------------- | ------------------------------------------------------------------------- |
| `NOVEL_CODEX_URL`       | `http://localhost:8000` | Where the API runs                                                        |
| `NOVEL_CODEX_API_TOKEN` | (none)                  | Sent as `Authorization: Bearer ...`; the API refuses requests without one |

## Development setup (Docker)

The repository's own dev stack instead runs the server in a container that Claude Code reaches with `docker exec`:

The MCP server runs in a Docker container alongside your Novel Codex API:

```text
┌─────────────────┐
│    VSCodium     │  Your editor on host
│  (your files)   │
└────────┬────────┘
         │
         ↓
┌─────────────────┐
│   Claude Code   │  AI assistant (your API key) on host
│   (Ctrl+Esc)    │
└────────┬────────┘
         │ docker exec (stdio)
         ↓
┌─────────────────┐
│   MCP Server    │  Container: novel-codex-mcp
│   (Python)      │
└────────┬────────┘
         │ HTTP via Docker network
         ↓
┌─────────────────┐
│ Novel Codex API │  Container: novel-codex-api-1
│  (port 8000)    │
└─────────────────┘
```

### Code layout

```text
mcp-server/novel_codex_mcp/
├── server.py          # Entry point: registers tools and routes calls to handlers
├── tools.py           # Tool definitions, grouped by domain and sorted alphabetically
├── utils.py           # api_call / graphql_call, GraphQL-to-REST mappers, preview and paging helpers
└── handlers/          # One module per domain: characters, books, lore, batch, simple,
                       # temporal, write, search, name_registry
```

`handlers/search.py` builds the nine FTS, semantic, and hybrid search handlers from one factory. New domains get a new `handlers/` module rather than growing an existing one.

## Docker dev stack setup

### Prerequisites

1. **Docker and Docker Compose** installed
2. **Claude Code** CLI installed
3. **Novel Codex** project cloned

### Installation

1. **Start all services including MCP server:**

```bash
cd novel-codex
docker compose -f compose.dev.yml --profile dev up -d
```

This starts:

- `novel-codex-api-1` - Your FastAPI backend
- `novel-codex-mcp` - The MCP server
- `frontend-dev` - Your frontend (optional)

2. **Verify MCP container is running:**

```bash
docker compose -f compose.dev.yml ps
```

You should see `novel-codex-mcp` with status "Up".

3. **Configure Claude Code:**

#### Method 1: Using Claude Code CLI (Recommended)

```bash
claude
# Then type:
/mcp
```

In the MCP configuration interface, add:

- **Server name:** `novel-codex`
- **Command:** `docker`
- **Args:** `exec -i novel-codex-mcp python -m novel_codex_mcp.server`

#### Method 2: Direct config file edit

Edit `~/.codex/config.toml`:

```toml
[mcp_servers.novel-codex]
command = "docker"
args = ["exec", "-i", "novel-codex-mcp", "python", "-m", "novel_codex_mcp.server"]
```

Save and exit.

4. **Restart Claude Code** to load the new MCP server

## Response size controls

Tool responses are kept small by default, so browsing does not fill the context window. Fetch full content only when you need it.

- **Summaries:** `search_characters` and `get_characters_batch` return only `id`, `name`, and `project_id` by default (`summary_only`, default `true`). `get_character_details` returns the full record.
- **Previews:** `search_lore_documents` returns the first 500 characters by default (`preview_only`, default `true`).
- **Metadata only:** `get_lore_document` and `get_chapter_content` accept `include_content=false` to skip the full text.
- **Field selection:** `fields=[...]` returns only the named fields and overrides `summary_only`.
- **Batches:** `get_characters_batch` and `get_lore_documents_batch` fetch several items in one call.
- **Paging:** list tools return a `pagination` block with `skip`, `limit`, `returned`, and `has_more`. Search tools default to 20 results, `list_chapters` to 50, and `list_books` to 100. The maximum is 100.

## Usage

Once configured, Claude Code can automatically access your Novel Codex data. Simply ask naturally:

### Example Queries

**Character Research:**

```text
"Who are the main characters in project 1?"
"Get details for character ID 5"
"Find all books where character Sarah appears"
"Which characters are mentioned in this paragraph?" [with selected text]
```

**Chapter & Book Queries:**

```text
"List all chapters in book 3"
"Show me the content of chapter 12"
"What's the word count of book 2?"
"Which characters appear in chapter 5?"
```

**Worldbuilding:**

```text
"Search lore documents about magic systems"
"Show me the lore document about the Kingdom of Eldoria"
"List all lore folders in project 1"
```

**Continuity Checking:**

```text
"In Chapter 15, Sarah travels from London to Moscow.
 Did she do this before in the series? How long did it take?"
```

Claude Code will automatically:

1. Recognize when it needs Novel Codex data
2. Call the appropriate MCP tools via docker exec
3. Retrieve the information from the API container
4. Provide context-aware answers

## Testing

To verify the MCP server is working:

1. **Check containers are running:**

```bash
docker compose -f compose.dev.yml ps
```

Both `novel-codex-api-1` and `novel-codex-mcp` should be "Up".

2. **Test API connectivity from MCP container:**

```bash
docker exec novel-codex-mcp curl -s http://api:8000/api/v1/projects/
```

Should return JSON with your projects.

3. **Test MCP server directly:**

```bash
docker exec -i novel-codex-mcp python -m novel_codex_mcp.server << 'EOF'
{"jsonrpc": "2.0", "method": "initialize", "params": {}, "id": 1}
EOF
```

Should return MCP initialization response.

4. **Start Claude Code and check MCP tools:**

```bash
claude
/mcp
```

You should see `novel-codex` in the list of available servers.

5. **Test a query:**

```text
"List all projects in my Novel Codex"
```

Claude should automatically call the `list_projects` tool and show results.

## Troubleshooting

### "novel-codex-mcp container not found"

**Problem:** MCP container isn't running

**Solutions:**

```bash
# Start all dev services
docker compose -f compose.dev.yml --profile dev up -d

# Check status
docker compose -f compose.dev.yml ps

# View logs if container exited
docker compose -f compose.dev.yml logs mcp-server
```

### "Could not connect to Novel Codex API"

**Problem:** MCP server can't reach the API container

**Solutions:**

```bash
# Check both containers are running
docker compose -f compose.dev.yml ps

# Test container networking
docker exec novel-codex-mcp ping -c 1 api

# Check API is responding
docker exec novel-codex-mcp curl http://api:8000/api/v1/projects/

# Restart services
docker compose -f compose.dev.yml restart mcp-server api
```

### "novel-codex not found in /mcp"

**Problem:** Claude Code hasn't loaded the MCP server

**Solutions:**

- Check `~/.codex/config.toml` has the correct configuration
- Verify docker command works: `docker exec -i novel-codex-mcp python -m novel_codex_mcp.server`
- Restart Claude Code completely
- Check Claude Code logs: `~/.codex/logs/`

### "Error executing tool"

**Problem:** MCP server is running but API calls fail

**Solutions:**

```bash
# Check API container logs
docker compose -f compose.dev.yml logs api

# Test API directly
curl http://localhost:8001/api/v1/projects/

# Restart both services
docker compose -f compose.dev.yml restart api mcp-server
```

## Development

### Modifying the MCP Server

The MCP server code is mounted as a volume, so changes are reflected immediately:

1. **Edit** [novel_codex_mcp/server.py](novel_codex_mcp/server.py)
2. **Restart the container:**

```bash
docker compose -f compose.dev.yml restart mcp-server
```

3. **Restart Claude Code** to reload the connection

### Viewing Logs

```bash
# MCP server logs
docker compose -f compose.dev.yml logs -f mcp-server

# API logs
docker compose -f compose.dev.yml logs -f api

# All logs
docker compose -f compose.dev.yml logs -f
```

### Adding New Tools

To add a new tool:

1. Edit [novel_codex_mcp/server.py](novel_codex_mcp/server.py)
2. Add tool definition to `list_tools()` function
3. Add handler in `call_tool()` function
4. Restart container: `docker compose -f compose.dev.yml restart mcp-server`
5. Restart Claude Code

Example:

```python
# In list_tools():
Tool(
    name="get_plot_summary",
    description="Get plot summary for a book",
    inputSchema={
        "type": "object",
        "properties": {
            "book_id": {"type": "integer", "description": "The book ID"},
        },
        "required": ["book_id"],
    },
)

# In call_tool():
elif name == "get_plot_summary":
    book_id = arguments["book_id"]
    result = await api_call(f"/books/{book_id}/plot")
```

### Rebuilding the Container

If you change dependencies in [pyproject.toml](pyproject.toml):

```bash
docker compose -f compose.dev.yml build mcp-server
docker compose -f compose.dev.yml up -d mcp-server
```

## VSCodium Integration

To use with VSCodium:

1. **Ensure containers are running:**

```bash
docker compose -f compose.dev.yml --profile dev up -d
```

2. **Open VSCodium** and open your Novel Codex project

3. **Open integrated terminal** (Ctrl+`)

4. **Start Claude Code from terminal:**

```bash
claude
```

5. **Use Claude Code normally:**

- Press `Ctrl+Esc` to summon Claude
- Ask questions naturally about your Novel Codex data
- Claude will automatically use MCP tools when needed via docker exec

## Configuration Options

### Environment Variables

Set in [compose.dev.yml](../compose.dev.yml) under the `mcp-server` service
(the Quick start table lists them all):

- `NOVEL_CODEX_URL` - API address (`http://api:8000` inside the dev network)

### Changing API Timeout

Default timeout is 10 seconds. To change, edit [server.py:30](novel_codex_mcp/server.py#L30):

```python
async with httpx.AsyncClient(timeout=30.0) as client:  # 30 second timeout
```

Then restart: `docker compose -f compose.dev.yml restart mcp-server`

## Production Considerations

This setup is designed for **local development only**:

- MCP server runs with stdin/tty for docker exec
- Source code is mounted as volumes for live updates
- The API token is passed to the container through `NOVEL_CODEX_API_TOKEN` (set it in `.env` before `up`)
- SQLite database in API container

For production use, you would need:

- PostgreSQL instead of SQLite
- Secure networking between services
- Non-development Docker images

## Support

- **Novel Codex Issues:** [GitHub Issues](https://github.com/warlord0/novel-codex-foss/issues)
- **MCP Protocol:** [MCP Documentation](https://modelcontextprotocol.io)
- **Claude Code:** [Claude Code Docs](https://docs.claude.com/en/docs/claude-code)

## License

MIT - Same as Novel Codex parent project
