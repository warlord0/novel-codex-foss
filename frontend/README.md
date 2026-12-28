# Novel Codex - Frontend

A modern, responsive web application for managing novel writing projects, series, books, characters, chapters, and lore.

## Tech Stack

- **Svelte 5 + TypeScript** — component framework with reactive state
- **Vite** — build tool and dev server
- **TailwindCSS + DaisyUI** — styling and theming (30+ themes)
- **Nginx** — serves static files in production
- **Docker** — containerisation

## Project Structure

```text
frontend/
├── docker/
│   └── nginx.conf                  # Nginx configuration
├── src/
│   ├── components/                 # Svelte components
│   │   ├── pages/
│   │   │   ├── ProjectsPage.svelte
│   │   │   └── PlannerPage.svelte
│   │   ├── PlannerPage/            # PlannerPage sub-components
│   │   │   ├── ChaptersTab.svelte
│   │   │   ├── CharactersTab.svelte
│   │   │   ├── LoreTab.svelte
│   │   │   ├── LoreSidebar.svelte
│   │   │   ├── FolderItem.svelte
│   │   │   ├── FolderEditInput.svelte
│   │   │   └── FolderActionsDropdown.svelte
│   │   ├── BookModal.svelte
│   │   ├── SeriesModal.svelte
│   │   ├── ProjectsModal.svelte
│   │   ├── ContentModal.svelte
│   │   ├── ChapterCard.svelte
│   │   ├── CharacterCard.svelte
│   │   ├── NovelCard.svelte
│   │   ├── NovelListItem.svelte
│   │   ├── TagInput.svelte
│   │   ├── ThemeSelector.svelte
│   │   ├── ConfirmModal.svelte
│   │   └── ...
│   ├── js/
│   │   ├── api/                    # API client modules
│   │   │   ├── client.ts           # Base API client (retry, error handling)
│   │   │   ├── books.ts
│   │   │   ├── chapters.ts
│   │   │   ├── characters.ts
│   │   │   ├── series.ts
│   │   │   ├── projects.ts
│   │   │   ├── tags.ts
│   │   │   ├── lore-documents.ts
│   │   │   ├── lore-folders.ts
│   │   │   ├── exports.ts
│   │   │   └── index.ts
│   │   ├── state/
│   │   │   └── app-state.svelte.ts   # Global app state ($state)
│   │   ├── utils/
│   │   │   ├── dom.ts
│   │   │   ├── text.ts
│   │   │   └── validators.ts
│   │   ├── config.ts               # App configuration
│   │   ├── router.ts               # Hash-based routing
│   │   └── main.ts                 # App entry point
│   ├── utils/
│   │   ├── formatting.ts           # Shared: formatWordCount, getContrastColor, stripMarkdown
│   │   └── characterHelpers.ts
│   ├── types/                      # TypeScript type definitions
│   ├── css/
│   │   └── main.css                # Tailwind v4 CSS-first config (themes, plugins) + custom styles
│   └── assets/
├── index.html
├── vite.config.cjs
├── svelte.config.js
├── tsconfig.json
└── package.json
```

## Development Setup

### Prerequisites

- Node.js 18+ and npm
- Docker and Docker Compose (for containerised deployment)

### Local Development

1. Install dependencies:

```bash
npm install
```

2. Start the Vite dev server (with HMR):

```bash
npm run dev
```

3. Open browser to `http://localhost:5173`

### Building for Production

```bash
npm run build
```

### Preview Production Build

```bash
npm run preview
```

## Linting & Formatting

```bash
npm run lint          # ESLint check
npm run lint:fix      # ESLint auto-fix
npm run format        # Prettier format
npm run format:check  # Prettier check only
```

## Docker Deployment

```bash
docker build -t novel-codex-frontend .
```

Or via docker-compose (see root `compose.yml`).

## Configuration

Edit `src/js/config.ts` to change API base URL and upload limits. In production, set `VITE_API_URL` in the environment (see `.env.example`).

## Routing

Hash-based routing — routes map to Svelte page components mounted via `router.ts`.

## API Integration

All API calls go through `src/js/api/client.ts`, which handles retries (3× with exponential backoff) and error notifications. Import directly from the relevant module:

```typescript
import { getBooks, createBook } from "../js/api/books.ts";
```

## Theming

DaisyUI themes — users switch via the `ThemeSelector` component in the navbar; selection is persisted in `localStorage`.

## Image Uploads

- Book cover and character portrait uploads supported
- Max size: 10MB; allowed formats: JPG, PNG, WebP
- Cover and portrait images support pan/zoom positioning (stored as `x`, `y`, `zoom` fields)
