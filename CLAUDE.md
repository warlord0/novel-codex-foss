# Claude Code Development Reference

Quick reference for patterns and gotchas in this codebase.

## Type Safety

**FastAPI Query params:** Use `Annotated` not defaults

```python
query: Annotated[str, Query(description="...")],
optional: Annotated[int | None, Query(description="...")] = None,
```

**Response lists:** Use Pydantic models, not `Any`

```python
response: list[schemas.ModelResponse] = []
for item in items:
    response.append(schemas.ModelResponse.model_validate(item_dict))
```

**Model updates:** Use explicit field checks, not `setattr()` loops

```python
if schema.field is not None:
    db_model.field = schema.field
```

**SQLAlchemy query results:** Use `cast()` for tuple unpacking to avoid `Any`

```python
from typing import cast

for row in query.all():
    book = cast(Book, row[0])
    series_title = cast(str | None, row[1])
```

**Complex functions:** Extract logic into helpers to reduce cognitive complexity (limit: 15)

```python
# Extract complex nested logic into separate functions
def helper_function(db: Session, ...):
    # Complex logic here
    pass
```

**Avoid using Any:** No explicit use of Any

The purpose of type safety seems to be diluted if we use any. So avoid linting/QA issues like "eslint/@typescript-eslint/no-explicit-any"

## FastAPI Routes

**Route order matters:** Specific routes BEFORE parameterized ones

```python
@router.get("/search")      # Must be first
@router.get("/{item_id}")   # After specific routes
```

**Search endpoints:** Dedicated `/search` endpoints, not query params on list routes

## Database

**Filtering by parent:** Use joins

```python
db.query(Chapter).join(Book).filter(Book.project_id == project_id)
```

## Avoid

- `# pyright: ignore` for fixable issues
- `model_dump()` + `setattr()` loops (use explicit field updates)
- Using `Any` type (use Pydantic models or TypedDict instead)
- Functions with cognitive complexity > 15 (extract helpers)
- Assuming route order doesn't matter in FastAPI

## TypeScript / Frontend Type Safety

**Never use `any` — use precise types instead:**

```typescript
// BAD
function debounce<T extends (...args: any[]) => any>(fn: T): T;
const data: Record<string, any> = {};

// GOOD
function debounce<T extends (..._args: unknown[]) => unknown>(fn: T): T;
const data: Record<string, number | string | boolean> = {};
```

**Array index access (`noUncheckedIndexedAccess` is enabled):**

```typescript
// BAD — arr[i] is T | undefined, TypeScript will complain
const item = arr[i];
item.property; // Error: possibly undefined

// GOOD — use ! when you know it's in bounds (inside length check)
const item = arr[i]!;
// OR use for...of to avoid indexing entirely
for (const item of arr) { ... }
```

**Generic constraints in type positions — prefix unused rest params with `_`:**

```typescript
// BAD — ESLint flags 'args' as unused in type-level positions
type Handler = (...args: unknown[]) => void;

// GOOD — use _ prefix in generic constraint rest params
function wrap<T extends (..._args: unknown[]) => unknown>(fn: T): T;
```

**Disable `no-undef` for `.ts` files in ESLint config:**

TypeScript handles undefined variable detection more accurately than ESLint.
DOM ambient types (`ParentNode`, `HTMLElement`, etc.) are TypeScript types, not
runtime variables. Setting `"no-undef": "off"` in the `.ts` files block is correct.

**`import.meta.env` and `import.meta.hot` require Vite types:**

```json
// tsconfig.json
{ "compilerOptions": { "types": ["svelte", "vite/client"] } }
```

**Prefer `object` over `Record<string, unknown>` for open-ended API bodies:**

```typescript
// API client post() body param
data: object = {}; // accepts any interface/class/array without index signature issues
```

## No Cruft Code Policy

### Rules

#### no_cruft_code

description: “Prevent creation of prefixed/suffixed files that leave legacy code behind”

#### prohibited_actions

- “Creating files with prefixes like ‘Enhanced’, ‘Improved’, ‘Fixed’, ‘New’, ‘Updated’, ‘Better'”
- “Creating files with suffixes like ‘V2’, ‘V3’, ‘New’, ‘Updated’, ‘Fixed'”
- “Keeping old files when creating replacements”
- “Commenting out large blocks of code instead of removing them”

#### required_actions

- “ALWAYS replace existing files in-place when making improvements”
- “ALWAYS remove old files when creating replacements”
- “Use version control (git) for history, not file naming”
- “If major refactoring is needed, create feature branch but still replace files”

#### enforcement

- “Before creating any new file, check if it’s replacing an existing one”
- “If replacing functionality, DELETE the old file in the same commit”
- “If uncertain about replacement, ASK before creating new files”
- “Use descriptive commit messages to explain what was replaced”

#### examples

##### BAD

- “TrackerFetcher.js” + “EnhancedTrackerFetcher.js” (both exist)
- “UserService.js” + “UserServiceV2.js” (both exist)
- “// OLD CODE – keeping for reference” (commented blocks)

##### GOOD

- Replace TrackerFetcher.js content directly
- Use git history to see previous versions
- Clean removals with clear commit messages

#### exceptions

- “Temporary files during development (must be cleaned up before PR)”
- “A/B testing scenarios (with clear removal timeline)”
- “Gradual migration with documented timeline and clean up plan”

#### Remember

- “When modifying existing functionality, REPLACE files in-place rather than creating new ones”
- “If you’re about to create a file with Enhanced/Improved/Fixed/New prefix, STOP and ask if yourself should replace the existing file instead”
- “Remove old files if any are discovered during development”

## Lessons Learned from Frontend Refactoring (Svelte 5)

This document outlines key lessons learned while refactoring vanilla JavaScript patterns into Svelte 5 components, aimed at preventing similar issues in future development.

## 1. Mounting Components Imperatively

**Lesson:** Svelte 5 components are functions. In a non-Svelte context (a router, a utility file), mount them with `mount` from `svelte`.

**Usage:**

```typescript
import { mount } from "svelte";
import MySvelteComponent from "./MySvelteComponent.svelte";

const app = document.getElementById("app");
if (app) {
  // Clear any existing content in the target
  app.innerHTML = "";
  // Mount the component
  const componentInstance = mount(MySvelteComponent, {
    target: app,
    props: {
      // optional props
      someProp: "value",
    },
  });
  // To unmount (e.g., on route change)
  // unmount(componentInstance);
}
```

## 2. Mixing Imperative DOM Manipulation with Svelte Components

**Problem:** Integrating old vanilla JavaScript modules that directly manipulate the DOM (e.g., using `document.getElementById`, `innerHTML`, `addEventListener` to create and manage modals) with Svelte components in the same rendering context leads to conflicts and runtime errors (e.g., `TypeError: Cannot read properties of undefined (reading 'call')` in Svelte's internal rendering functions like `get_first_child`). Svelte expects to have full control over the DOM nodes it manages.

**Lesson:** When migrating to a Svelte-centric architecture, _all_ UI logic and DOM manipulation for a given section or feature should be encapsulated within Svelte components. Avoid manual DOM manipulation in areas where Svelte is expected to render and manage content.

**Recommendation:** Refactor imperative UI elements (like modals, dropdowns, or dynamic lists) into dedicated Svelte components.

## 3. API Imports and Barrel Files

**Problem:** Using barrel files (e.g., `index.ts` that re-exports functions from multiple API modules) can lead to subtle module loading issues or circular dependency problems, especially in complex applications or with specific bundler configurations (like Vite). This can manifest as `TypeError: Cannot read properties of undefined (reading 'call')` when an imported API function is `undefined`.

**Lesson:** For critical API functions used within Svelte components, directly importing from the source API file is often more robust during development and can prevent module resolution or timing-related issues compared to relying solely on barrel files.

**Recommendation:** In Svelte components or other modules that rely on specific API functions, prefer direct imports:

```typescript
// Prefer this
import { getBooks, deleteBook } from "../../js/api/books.ts";

// Over this, if issues arise (or for clarity in complex module graphs)
// import { booksAPI } from '../js/api/index.js';
// await booksAPI.delete(bookId);
```

## 4. Callback Props vs. DOM Events

**Problem:** A `TypeError: onAction is not a function` occurs when a callback prop is missing, or the parent passes something that isn't a function.

**Lesson:**

- **Props:** pass data and callbacks with `$props()`. The child declares its callback as a prop, and the parent passes a function.
- **DOM events:** use the attribute form, `onclick={...}`, on elements. Components report upward through callback props, not dispatched events.

**Correct Usage Example:**

**Child Component (`ChildComponent.svelte`):**

```svelte
<script lang="ts">
  let { onAction }: { onAction: (value: string) => void } = $props();
  function handleClick() {
    onAction('some_value');
  }
</script>
<button onclick={handleClick}>Perform Action</button>
```

**Parent Component (`ParentComponent.svelte`):**

```svelte
<script lang="ts">
  import ChildComponent from './ChildComponent.svelte';
  function handleParentAction(value: string) {
    console.log('Action performed:', value);
  }
</script>
<ChildComponent onAction={handleParentAction} />
```

## 5. Debugging Strategies for Persistent Runtime Errors

**Recommendation:** When facing persistent, cryptic runtime errors, especially when upgrading frameworks or refactoring large sections of code:

1.  **Simplify to Isolate:** Temporarily reduce the problematic component's template and script to their absolute minimum (e.g., a "Hello World" template, minimal script logic) to determine if the error lies in rendering logic, script execution, or dependencies.
2.  **Systematic Rollback:** If initial fixes fail, perform a full rollback to a last known working state (e.g., before refactoring a particular section). Then, re-apply changes incrementally, verifying functionality at each small step. This methodical approach helps pinpoint the exact change that introduces the error.
3.  **Inspect Dependencies:** Pay close attention to how modules are imported and used, especially if "undefined is not a function" errors occur, as this can indicate module loading issues or unexpected `undefined` values.

## JavaScript Dialogs

We should use our own svelte components instead of JavaScript confirm dialogs.

## This is a Svelte Project

Anything that we find as a hybrid code/design using Vanilla TypeScript/JavaScript should be converted to a Svelte component where it makes sense to do so.

## 6. Popovers and Floating UI Elements

**Problem:** Creating popovers that appear above all content with proper positioning and theming can be challenging due to stacking contexts, color variable opacity issues, and repositioning needs.

**Lessons Learned:**

### DaisyUI Color Variables

This project is on daisyUI 5. Its theme variables are complete colour values named `--color-*` (`--color-base-100`, `--color-base-200`, `--color-base-300`, `--color-base-content`, `--color-primary`, and so on), so use them as they are. The daisyUI 4 forms (`--b1`, `--b2`, `--p`) and the `oklch(var(--b1))` wrapper no longer exist.

```css
/* Correct - daisyUI 5 */
background: var(--color-base-100);
border: 2px solid var(--color-base-300);

/* Translucent version */
background: color-mix(in oklab, var(--color-base-100) 60%, transparent);

/* Incorrect - daisyUI 4 syntax, resolves to nothing */
background: oklch(var(--b1));
```

Class names changed too: there is no `form-control`, `label-text`, `input-bordered` or `btn-group`. Put a label above its control with a plain flex column, use `w-full` on inputs, and use `join` with `join-item` for button groups.

### Escaping Stacking Contexts (Portal Pattern)

Even with `z-index: 99999`, elements can be trapped in parent stacking contexts. Solution: append to `document.body`:

```typescript
onMount(() => {
  // Move popover to body to escape stacking context
  if (popoverElement && popoverElement.parentNode) {
    document.body.appendChild(popoverElement);
  }

  return () => {
    // Clean up - remove from body
    if (popoverElement && popoverElement.parentNode === document.body) {
      document.body.removeChild(popoverElement);
    }
  };
});
```

### Ensuring Opaque Backgrounds

Theme variables can sometimes render as transparent. Use an explicit background layer:

```css
.popover {
  position: fixed !important;
  background-color: var(--color-base-200) !important;
  z-index: 2147483647 !important;
}

/* Guarantee opaque background */
.popover::before {
  content: "";
  position: absolute;
  inset: 0;
  background: var(--color-base-200);
  border-radius: 0.75rem;
  z-index: -1;
}
```

### CSS Triangle Arrows

Create clean arrows using border tricks with double-layer technique:

```css
/* Outer triangle - border color */
.arrow {
  width: 0;
  height: 0;
  border-left: 16px solid transparent;
  border-right: 16px solid transparent;
  border-top: 16px solid var(--color-base-300); /* border color */
}

/* Inner triangle - fill color */
.arrow::after {
  content: "";
  position: absolute;
  top: -16px;
  left: -14px;
  border-left: 14px solid transparent;
  border-right: 14px solid transparent;
  border-top: 14px solid var(--color-base-200); /* background color */
}
```

### Reactive Repositioning

When trigger elements change (e.g., hovering between badges), use reactive statements to reposition:

```typescript
// Reposition when the trigger element changes
$effect(() => {
  if (triggerElement && popoverElement) {
    positionPopover();
  }
});
```

### Key Takeaways

- Use the daisyUI 5 `--color-*` variables directly, not the daisyUI 4 `oklch(var(--b1))` form
- Append floating elements to `document.body` to escape stacking contexts
- Use `::before` pseudo-elements to guarantee opaque backgrounds
- CSS triangle borders need double-layer technique (outer border + inner fill)
- `$effect` is the right tool for repositioning when props change
- Always use `!important` on critical properties like `position: fixed` and `z-index` for floating elements

## Project facts
- SQLite is the only supported database; PostgreSQL support is paused.
- GraphQL is the primary API. REST remains only for uploads and
  /api/v1/search/{engine}/{scope}. The API has no external consumers,
  so breaking changes to it are acceptable.
- The API container mounts only api/; the MCP package cannot be imported
  from API tests, and vice versa.

## Verification
- Run all checks in Docker: pytest in api/ and mcp-server/, ruff check .,
  ruff format --check ., svelte-check in frontend/, trunk check.
- If a documented command fails to run (as opposed to reporting issues),
  fix it or tell me. Do not route around it.
- When replacing logic, compare old and new output on real inputs
  before deleting the old version.
- Before deleting anything, confirm it is unused with
  find_referencing_symbols. For anything used from .svelte files, also
  confirm with svelte-check and a production build.
- If a test mocks the boundary being changed, say so when reporting.

## Tool use
- Check whether a code symbol is used with Serena's
  find_referencing_symbols, not grep. Use grep only for non-code text
  (docs, config, paths).
- Make file edits with Edit or Serena's editing tools. sed -i is
  acceptable for bulk mechanical replacements across many files; show
  git diff --stat afterwards.

## Conventions
- Lint suppressions use the narrowest scope (next-line, not file-wide)
  and give a reason. Ask before adding a file-wide disable.
- When working from a tracking doc, update each item's status in the
  same commit as the change.

## Long tasks
- For multi-part work, use a fresh session or subagent per part, with
  the tracking doc as the handoff.

