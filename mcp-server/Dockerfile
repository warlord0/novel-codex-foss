FROM python:3.13-slim

WORKDIR /app

# Install uv for faster dependency management
# trunk-ignore(hadolint/DL3013)
RUN pip install --no-cache-dir uv

# Copy project files
COPY pyproject.toml ./
COPY novel_codex_mcp ./novel_codex_mcp/

# Install dependencies (pytest and mutmut for the dev-profile test runs)
# Create a non-root user
RUN uv pip install --system -e . pytest "mutmut>=3.9.0" \
  && groupadd -r mcpuser && useradd -r -g mcpuser mcpuser
USER mcpuser

# The MCP server communicates via stdio
# Claude Code connects via docker exec, so we keep the container alive
# The compose.yml overrides this with a keep-alive command
CMD ["tail", "-f", "/dev/null"]
