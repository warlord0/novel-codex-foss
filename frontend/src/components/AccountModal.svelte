<script lang="ts">
  import { apiClient } from "../js/api/client.ts";
  import { logout } from "../js/state/auth-state.svelte.ts";
  import { showError, showSuccess } from "../js/utils/notifications.ts";

  let dialog: HTMLDialogElement;

  let currentPassword = $state("");
  let newPassword = $state("");
  let confirmPassword = $state("");
  let passwordBusy = $state(false);

  let tokenExists = $state(false);
  let newToken = $state("");

  const MIN_LENGTH = 12;
  const mismatch = $derived(confirmPassword !== "" && confirmPassword !== newPassword);
  const canChange = $derived(
    currentPassword !== "" && newPassword.length >= MIN_LENGTH && newPassword === confirmPassword
  );

  async function open(): Promise<void> {
    newToken = "";
    dialog.showModal();
    try {
      tokenExists = (await apiClient.get<{ exists: boolean }>("/auth/api-token")).exists;
    } catch (error) {
      showError(error instanceof Error ? error.message : "Could not load account settings");
    }
  }

  async function changePassword(event: SubmitEvent): Promise<void> {
    event.preventDefault();
    passwordBusy = true;
    try {
      await apiClient.post("/auth/password", {
        current_password: currentPassword,
        new_password: newPassword,
      });
      showSuccess("Password changed. Other sessions were logged out.");
      currentPassword = newPassword = confirmPassword = "";
    } catch (error) {
      showError(error instanceof Error ? error.message : "Could not change the password");
    } finally {
      passwordBusy = false;
    }
  }

  async function createToken(): Promise<void> {
    try {
      newToken = (await apiClient.post<{ token: string }>("/auth/api-token")).token;
      tokenExists = true;
    } catch (error) {
      showError(error instanceof Error ? error.message : "Could not create a token");
    }
  }

  async function revokeToken(): Promise<void> {
    try {
      await apiClient.delete("/auth/api-token");
      tokenExists = false;
      newToken = "";
    } catch (error) {
      showError(error instanceof Error ? error.message : "Could not revoke the token");
    }
  }

  async function copyToken(): Promise<void> {
    await navigator.clipboard.writeText(newToken);
    showSuccess("Token copied");
  }
</script>

<button class="btn btn-ghost btn-sm" onclick={open}>Account</button>

<dialog bind:this={dialog} class="modal">
  <div class="modal-box max-w-lg">
    <h3 class="font-bold text-lg mb-4">Account</h3>

    <form onsubmit={changePassword} class="flex flex-col gap-3">
      <h4 class="font-semibold">Change password</h4>
      <p class="text-sm text-base-content/70">
        Enter your current password, then the new one twice. It needs at least {MIN_LENGTH} characters.
      </p>
      <input
        type="password"
        class="input input-bordered w-full"
        placeholder="Current password"
        autocomplete="current-password"
        bind:value={currentPassword}
      />
      <input
        type="password"
        class="input input-bordered w-full"
        placeholder="New password"
        autocomplete="new-password"
        bind:value={newPassword}
      />
      <input
        type="password"
        class="input input-bordered w-full"
        placeholder="Repeat new password"
        autocomplete="new-password"
        bind:value={confirmPassword}
      />
      {#if mismatch}
        <p class="text-error text-sm">The passwords do not match.</p>
      {/if}
      <button class="btn btn-primary self-start" disabled={!canChange || passwordBusy}>
        Change password
      </button>
    </form>

    <div class="divider"></div>

    <section class="flex flex-col gap-3">
      <h4 class="font-semibold">API token</h4>
      <p class="text-sm text-base-content/70">
        Lets the MCP server and scripts use Novel Codex without your password. Set it as
        <code>NOVEL_CODEX_API_TOKEN</code>. A new token replaces the old one, and it is shown only once.
      </p>
      {#if newToken}
        <div class="join w-full">
          <input class="input input-bordered join-item w-full font-mono text-xs" readonly value={newToken} />
          <button class="btn join-item" onclick={copyToken}>Copy</button>
        </div>
      {/if}
      <div class="flex gap-2">
        <button class="btn btn-outline btn-sm" onclick={createToken}>
          {tokenExists ? "Replace token" : "Create token"}
        </button>
        {#if tokenExists}
          <button class="btn btn-ghost btn-sm text-error" onclick={revokeToken}>Revoke</button>
        {/if}
      </div>
    </section>

    <div class="modal-action">
      <button class="btn btn-ghost" onclick={logout}>Log out</button>
      <button class="btn" onclick={() => dialog.close()}>Close</button>
    </div>
  </div>
  <form method="dialog" class="modal-backdrop"><button>close</button></form>
</dialog>
