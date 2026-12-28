// src/js/utils/notifications.ts - Toast notification system

export type NotificationType = "success" | "error" | "warning" | "info";

/**
 * Show a toast notification
 */
export function showNotification(
  message: string,
  type: NotificationType = "info",
  duration = 5000
): HTMLElement | undefined {
  const container = document.getElementById("toast-container");
  if (!container) {
    console.error("Toast container not found");
    return;
  }

  const alertTypes: Record<NotificationType, string> = {
    success: "alert-success",
    error: "alert-error",
    warning: "alert-warning",
    info: "alert-info",
  };

  const icons: Record<NotificationType, string> = {
    success: `<svg class="stroke-current shrink-0 w-6 h-6" fill="none" viewBox="0 0 24 24">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>`,
    error: `<svg class="stroke-current shrink-0 w-6 h-6" fill="none" viewBox="0 0 24 24">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 14l2-2m0 0l2-2m-2 2l-2-2m2 2l2 2m7-2a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>`,
    warning: `<svg class="stroke-current shrink-0 w-6 h-6" fill="none" viewBox="0 0 24 24">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
    </svg>`,
    info: `<svg class="stroke-current shrink-0 w-6 h-6" fill="none" viewBox="0 0 24 24">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>`,
  };

  const toast = document.createElement("div");
  toast.className = `alert ${alertTypes[type]} shadow-lg animate-slide-in min-w-[300px] max-w-md`;
  toast.innerHTML = `
    <div class="flex items-center gap-2">
      ${icons[type]}
      <span>${message}</span>
    </div>
    <button class="btn btn-sm btn-ghost btn-circle" aria-label="Close">
      <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
      </svg>
    </button>
  `;

  // Close button handler
  const closeBtn = toast.querySelector("button");
  closeBtn?.addEventListener("click", () => removeToast(toast));

  container.appendChild(toast);

  // Auto-remove after duration
  if (duration > 0) {
    setTimeout(() => removeToast(toast), duration);
  }

  return toast;
}

/**
 * Remove a toast with animation
 */
function removeToast(toast: HTMLElement): void {
  toast.classList.add("animate-slide-out");
  setTimeout(() => {
    toast.remove();
  }, 300);
}

/**
 * Shorthand notification methods
 */
export function showSuccess(message: string, duration?: number): HTMLElement | undefined {
  return showNotification(message, "success", duration);
}

export function showError(message: string, duration?: number): HTMLElement | undefined {
  return showNotification(message, "error", duration);
}
