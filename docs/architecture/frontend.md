---
title: "Frontend Architecture"
---

The Novel Codex frontend is a Svelte 5 single-page application built with Vite, using TypeScript throughout.

## Technology Stack

| Component      | Technology            | Purpose                               |
| -------------- | --------------------- | ------------------------------------- |
| **Framework**  | Svelte 5 + TypeScript | Reactive components, compile-time JS  |
| **Build Tool** | Vite                  | Dev server (HMR) and production build |
| **Styling**    | TailwindCSS + DaisyUI | Utility-first CSS, 30+ themes         |
| **Markdown**   | Marked                | Rendering markdown content            |
| **Editor**     | Tiny Markdown Editor  | Lightweight markdown editing          |

## Project Structure

```text
frontend/src/
├── components/                     # Svelte components
│   ├── pages/
│   │   ├── ProjectsPage.svelte     # Novel/series browser
│   │   └── PlannerPage.svelte      # Main writing workspace
│   ├── PlannerPage/                # PlannerPage sub-components
│   │   ├── ChaptersTab.svelte
│   │   ├── CharactersTab.svelte
│   │   ├── LoreTab.svelte
│   │   ├── LoreSidebar.svelte
│   │   ├── FolderItem.svelte
│   │   ├── FolderEditInput.svelte
│   │   └── FolderActionsDropdown.svelte
│   ├── BookModal.svelte
│   ├── SeriesModal.svelte
│   ├── ProjectsModal.svelte
│   ├── ContentModal.svelte         # Chapter / lore read+edit
│   ├── ChapterCard.svelte
│   ├── CharacterCard.svelte
│   ├── NovelCard.svelte
│   ├── NovelListItem.svelte
│   ├── TagInput.svelte
│   ├── ThemeSelector.svelte
│   ├── ConfirmModal.svelte
│   └── ...
├── js/
│   ├── api/                        # API client modules
│   │   ├── client.ts               # Base HTTP client (retry, error handling)
│   │   ├── books.ts
│   │   ├── chapters.ts
│   │   ├── characters.ts
│   │   ├── series.ts
│   │   ├── projects.ts
│   │   ├── tags.ts
│   │   ├── lore-documents.ts
│   │   ├── lore-folders.ts
│   │   ├── exports.ts
│   │   └── index.ts
│   ├── state/
│   │   └── app-state.svelte.ts       # Global app state ($state)
│   ├── utils/
│   │   ├── dom.ts
│   │   ├── text.ts
│   │   └── validators.ts
│   ├── config.ts                   # App configuration
│   ├── router.ts                   # Hash-based routing
│   └── main.ts                     # Entry point — mounts page components
├── utils/
│   ├── formatting.ts               # formatWordCount, stripMarkdown
│   └── characterHelpers.ts
├── types/                          # Shared TypeScript type definitions
├── css/
│   └── main.css                    # Tailwind imports and custom styles
└── index.html
```

## Architecture Patterns

### 1. Hash-Based Routing

Client-side routing with no server configuration required.

**Implementation:** `frontend/src/js/router.ts`

Routes map hash patterns to Svelte page components mounted via `mount()`:

```typescript
import { mount } from "svelte";
import ProjectsPage from "../components/pages/ProjectsPage.svelte";

mount(ProjectsPage, { target: appEl, props: { projectId } });
```

### 2. Svelte Stores for Shared State

Global reactive state lives in one `$state` object. Components read fields directly, and assignments propagate through `$derived` and templates.

**Implementation:** `frontend/src/js/state/app-state.svelte.ts`

```typescript
export const appState = $state({ theme: "light" });
```

### 3. Component Hierarchy

Page components (`ProjectsPage`, `PlannerPage`) own data-fetching and state. Child components receive data as props and emit events upward — no child reaches past its parent for data.

### 4. API Client Layer

All HTTP requests go through `src/js/api/client.ts`, which handles:

- Automatic retry (3× with exponential backoff) for network errors and 5xx responses
- Global error notifications for unhandled failures
- Request ID headers for backend correlation

Per-resource modules (e.g. `books.ts`) export typed functions:

```typescript
import { getBooks, createBook } from "../js/api/books.ts";

const books = await getBooks({ project_id: 1 });
```

### 5. Shared Utilities

`src/utils/formatting.ts` centralises functions used across multiple components:

- `formatWordCount(n)` — `"1.5k words"` formatting
- `stripMarkdown(text)` — plain-text preview from markdown

## Key Features

### Markdown Editing

Tiny Markdown Editor is used for chapter content, lore documents, and character descriptions. `ContentModal` handles both read and edit modes with search-highlight and prev/next navigation.

### Theme Support

`ThemeSelector.svelte` lets users switch between 30+ DaisyUI themes. The selected theme is persisted in `localStorage`.

### Image Uploads

Book cover and character portrait uploads with:

- Client and server-side validation (10MB, jpg/png/webp)
- Interactive pan/zoom editor — drag to reposition, scroll to zoom
- Position stored as `x`, `y`, `zoom` fields and applied when rendering thumbnails

### Lore Folder Tree

`LoreSidebar` renders a recursive `FolderItem` hierarchy (up to 4 levels deep). Drag-and-drop moves documents and folders; a confirmation modal guards accidental moves.

## Build Process

### Development

```bash
npm run dev    # Vite dev server with HMR on http://localhost:5173
```

### Production

```bash
npm run build  # Output to frontend/dist/ — minified, hashed, tree-shaken
```

### Linting & Formatting

```bash
npm run lint          # ESLint
npm run lint:fix      # ESLint auto-fix
npm run format        # Prettier
npm run format:check  # Prettier check
```

## Styling

TailwindCSS utility classes with DaisyUI component layer. Use `oklch()` (not `hsl()`) when referencing DaisyUI colour variables directly in CSS:

```css
background: oklch(var(--b2));
```

For floating elements that need to escape stacking contexts, append to `document.body` on `onMount`.

## Browser Support

Chrome/Edge 90+, Firefox 88+, Safari 14+.

## Next Steps

- [API Reference](api) - Backend endpoints
- [Development Setup](../development/setup)
