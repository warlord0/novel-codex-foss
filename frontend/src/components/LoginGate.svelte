<script lang="ts">
  import { onMount } from "svelte";
  import { authState, login, refreshAuth } from "../js/state/auth-state.svelte.ts";

  let password = $state("");
  let error = $state("");
  let busy = $state(false);

  onMount(refreshAuth);

  async function submit(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    busy = true;
    error = "";
    const failure = await login(password);
    if (failure) {
      error = failure;
      busy = false;
      return;
    }
    // Reload so every page starts again with a valid session
    globalThis.location.reload();
  }
</script>

{#if authState.checked && !authState.authenticated}
  <div class="fixed inset-0 z-[100] flex items-center justify-center bg-base-100 p-4">
    <form onsubmit={submit} class="card bg-base-200 border border-base-300 w-full max-w-sm">
      <div class="card-body gap-4">
        <h1 class="card-title text-2xl">Novel Codex</h1>
        <p class="text-sm text-base-content/70">
          Enter your password. On a first start it is printed once in the server log
          (<code>docker compose logs novel-codex</code>).
        </p>
        <label class="floating-label">
          <span>Password</span>
          <input
            type="password"
            class="input input-bordered w-full"
            placeholder="Password"
            autocomplete="current-password"
            bind:value={password}
            required
          />
        </label>
        {#if error}
          <p class="text-error text-sm" role="alert">{error}</p>
        {/if}
        <button class="btn btn-primary" disabled={busy || !password}>
          {busy ? "Checking…" : "Log in"}
        </button>
      </div>
    </form>
  </div>
{/if}
