<script lang="ts">
  import { stripMarkdown } from "../utils/formatting.js";

  const {
    characterName,
    characterDescription,
    triggerElement,
  }: {
    characterName: string;
    characterDescription: string | undefined;
    triggerElement: HTMLElement;
  } = $props();

  let popoverElement = $state<HTMLDivElement | undefined>(undefined);
  let visible = $state(false);
  let arrowPosition = $state<"top" | "bottom">("bottom");
  let arrowLeft = $state(0);

  // Attachment: move the popover to <body> so ancestor stacking contexts
  // (modals, transforms) can't clip it; removed again on teardown
  function escapeStackingContext(node: HTMLDivElement) {
    document.body.appendChild(node);
    positionPopover();
    visible = true;
    return () => node.remove();
  }

  // Reposition when trigger element changes (hovering between different badges)
  $effect(() => {
    if (triggerElement && popoverElement) {
      positionPopover();
    }
  });

  function positionPopover() {
    if (!popoverElement || !triggerElement) return;

    const triggerRect = triggerElement.getBoundingClientRect();
    const popoverRect = popoverElement.getBoundingClientRect();
    const viewportWidth = window.innerWidth;

    const spacing = 12; // Gap between trigger and popover

    // Calculate trigger center point
    const triggerCenterX = triggerRect.left + triggerRect.width / 2;

    // Default position: centered above the trigger
    let top = triggerRect.top - popoverRect.height - spacing;
    let left = triggerCenterX - popoverRect.width / 2;
    arrowPosition = "bottom"; // Arrow points down when popover is above

    // Check if popover would go off screen horizontally
    const minLeft = spacing;
    const maxLeft = viewportWidth - popoverRect.width - spacing;
    if (left < minLeft) {
      left = minLeft;
    } else if (left > maxLeft) {
      left = maxLeft;
    }

    // Check if popover would go off screen vertically (not enough space above)
    if (top < spacing) {
      // Position below instead
      top = triggerRect.bottom + spacing;
      arrowPosition = "top"; // Arrow points up when popover is below
    }

    // Apply position
    popoverElement.style.top = `${top}px`;
    popoverElement.style.left = `${left}px`;

    // Position arrow to point at center of trigger (relative to popover left edge)
    arrowLeft = triggerCenterX - left;
  }

  function getCleanDescription(): string {
    if (!characterDescription?.trim()) return "";
    const clean = stripMarkdown(characterDescription);
    return clean.length > 200 ? clean.substring(0, 200) + "..." : clean;
  }
</script>

<svelte:window onscrollcapture={positionPopover} />

<div
  bind:this={popoverElement}
  {@attach escapeStackingContext}
  class={["character-popover", { "opacity-0": !visible, "opacity-100": visible }]}
>
  <!-- Arrow/Tail pointing to the trigger element -->
  <div
    class={[
      "popover-nub",
      { "nub-bottom": arrowPosition === "bottom", "nub-top": arrowPosition === "top" },
    ]}
    style="left: {arrowLeft}px;"
  ></div>

  <div class="font-semibold text-sm mb-1.5 text-base-content">{characterName}</div>
  {#if characterDescription?.trim()}
    <div class="text-xs text-base-content/70 leading-relaxed">
      {getCleanDescription()}
    </div>
  {/if}
</div>

<style>
  .character-popover {
    position: fixed !important;
    padding: 0.75rem 1rem;
    background-color: var(--color-base-200) !important;
    border: 2px solid var(--color-base-300);
    border-radius: 0.75rem;
    color: var(--color-base-content);
    box-shadow:
      0 10px 15px -3px rgba(0, 0, 0, 0.2),
      0 4px 6px -2px rgba(0, 0, 0, 0.1);
    pointer-events: none;
    max-width: 320px;
    z-index: 2147483647 !important;
    transition: opacity 0.15s ease-in-out;
    opacity: 1;
  }

  .character-popover::before {
    content: "";
    position: absolute;
    inset: 0;
    background: var(--color-base-200);
    border-radius: 0.75rem;
    z-index: -1;
  }

  .popover-nub {
    position: absolute;
    z-index: 2147483647 !important;
  }

  /* Nub pointing down - popover is above trigger */
  .popover-nub.nub-bottom {
    bottom: -16px;
    width: 0;
    height: 0;
    border-left: 16px solid transparent;
    border-right: 16px solid transparent;
    border-top: 16px solid var(--color-base-300);
    transform: translateX(-50%);
  }

  .popover-nub.nub-bottom::after {
    content: "";
    position: absolute;
    top: -16px;
    left: -14px;
    width: 0;
    height: 0;
    border-left: 14px solid transparent;
    border-right: 14px solid transparent;
    border-top: 14px solid var(--color-base-200);
  }

  /* Nub pointing up - popover is below trigger */
  .popover-nub.nub-top {
    top: -16px;
    width: 0;
    height: 0;
    border-left: 16px solid transparent;
    border-right: 16px solid transparent;
    border-bottom: 16px solid var(--color-base-300);
    transform: translateX(-50%);
  }

  .popover-nub.nub-top::after {
    content: "";
    position: absolute;
    bottom: -16px;
    left: -14px;
    width: 0;
    height: 0;
    border-left: 14px solid transparent;
    border-right: 14px solid transparent;
    border-bottom: 14px solid var(--color-base-200);
  }
</style>
