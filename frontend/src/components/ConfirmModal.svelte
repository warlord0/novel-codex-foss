<script lang="ts">
  const {
    isOpen = false,
    title = "Confirm",
    message = "Are you sure?",
    confirmText = "Confirm",
    cancelText = "Cancel",
    confirmClass = "btn-primary",
    onConfirm,
    onCancel,
  }: {
    isOpen?: boolean;
    title?: string;
    message?: string;
    confirmText?: string;
    cancelText?: string;
    confirmClass?: string;
    onConfirm: () => void;
    onCancel: () => void;
  } = $props();

  let dialog: HTMLDialogElement;

  $effect(() => {
    if (dialog) {
      if (isOpen) {
        dialog.showModal();
      } else {
        dialog.close();
      }
    }
  });
</script>

<dialog bind:this={dialog} class="modal" onclose={onCancel}>
  <div class="modal-box">
    <h3 class="font-bold text-lg mb-4">{title}</h3>
    <p class="py-4">{message}</p>
    <div class="modal-action">
      <button class="btn" onclick={onCancel}>{cancelText}</button>
      <button class="btn {confirmClass}" onclick={onConfirm}>{confirmText}</button>
    </div>
  </div>
  <form method="dialog" class="modal-backdrop">
    <button onclick={onCancel}>close</button>
  </form>
</dialog>
