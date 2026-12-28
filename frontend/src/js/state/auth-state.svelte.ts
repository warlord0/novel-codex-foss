// src/js/state/auth-state.svelte.ts - Whether the owner is logged in.
//
// Uses fetch directly (not apiClient) so this module has no dependency on the API clients,
// which import it to report 401s.

class AuthState {
  checked = $state(false);
  authenticated = $state(false);
}

export const authState = new AuthState();

const AUTH_URL = "/api/v1/auth";

export async function refreshAuth(): Promise<void> {
  try {
    const response = await fetch(`${AUTH_URL}/status`);
    const body: { authenticated: boolean } = await response.json();
    authState.authenticated = body.authenticated;
  } catch {
    // Server unreachable: leave the app visible so its own errors show
    authState.authenticated = true;
  }
  authState.checked = true;
}

/** Called by the API clients when the server answers 401: the session ended. */
export function markLoggedOut(): void {
  authState.authenticated = false;
  authState.checked = true;
}

export async function login(password: string): Promise<string | null> {
  const response = await fetch(`${AUTH_URL}/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
  });
  if (response.ok) return null;
  const body: { detail?: string } = await response.json().catch(() => ({}));
  return body.detail ?? "Login failed";
}

export async function logout(): Promise<void> {
  await fetch(`${AUTH_URL}/logout`, { method: "POST" });
  markLoggedOut();
}
