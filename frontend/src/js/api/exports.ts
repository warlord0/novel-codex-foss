// src/js/api/exports.ts - Export API endpoints

import { apiClient } from "./client.ts";

export interface PublishExportResponse {
  series_exported: number;
  books_exported: number;
  errors: string[];
  output_dir: string;
  message: string;
}

/**
 * Export all publishable books to the server's publish folder
 */
export async function exportForPublishing(): Promise<PublishExportResponse> {
  return apiClient.post<PublishExportResponse>("/exports/publish");
}

/**
 * Download an entire project (chapters, lore tree, character profiles) as a
 * zip of Markdown files
 */
export async function exportProjectAsMarkdown(
  projectId: number,
  projectTitle: string
): Promise<void> {
  const url = `${apiClient.baseURL}/exports/project/${projectId}/markdown`;

  const response = await fetch(url, { method: "GET" });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(errorText || "Failed to export project");
  }

  const blob = await response.blob();
  const filename = projectTitle
    .toLowerCase()
    .replaceAll(/[^a-z0-9 ]/g, "")
    .trim()
    .replaceAll(/\s+/g, "-")
    .concat("-export.zip");

  const downloadUrl = globalThis.URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = downloadUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  globalThis.URL.revokeObjectURL(downloadUrl);
}
