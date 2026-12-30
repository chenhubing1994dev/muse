import { animate, stagger } from "motion";
import BezierEasing from "bezier-easing";
import { isSoftwareWebKit } from "./smoothScroll";

/**
 * Xuanji (璇玑) Unified Motion Engine
 * Integrates Motion (spring physics), Bézier Easing (exact curve sampling),
 * and lightweight Animate UI / Magic UI / React Bits tactile interactions.
 */

export const XUANJI_DURATION = {
  instant: 0.11,
  fast: 0.18,
  base: 0.28,
  slow: 0.42,
} as const;

export const XUANJI_CURVES = {
  outQuint: BezierEasing(0.22, 1, 0.36, 1),
  inkSpread: BezierEasing(0.16, 1, 0.3, 1),
  springCrisp: BezierEasing(0.34, 1.36, 0.64, 1),
  standard: BezierEasing(0.4, 0, 0.2, 1),
} as const;

export const XUANJI_SPRING = {
  modal: { type: "spring" as const, stiffness: 360, damping: 28, mass: 0.85 },
  card: { type: "spring" as const, stiffness: 420, damping: 32, mass: 0.8 },
  tactile: { type: "spring" as const, stiffness: 520, damping: 30, mass: 0.65 },
};

function prefersReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return false;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Svelte action: crisp Motion view-switch entrance for main stage navigation.
 */
export function xuanjiViewEnter(node: HTMLElement) {
  if (prefersReducedMotion()) return {};
  const sw = isSoftwareWebKit();
  const controls = animate(
    node,
    {
      opacity: [0, 1],
      transform: [sw ? "translateY(4px)" : "translateY(8px)", "translateY(0px)"],
    },
    {
      duration: sw ? 0.13 : 0.24,
      ease: [0.22, 1, 0.36, 1],
    },
  );
  return {
    destroy() {
      controls.stop();
    },
  };
}

/**
 * Svelte action: smooth spring entrance for modals, drawers, and panels.
 */
export function xuanjiSpringMount(
  node: HTMLElement,
  opts?: { y?: number; scale?: number; duration?: number },
) {
  if (prefersReducedMotion()) return {};
  const sw = isSoftwareWebKit();
  const y = sw ? Math.min(8, opts?.y ?? 8) : (opts?.y ?? 14);
  const scale = sw ? 0.985 : (opts?.scale ?? 0.975);
  const controls = animate(
    node,
    {
      opacity: [0, 1],
      transform: [`translateY(${y}px) scale(${scale})`, "translateY(0px) scale(1)"],
    },
    sw ? { duration: 0.16, ease: [0.22, 1, 0.36, 1] } : XUANJI_SPRING.modal,
  );
  return {
    destroy() {
      controls.stop();
    },
  };
}

/**
 * Svelte action: staggered calligraphy-like reveal for card grids.
 */
export function xuanjiStaggerChildren(
  node: HTMLElement,
  selector = ":scope > article, :scope > .mt-card",
) {
  if (prefersReducedMotion() || isSoftwareWebKit()) return {};
  const targets = Array.from(node.querySelectorAll<HTMLElement>(selector)).slice(0, 6);
  if (targets.length === 0) return {};
  const controls = animate(
    targets,
    {
      opacity: [0, 1],
      transform: ["translateY(10px)", "translateY(0px)"],
    },
    {
      duration: XUANJI_DURATION.base,
      delay: stagger(0.032, { startDelay: 0.02 }),
      ease: [0.22, 1, 0.36, 1],
    },
  );
  return {
    destroy() {
      controls.stop();
    },
  };
}

/**
 * Svelte action: React Bits + Motion magnetic micro-pull on CTA / icon buttons.
 */
export function xuanjiMagnetic(node: HTMLElement, strength = 0.16) {
  if (typeof window === "undefined" || prefersReducedMotion()) return {};
  const onMove = (e: PointerEvent) => {
    if (e.pointerType !== "mouse") return;
    const rect = node.getBoundingClientRect();
    const dx = (e.clientX - (rect.left + rect.width / 2)) * strength;
    const dy = (e.clientY - (rect.top + rect.height / 2)) * strength;
    const cx = Math.max(-4, Math.min(4, dx));
    const cy = Math.max(-4, Math.min(4, dy));
    animate(node, { transform: `translate(${cx.toFixed(1)}px, ${cy.toFixed(1)}px)` }, { duration: 0.12 });
  };
  const onLeave = () => {
    animate(node, { transform: "translate(0px, 0px)" }, XUANJI_SPRING.tactile);
  };
  node.addEventListener("pointermove", onMove, { passive: true });
  node.addEventListener("pointerleave", onLeave, { passive: true });
  return {
    destroy() {
      node.removeEventListener("pointermove", onMove);
      node.removeEventListener("pointerleave", onLeave);
    },
  };
}

/**
 * Svelte action: dnd-kit-inspired pointer drag-to-reorder with FLIP spring settle.
 * Dragging a card smoothly shifts siblings and springs into place on drop.
 */
export function xuanjiSortable(node: HTMLElement, itemSelector = ":scope > *") {
  if (typeof window === "undefined" || prefersReducedMotion()) return {};
  let dragged: HTMLElement | null = null;
  let startX = 0;
  let startY = 0;
  let dragging = false;

  const getItems = () => Array.from(node.querySelectorAll<HTMLElement>(itemSelector));

  const onPointerDown = (e: PointerEvent) => {
    if (e.button !== 0 || e.pointerType !== "mouse") return;
    const target = e.target as HTMLElement | null;
    if (target?.closest("button, a, input, textarea, select, canvas, summary")) return;
    const item = getItems().find((el) => el.contains(target));
    if (!item) return;
    dragged = item;
    startX = e.clientX;
    startY = e.clientY;
    dragging = false;
  };

  const onPointerMove = (e: PointerEvent) => {
    if (!dragged) return;
    const dx = e.clientX - startX;
    const dy = e.clientY - startY;
    if (!dragging) {
      if (Math.hypot(dx, dy) < 6) return;
      dragging = true;
      dragged.setAttribute("data-xj-dragging", "true");
    }
    dragged.style.transform = `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0) scale(1.02)`;

    // Check swap with sibling under pointer
    const siblings = getItems().filter((el) => el !== dragged);
    for (const sib of siblings) {
      const r = sib.getBoundingClientRect();
      if (e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom) {
        const prevRect = sib.getBoundingClientRect();
        const items = getItems();
        const dIdx = items.indexOf(dragged);
        const sIdx = items.indexOf(sib);
        if (dIdx < sIdx) {
          node.insertBefore(dragged, sib.nextSibling);
        } else {
          node.insertBefore(dragged, sib);
        }
        const nextRect = sib.getBoundingClientRect();
        const shiftX = prevRect.left - nextRect.left;
        const shiftY = prevRect.top - nextRect.top;
        animate(
          sib,
          { transform: [`translate3d(${shiftX}px, ${shiftY}px, 0)`, "translate3d(0px, 0px, 0)"] },
          XUANJI_SPRING.card,
        );
        startX = e.clientX;
        startY = e.clientY;
        dragged.style.transform = "scale(1.02)";
        break;
      }
    }
  };

  const finishDrag = () => {
    if (!dragged) return;
    const el = dragged;
    dragged = null;
    if (dragging) {
      el.removeAttribute("data-xj-dragging");
      animate(el, { transform: "translate3d(0px, 0px, 0) scale(1)" }, XUANJI_SPRING.card);
    }
    dragging = false;
  };

  node.addEventListener("pointerdown", onPointerDown);
  window.addEventListener("pointermove", onPointerMove, { passive: true });
  window.addEventListener("pointerup", finishDrag);
  window.addEventListener("pointercancel", finishDrag);

  return {
    destroy() {
      node.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", finishDrag);
      window.removeEventListener("pointercancel", finishDrag);
    },
  };
}

let globalMotionInstalled = false;

/**
 * Installs lightweight global spotlight tracking across Xuanji cards
 * without per-component listener bloat.
 */
export function installXuanjiGlobalMotion(): () => void {
  if (typeof window === "undefined" || globalMotionInstalled) {
    return () => {};
  }
  globalMotionInstalled = true;

  // On Linux WebKitGTK software rasterizer, skip per-pixel radial-gradient spotlight repaints
  // so mouse hover never contends with scroll frames.
  if (isSoftwareWebKit()) {
    return () => {
      globalMotionInstalled = false;
    };
  }

  let rafPending = false;
  let lastCard: HTMLElement | null = null;
  let lastX = 0;
  let lastY = 0;
  let lastScrollTs = 0;

  const onScrollActivity = () => {
    lastScrollTs = performance.now();
  };

  const onPointerMove = (e: PointerEvent) => {
    if (e.pointerType !== "mouse" || prefersReducedMotion()) return;
    if (performance.now() - lastScrollTs < 220) return;
    const target = e.target as HTMLElement | null;
    const card = target?.closest?.(".mt-card, .card, .stat, .agent-card, .tele-card") as HTMLElement | null;
    if (!card) return;
    lastCard = card;
    lastX = e.clientX;
    lastY = e.clientY;
    if (!rafPending) {
      rafPending = true;
      requestAnimationFrame(() => {
        rafPending = false;
        if (!lastCard || performance.now() - lastScrollTs < 220) return;
        const rect = lastCard.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0) {
          lastCard.style.setProperty("--xj-mx", `${Math.round(lastX - rect.left)}px`);
          lastCard.style.setProperty("--xj-my", `${Math.round(lastY - rect.top)}px`);
        }
      });
    }
  };

  window.addEventListener("wheel", onScrollActivity, { passive: true });
  window.addEventListener("scroll", onScrollActivity, { passive: true, capture: true });
  window.addEventListener("pointermove", onPointerMove, { passive: true });
  return () => {
    window.removeEventListener("wheel", onScrollActivity);
    window.removeEventListener("scroll", onScrollActivity, true);
    window.removeEventListener("pointermove", onPointerMove);
    globalMotionInstalled = false;
  };
}
