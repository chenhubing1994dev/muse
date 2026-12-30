// ui-prototype/src/lib/smoothScroll.ts
// 璇玑 · 神血 Wasm32 阻尼弹簧全局平滑滚动引擎
// Powered by /wasm/xuanji_smooth_scroll.wasm (744 B pure-Ichor fixed-point spring)
// with instant JS fallback. Automatically targets the nearest scrollable container
// (window, modals, drawers, panels) and preserves native trackpad / zoom / inputs.

interface ScrollWasmExports {
  scroll_reset: (slot: bigint, posQ4: bigint) => bigint;
  scroll_impulse: (slot: bigint, currentQ4: bigint, deltaQ4: bigint, maxQ4: bigint) => bigint;
  scroll_step: (slot: bigint, dtMs: bigint, maxQ4: bigint) => bigint;
  scroll_is_active: (slot: bigint) => bigint;
}

interface SlotTrack {
  el: HTMLElement | Window;
  slot: number;
  // JS fallback state used only before Wasm finishes instantiating
  cur: number;
  tgt: number;
  vel: number;
  active: boolean;
}

let installed = false;
let wasmExports: ScrollWasmExports | null = null;
const tracks = new Map<HTMLElement | Window, SlotTrack>();
let nextSlot = 0;
let rafId = 0;
let lastFrameTs = 0;

/**
 * Detects Linux WebKitGTK (Tauri desktop with WEBKIT_DISABLE_COMPOSITING_MODE=1),
 * where CPU software rasterization makes JS wheel-hijacking + backdrop-filter laggy.
 */
export function isSoftwareWebKit(): boolean {
  if (typeof navigator === "undefined") return false;
  const ua = navigator.userAgent || "";
  const isLinux = /Linux/i.test(ua);
  const isWebKitOnly = /AppleWebKit/i.test(ua) && !/Chrome|Chromium|Edg|Firefox/i.test(ua);
  const isTauri =
    typeof window !== "undefined" &&
    ("__TAURI_INTERNALS__" in window || "__TAURI__" in window);
  return isLinux && (isWebKitOnly || isTauri);
}

async function loadSmoothScrollWasm(): Promise<void> {
  try {
    const resp = await fetch("/wasm/xuanji_smooth_scroll.wasm");
    if (!resp.ok) return;
    const bytes = await resp.arrayBuffer();
    const { instance } = await WebAssembly.instantiate(bytes, {});
    wasmExports = instance.exports as unknown as ScrollWasmExports;
  } catch {
    // Keep JS spring fallback silently
  }
}

function getScrollTop(el: HTMLElement | Window): number {
  if (el === window) {
    return window.scrollY || document.documentElement.scrollTop || document.body.scrollTop || 0;
  }
  return (el as HTMLElement).scrollTop;
}

function getMaxScroll(el: HTMLElement | Window): number {
  if (el === window) {
    const doc = document.documentElement;
    return Math.max(0, Math.max(doc.scrollHeight, document.body.scrollHeight) - window.innerHeight);
  }
  const h = el as HTMLElement;
  return Math.max(0, h.scrollHeight - h.clientHeight);
}

function setScrollTop(el: HTMLElement | Window, y: number): void {
  if (el === window) {
    window.scrollTo({ top: y, behavior: "instant" as ScrollBehavior });
  } else {
    (el as HTMLElement).scrollTop = y;
  }
}

function isScrollableY(el: HTMLElement): boolean {
  if (el.scrollHeight <= el.clientHeight + 2) return false;
  const style = window.getComputedStyle(el);
  const oy = style.overflowY;
  return oy === "auto" || oy === "scroll" || oy === "overlay";
}

function findScrollContainer(start: EventTarget | null, deltaY: number): HTMLElement | Window | null {
  let node = start instanceof HTMLElement ? start : null;
  while (node && node !== document.body && node !== document.documentElement) {
    if (node.dataset?.nativeScroll === "true") return null;
    const tag = node.tagName;
    if (tag === "SELECT" || tag === "TEXTAREA" || tag === "CANVAS") {
      // Allow canvas inside scrollable cards to bubble, but keep textarea/select native when scrollable
      if ((tag === "SELECT" || tag === "TEXTAREA") && node.scrollHeight > node.clientHeight + 2) {
        return null;
      }
    }
    if (isScrollableY(node)) {
      const top = node.scrollTop;
      const max = node.scrollHeight - node.clientHeight;
      const canScrollDown = deltaY > 0 && top < max - 1;
      const canScrollUp = deltaY < 0 && top > 1;
      if (canScrollDown || canScrollUp) {
        return node;
      }
    }
    node = node.parentElement;
  }
  const winMax = getMaxScroll(window);
  if (winMax > 1) return window;
  return null;
}

function getOrCreateTrack(el: HTMLElement | Window): SlotTrack {
  const existing = tracks.get(el);
  if (existing) return existing;
  const slot = nextSlot % 8;
  nextSlot += 1;
  // Evict stale entry sharing the same slot if any
  for (const [k, v] of tracks.entries()) {
    if (v.slot === slot) {
      tracks.delete(k);
      break;
    }
  }
  const pos = getScrollTop(el);
  const track: SlotTrack = { el, slot, cur: pos, tgt: pos, vel: 0, active: false };
  tracks.set(el, track);
  if (wasmExports) {
    wasmExports.scroll_reset(BigInt(slot), BigInt(Math.round(pos * 16)));
  }
  return track;
}

function stepFrame(ts: number): void {
  const dt = lastFrameTs ? Math.min(34, Math.max(4, Math.round(ts - lastFrameTs))) : 16;
  lastFrameTs = ts;
  let anyActive = false;

  for (const track of tracks.values()) {
    if (!track.active) continue;
    const maxPx = getMaxScroll(track.el);
    if (maxPx <= 0) {
      track.active = false;
      continue;
    }
    if (wasmExports) {
      const slotB = BigInt(track.slot);
      const maxQ4 = BigInt(Math.round(maxPx * 16));
      const nextQ4 = wasmExports.scroll_step(slotB, BigInt(dt), maxQ4);
      const stillActive = wasmExports.scroll_is_active(slotB) === 1n;
      if (nextQ4 >= 0n) {
        const nextPx = Number(nextQ4) / 16;
        track.cur = nextPx;
        setScrollTop(track.el, nextPx);
      }
      track.active = stillActive;
      if (stillActive) anyActive = true;
    } else {
      const diff = track.tgt - track.cur;
      track.vel = track.vel * 0.68 + diff * 0.22;
      track.cur = Math.min(maxPx, Math.max(0, track.cur + (track.vel * dt) / 16));
      if (Math.abs(track.tgt - track.cur) <= 0.25 && Math.abs(track.vel) <= 0.25) {
        track.cur = track.tgt;
        track.vel = 0;
        track.active = false;
      } else {
        anyActive = true;
      }
      setScrollTop(track.el, track.cur);
    }
  }

  if (anyActive) {
    rafId = window.requestAnimationFrame(stepFrame);
  } else {
    rafId = 0;
    lastFrameTs = 0;
  }
}

export function installXuanjiSmoothScroll(): void {
  if (installed || typeof window === "undefined") return;
  installed = true;

  if (isSoftwareWebKit()) {
    // Tag root once at boot so CSS disables software-rasterized backdrop blurs & heavy idle repaints,
    // and let native GTK3/WebKitGTK scrolling run directly at 1:1 zero-latency speed.
    document.documentElement.classList.add("xj-sw-webkit");
    return;
  }

  if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
    return;
  }

  void loadSmoothScrollWasm();

  window.addEventListener(
    "wheel",
    (e: WheelEvent) => {
      if (e.defaultPrevented || e.ctrlKey || e.metaKey) return;
      // Only smooth vertical scrolling; leave horizontal gestures native
      if (Math.abs(e.deltaY) < Math.abs(e.deltaX)) return;

      let deltaPx = e.deltaY;
      if (e.deltaMode === 1) deltaPx *= 36; // DOM_DELTA_LINE
      else if (e.deltaMode === 2) deltaPx *= window.innerHeight * 0.85; // DOM_DELTA_PAGE

      // Leave fine high-frequency trackpad micro-deltas native so zero added latency
      const isFineTrackpad = e.deltaMode === 0 && Math.abs(deltaPx) > 0 && Math.abs(deltaPx) < 18 && !Number.isInteger(deltaPx);
      if (isFineTrackpad) return;

      const container = findScrollContainer(e.target, deltaPx);
      if (!container) return;

      const maxPx = getMaxScroll(container);
      if (maxPx <= 1) return;

      e.preventDefault();

      const track = getOrCreateTrack(container);
      const actualPos = getScrollTop(container);
      // Scale mouse wheel step slightly for crisp, airy desktop feel
      const impulsePx = Math.max(-420, Math.min(420, deltaPx * 1.08));

      if (wasmExports) {
        const slotB = BigInt(track.slot);
        const curQ4 = BigInt(Math.round(actualPos * 16));
        const deltaQ4 = BigInt(Math.round(impulsePx * 16));
        const maxQ4 = BigInt(Math.round(maxPx * 16));
        // If user dragged scrollbar externally, re-sync first
        if (track.active && Math.abs(actualPos - track.cur) > 36) {
          wasmExports.scroll_reset(slotB, curQ4);
        }
        wasmExports.scroll_impulse(slotB, curQ4, deltaQ4, maxQ4);
        track.cur = actualPos;
        track.active = true;
      } else {
        if (!track.active || Math.abs(actualPos - track.cur) > 36) {
          track.cur = actualPos;
          track.tgt = actualPos;
          track.vel = 0;
        }
        track.tgt = Math.min(maxPx, Math.max(0, track.tgt + impulsePx));
        track.active = true;
      }

      if (!rafId) {
        lastFrameTs = 0;
        rafId = window.requestAnimationFrame(stepFrame);
      }
    },
    { passive: false }
  );
}
