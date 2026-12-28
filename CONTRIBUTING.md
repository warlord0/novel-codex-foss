# Contributing to Novel Codex

Bug reports, fixes and improvements are welcome. Novel Codex is a tool for one
writer, run on their own machine, and it stays deliberately small. **Open an issue
before starting anything large**, so you don't build something that won't be merged.

Please do not report security problems in an issue; see [SECURITY.md](SECURITY.md).

## Set up

You need Docker with Compose v2.

```bash
git clone <your fork>
cd novel-codex
git config core.hooksPath .githooks   # blocks accidental commits to main
docker compose -f compose.dev.yml --profile dev up -d
docker compose -f compose.dev.yml --profile dev logs api   # first-start password
```

The frontend is at <http://localhost:5173> and the API at <http://localhost:8001>.
[Development setup](docs/development/setup.md) has the detail, including running
without Docker.

## Check your change

```bash
dc() { docker compose -f compose.dev.yml --profile dev run --rm --no-deps "$@"; }
dc api pytest
dc mcp-server pytest
dc frontend-dev npx svelte-check
dc frontend-dev npm run lint
trunk check   # linting and formatting, including Python (ruff) and Prettier
```

[Trunk](https://docs.trunk.io/cli) is the formatting authority. There are no
frontend tests yet, so say in the pull request what you tried in the browser.

## Conventions

- **Python:** type everything, avoid `Any`, lines up to 100 characters.
- **Frontend:** Svelte 5 runes and TypeScript, no `any`. Use the app's own dialog
  components, not `alert` or `confirm`.
- **API:** GraphQL is the primary API. REST is kept for uploads, search, exports,
  backups and login.
- **Database:** SQLite only. Schema changes need an Alembic migration
  (`alembic revision -m "..."`, run in the API container); the app does not create
  tables itself, and `tests/test_migrations.py` fails if models and migrations differ.
- **Replace, don't duplicate:** change code in place and delete what you replace. No
  `ThingV2` files or commented-out blocks.
- **Lint suppressions:** narrowest scope (one line), with a reason.

## Pull requests

- Branch from `main` (`feature/…`, `fix/…`, `docs/…`).
- Add a test for new behaviour and for each bug fix.
- Update the docs in the same pull request as any change to setup, configuration or
  behaviour, and add a line to `CHANGELOG.md`.
- Explain what changed, why, and how you checked it.
- Never include real manuscripts, `.env` files or databases in a commit, issue or
  test.

## Licence

Novel Codex is licensed under the
[GNU Affero General Public License v3.0 or later](LICENSE). By submitting a
contribution you agree that:

1. your contribution is licensed under the AGPL-3.0-or-later;
2. you also grant Warlord, the maintainer, a perpetual, worldwide,
   non-exclusive, royalty-free and irrevocable licence to use, modify, sublicense and
   distribute your contribution under other terms, including commercial ones;
3. you wrote it, or otherwise have the right to grant both of the above.

You keep the copyright in your contribution, and the AGPL release of it stays
available to everyone. If you can't agree to point 2, please say so in an issue
before writing any code.
