// src/js/api/client.ts - Base API client with fetch wrapper

import CONFIG from "../config.ts";
import { markLoggedOut } from "../state/auth-state.svelte.ts";

interface RequestOptions extends RequestInit {
  maxRetries?: number;
}

/**
 * Custom API Error class
 */
export class APIError extends Error {
  status: number;
  details: unknown;

  constructor(message: string, status: number, details: unknown = null) {
    super(message);
    this.name = "APIError";
    this.status = status;
    this.details = details;
  }

  /**
   * Check if error is a specific HTTP status
   */
  is(status: number): boolean {
    return this.status === status;
  }

  /**
   * Check if error is a client error (4xx)
   */
  isClientError(): boolean {
    return this.status >= 400 && this.status < 500;
  }

  /**
   * Check if error is a server error (5xx)
   */
  isServerError(): boolean {
    return this.status >= 500 && this.status < 600;
  }
}

class APIClient {
  baseURL: string;
  maxRetries: number;
  retryDelay: number;

  constructor(baseURL: string = CONFIG.API_BASE_URL) {
    this.baseURL = baseURL;
    this.maxRetries = 3;
    this.retryDelay = 1000; // Base delay in ms
  }

  /**
   * Sleep utility for retry delays
   */
  private sleep(ms: number): Promise<void> {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  /**
   * Check if error is retryable (network errors or 5xx server errors)
   */
  private isRetryable(error: Error | APIError): boolean {
    if (error instanceof APIError) {
      // Retry on server errors (5xx) but not client errors (4xx)
      return error.isServerError() || error.status === 0;
    }
    // Retry on network errors
    return true;
  }

  /**
   * Handles a failed HTTP response, creating an APIError.
   */
  private async _handleFailedResponse(response: Response): Promise<APIError> {
    const contentType = response.headers.get("content-type");
    const isJSON = contentType?.includes("application/json");

    type ApiErrorPayload = string | { detail?: string; message?: string };
    const errorPayload: ApiErrorPayload = isJSON ? await response.json() : await response.text();

    let message = "Request failed";
    if (typeof errorPayload === "string") {
      message = errorPayload;
    } else {
      message = errorPayload.detail || errorPayload.message || message;
    }

    const apiError = new APIError(message, response.status, errorPayload);
    // 401 from the auth routes is a failed login or password check, not an ended session
    if (response.status === 401 && !response.url.includes("/auth/")) markLoggedOut();

    if (!this.isRetryable(apiError)) {
      throw apiError;
    }
    return apiError;
  }

  /**
   * Handles errors caught during the fetch operation.
   */
  private _handleCaughtError(error: unknown): APIError {
    if (error instanceof APIError) {
      if (!this.isRetryable(error)) {
        throw error;
      }
      return error;
    } else if (error instanceof Error) {
      return new APIError(error.message || "Network request failed", 0, error);
    } else {
      return new APIError("Unknown error occurred", 0, error);
    }
  }

  /**
   * Make an API request with retry logic
   */
  async request<T = unknown>(endpoint: string, options: RequestOptions = {}): Promise<T> {
    const url = `${this.baseURL}${endpoint}`;
    const maxRetries = options.maxRetries ?? this.maxRetries;

    const config: RequestInit = {
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
      },
      ...options,
    };

    let lastError: Error | APIError = new Error("Unknown error");

    for (let attempt = 0; attempt <= maxRetries; attempt++) {
      try {
        const response = await fetch(url, config);

        if (response.ok) {
          const contentType = response.headers.get("content-type");
          const isJSON = contentType?.includes("application/json");
          return (isJSON ? await response.json() : await response.text()) as T;
        } else {
          lastError = await this._handleFailedResponse(response);
        }
      } catch (error: unknown) {
        lastError = this._handleCaughtError(error);
      }

      if (attempt < maxRetries) {
        const delay = this.retryDelay * Math.pow(2, attempt);
        console.warn(
          `API request failed, retrying in ${delay}ms... (attempt ${attempt + 1}/${maxRetries})`
        );
        await this.sleep(delay);
      }
    }

    throw lastError;
  }

  /**
   * GET request
   */
  async get<T = unknown>(endpoint: string, params: Record<string, unknown> = {}): Promise<T> {
    const queryString = new URLSearchParams(params as Record<string, string>).toString(); // Cast to Record<string, string> for URLSearchParams
    const url = queryString ? `${endpoint}?${queryString}` : endpoint;

    return this.request<T>(url, {
      method: "GET",
    });
  }

  /**
   * POST request
   */
  async post<T = unknown>(endpoint: string, data: object = {}): Promise<T> {
    return this.request<T>(endpoint, {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  /**
   * PUT request
   */
  async put<T = unknown>(endpoint: string, data: Record<string, unknown> = {}): Promise<T> {
    return this.request<T>(endpoint, {
      method: "PUT",
      body: JSON.stringify(data),
    });
  }

  /**
   * PATCH request
   */
  async patch<T = unknown>(endpoint: string, data: object = {}): Promise<T> {
    return this.request<T>(endpoint, {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  }

  /**
   * DELETE request
   */
  async delete<T = unknown>(endpoint: string): Promise<T> {
    return this.request<T>(endpoint, {
      method: "DELETE",
    });
  }

  /**
   * Upload file (multipart/form-data)
   */
  async upload<T = unknown>(endpoint: string, formData: FormData): Promise<T> {
    return this.request<T>(endpoint, {
      method: "POST",
      headers: {}, // Don't set Content-Type, let browser set it with boundary
      body: formData,
    });
  }
}

// Create and export singleton client
export const apiClient = new APIClient();

export default APIClient;
