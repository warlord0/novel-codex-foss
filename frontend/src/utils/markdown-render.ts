import DOMPurify from "dompurify";
import { marked } from "marked";

// marked does not sanitize its output; strip scripts/handlers before {@html}
export function renderMarkdown(markdown: string): string {
  return DOMPurify.sanitize(marked.parse(markdown) as string);
}
