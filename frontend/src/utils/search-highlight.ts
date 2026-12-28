/**
 * DOM-based search highlighting for rendered content (marked+DOMPurify
 * output). Independent of any editor library -- used for read-mode content
 * display across chapter/character/lore. Extracted from ContentModal.svelte
 * and refactored from closures over component state into pure functions:
 * callers own the highlights/currentHighlightIndex state and pass it in /
 * take the return value back out, rather than these functions mutating
 * component state directly.
 */

export function stripDiacritics(s: string): string {
  return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

export function normalizeForSearch(s: string): string {
  return stripDiacritics(s.toLowerCase());
}

export function countOccurrences(text: string, query: string): number {
  if (!query || !text) return 0;
  const normText = normalizeForSearch(text);
  const normQuery = normalizeForSearch(query);
  let count = 0;
  let idx = 0;
  while ((idx = normText.indexOf(normQuery, idx)) !== -1) {
    count++;
    idx += normQuery.length;
  }
  return count;
}

// Semantic search finds content the query phrase never literally appears in.
// Highlight the exact phrase when present; otherwise the words the search
// engine actually matched (highlightTerms, stemmed variants included) plus
// the query's own words, so multi-word queries still light up something.
export function termsFor(query: string, haystack: string, highlightTerms: string[] = []): string[] {
  const trimmed = query.trim();
  if (!trimmed) return [];
  if (normalizeForSearch(haystack).includes(normalizeForSearch(trimmed))) {
    return [trimmed];
  }
  const candidates = new Set<string>(highlightTerms.map((t) => t.toLowerCase()));
  for (const word of trimmed.toLowerCase().split(/\s+/)) {
    if (word.length >= 3) candidates.add(word);
  }
  // Drop terms containing a shorter candidate ("tablets" vs "tablet") so
  // sequential highlight passes never nest marks inside earlier marks
  return [...candidates].filter(
    (term) => ![...candidates].some((other) => other !== term && term.includes(other))
  );
}

export function clearHighlighting(root: HTMLElement | undefined): void {
  if (!root) return;
  const marks = root.querySelectorAll("mark.search-hl");
  marks.forEach((mark) => {
    const parent = mark.parentNode;
    if (parent) {
      parent.replaceChild(document.createTextNode(mark.textContent || ""), mark);
      parent.normalize();
    }
  });
}

export function highlightTerm(root: HTMLElement, term: string, collector: HTMLElement[]): void {
  const normQuery = normalizeForSearch(term);
  if (!normQuery) return;

  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const textNodes: Text[] = [];
  let node = walker.nextNode();
  while (node) {
    textNodes.push(node as Text);
    node = walker.nextNode();
  }

  for (const textNode of textNodes) {
    const text = textNode.textContent || "";
    // Normalize for comparison — NFC input preserves string length after NFD+strip,
    // so positions in normText map directly to positions in the original text.
    const normText = normalizeForSearch(text);
    if (!normText.includes(normQuery)) continue;

    const fragment = document.createDocumentFragment();
    let lastIndex = 0;
    let idx = normText.indexOf(normQuery);
    while (idx !== -1) {
      if (idx > lastIndex) {
        fragment.appendChild(document.createTextNode(text.slice(lastIndex, idx)));
      }
      const mark = document.createElement("mark");
      mark.className = "search-hl";
      // Slice from the ORIGINAL text to preserve diacritics in the highlight
      mark.textContent = text.slice(idx, idx + normQuery.length);
      fragment.appendChild(mark);
      collector.push(mark);
      lastIndex = idx + normQuery.length;
      idx = normText.indexOf(normQuery, lastIndex);
    }
    if (lastIndex < text.length) {
      fragment.appendChild(document.createTextNode(text.slice(lastIndex)));
    }

    const parent = textNode.parentNode;
    if (parent) {
      parent.replaceChild(fragment, textNode);
    }
  }
}

/** Clears any existing highlights in `root`, re-highlights matches for
 *  `query` (falling back to `highlightTerms`), marks the first match
 *  current, scrolls it into view, and returns the new highlight list -- the
 *  caller owns storing this (and resetting its own current-index state to
 *  0), since that's Svelte component state, not DOM state. */
export function applyHighlighting(
  root: HTMLElement | undefined,
  query: string,
  highlightTerms: string[] = []
): HTMLElement[] {
  if (!root) return [];
  clearHighlighting(root);

  const terms = termsFor(query, root.textContent || "", highlightTerms);
  const newHighlights: HTMLElement[] = [];
  for (const term of terms) {
    highlightTerm(root, term, newHighlights);
  }

  // Passes run per term, so restore document order for prev/next navigation
  newHighlights.sort((a, b) =>
    a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1
  );

  if (newHighlights.length > 0) {
    newHighlights[0]!.classList.add("search-hl-current");
    setTimeout(() => {
      newHighlights[0]?.scrollIntoView({ behavior: "smooth", block: "center" });
    }, 100);
  }

  return newHighlights;
}

/** Moves the "current" highlight to `targetIndex` (wrapping), toggling the
 *  search-hl-current class and scrolling it into view. Returns the
 *  normalized new index for the caller to store. */
export function goToHighlight(
  highlights: HTMLElement[],
  currentIndex: number,
  targetIndex: number
): number {
  if (highlights.length === 0) return currentIndex;
  highlights[currentIndex]?.classList.remove("search-hl-current");
  const nextIndex = ((targetIndex % highlights.length) + highlights.length) % highlights.length;
  highlights[nextIndex]!.classList.add("search-hl-current");
  highlights[nextIndex]!.scrollIntoView({ behavior: "smooth", block: "center" });
  return nextIndex;
}
