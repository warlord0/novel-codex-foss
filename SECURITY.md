# Security

## Reporting a vulnerability

Please report it privately: open the repository's **Security** tab and choose
**Report a vulnerability**. Do not open a public issue, and do not include real
manuscript text, passwords or tokens. Say what you did, what happened and which
commit you were running.

This is a spare-time project, so there is no guaranteed response time. Fixes are made
on `main`; there are no maintained older releases.

## What Novel Codex protects

- **One owner.** A password (session cookie) or an API token is needed for all data:
  GraphQL, REST, uploads and the API docs. Only the frontend files, login and login
  status are open. There are no user accounts or per-user permissions, so anyone who
  has the password or a token can read and change everything.
- **Stored credentials** are hashes: scrypt for the password, SHA-256 for the token.
  An API token cannot change the password or create tokens.

## Running it safely

- **Use HTTPS** if it is reachable beyond your own machine. The app serves plain HTTP;
  put a reverse proxy in front of it. It is not designed to be exposed to the public
  internet: a VPN or private network is a better choice.
- **Login throttling is basic.** It counts failures per client address as the server
  sees it, so behind a proxy all visitors share one limit, and it resets on restart.
- **The first-start password is written to the container log.** Change it under
  **Account**.
- **Your writing is not encrypted at rest.** Protect the data volume and backups as you
  would the manuscripts themselves; backups also contain the password hash.
- **Optional services:** chapter and lore text is sent to whatever `OLLAMA_BASE_URL`
  and `LANGUAGETOOL_URL` point to. Only point them at servers you trust.
- **MCP:** an assistant using the API token can read and change your projects.
