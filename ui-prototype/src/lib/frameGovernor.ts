// ui-prototype/src/lib/frameGovernor.ts
// 璇玑 · 神血 Wasm32 自适应帧率调速与滚动让步器
// Powered by /wasm/xuanji_frame_governor.wasm — yields all decorative canvas draws
// during active scrolling so scrolling stays 100% silky-smooth on WebKitGTK.

import { isSoftwareWebKit } from "./smoothScroll";

interface FrameGovernorExports {
  govern_frame: (
    elapsedMs: bigint,
    isScrolling: bigint,
    isSwWebkit: bigint,
    hidden: bigint,
  ) => bigint;
}

let installed = false;
let wasmExports: FrameGovernorExports | null = null;
let lastScrollTs = 0;

function ensureInstalled(): void {
  if (installed || typeof window === "undefined") return;
  installed = true;

  const markScroll = () => {
    lastScrollTs = performance.now();
  };
  window.addEventListener("wheel", markScroll, { passive: true });
  window.addEventListener("scroll", markScroll, { passive: true, capture: true });

  void (async () => {
    try {
      const resp = await fetch("/wasm/xuanji_frame_governor.wasm");
      if (!resp.ok) return;
      const buf = await resp.arrayBuffer();
      const { instance } = await WebAssembly.instantiate(buf, {});
      wasmExports = instance.exports as unknown as FrameGovernorExports;
    } catch {
      // Keep identical JS fallback silently
    }
  })();
}

/**
 * Returns true only when it is safe and within budget to draw a decorative canvas frame.
 * Yields immediately during active scrolling (180ms window) and throttles to ~24fps on
 * Linux WebKitGTK software rasterizer so scrolling & clicks never drop a frame.
 */
export function shouldRenderCanvasFrame(lastDrawTs: number, nowTs: number): boolean {
  ensureInstalled();
  const isScrolling = nowTs - lastScrollTs < 180 ? 1 : 0;
  const isSw = isSoftwareWebKit() ? 1 : 0;
  const hidden = typeof document !== "undefined" && document.hidden ? 1 : 0;
  const elapsed = lastDrawTs > 0 ? Math.max(0, Math.round(nowTs - lastDrawTs)) : 999;

  if (wasmExports) {
    return wasmExports.govern_frame(
      BigInt(elapsed),
      BigInt(isScrolling),
      BigInt(isSw),
      BigInt(hidden),
    ) === 1n;
  }
  if (hidden || isScrolling) return false;
  return elapsed >= (isSw ? 42 : 16);
}
