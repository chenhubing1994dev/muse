import { invoke } from "@tauri-apps/api/core";
import { playHealingSfx } from "./ancientHealingAudio";

export interface AtelierSaveResult {
  native: boolean;
  savedPath?: string;
}

export interface AtelierSaveToastState {
  visible: boolean;
  filename: string;
  savedPath: string;
}

type ToastListener = (state: AtelierSaveToastState) => void;
const toastListeners = new Set<ToastListener>();
let toastHideTimer: number | null = null;
let currentToast: AtelierSaveToastState = { visible: false, filename: "", savedPath: "" };

function emitSaveToast(savedPath: string, fallbackName: string) {
  const filename = savedPath.split(/[\\/]/).pop() || fallbackName;
  currentToast = { visible: true, filename, savedPath };
  toastListeners.forEach((fn) => fn(currentToast));
  if (toastHideTimer !== null) window.clearTimeout(toastHideTimer);
  toastHideTimer = window.setTimeout(() => {
    currentToast = { ...currentToast, visible: false };
    toastListeners.forEach((fn) => fn(currentToast));
  }, 6500);
}

export function subscribeAtelierSaveToast(fn: ToastListener): () => void {
  toastListeners.add(fn);
  fn(currentToast);
  return () => toastListeners.delete(fn);
}

export function dismissAtelierSaveToast() {
  currentToast = { ...currentToast, visible: false };
  toastListeners.forEach((fn) => fn(currentToast));
}

function isTauriDesktop(): boolean {
  return typeof (window as unknown as { __TAURI_INTERNALS__?: unknown }).__TAURI_INTERNALS__ !== "undefined";
}

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const res = typeof reader.result === "string" ? reader.result : "";
      const idx = res.indexOf(",");
      resolve(idx >= 0 ? res.slice(idx + 1) : res);
    };
    reader.onerror = () => reject(new Error("读取数据失败"));
    reader.readAsDataURL(blob);
  });
}

export async function saveBase64ToAtelier(dataBase64: string, filename: string): Promise<AtelierSaveResult> {
  try {
    const savedPath = await invoke<string>("save_local_work", {
      filename,
      dataBase64,
    });
    playHealingSfx("complete");
    emitSaveToast(savedPath, filename);
    return { native: true, savedPath };
  } catch {
    return { native: false };
  }
}

export async function saveBlobToAtelier(blob: Blob, filename: string): Promise<AtelierSaveResult> {
  if (isTauriDesktop()) {
    try {
      const b64 = await blobToBase64(blob);
      const savedPath = await invoke<string>("save_local_work", {
        filename,
        dataBase64: b64,
      });
      playHealingSfx("complete");
      emitSaveToast(savedPath, filename);
      return { native: true, savedPath };
    } catch {
      // Fall through to browser download outside Tauri
    }
  }
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.dataset.xuanjiNativeBypass = "1";
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 5000);
  return { native: false };
}

export async function saveUrlToAtelier(objectOrHttpUrl: string, filename: string): Promise<AtelierSaveResult> {
  if (objectOrHttpUrl.startsWith("data:")) {
    const idx = objectOrHttpUrl.indexOf(",");
    const b64 = idx >= 0 ? objectOrHttpUrl.slice(idx + 1) : objectOrHttpUrl;
    if (isTauriDesktop()) {
      return saveBase64ToAtelier(b64, filename);
    }
  }
  const res = await fetch(objectOrHttpUrl);
  const blob = await res.blob();
  return saveBlobToAtelier(blob, filename);
}

export async function openAtelierFile(path: string): Promise<void> {
  await invoke<string>("open_local_file", { path });
}

export async function openAtelierWorksFolder(): Promise<void> {
  await invoke<string>("open_local_folder", { target: "works" });
}

let interceptorInstalled = false;

/**
 * Intercepts all `<a download href="blob:...|data:...">` clicks (both user clicks and programmatic `.click()`)
 * across the entire Tauri desktop WebView so Linux WebKitGTK never silently drops exports.
 */
export function installGlobalAtelierSaveInterceptor() {
  if (interceptorInstalled || typeof window === "undefined" || !isTauriDesktop()) return;
  interceptorInstalled = true;

  const handleAnchorSave = (a: HTMLAnchorElement): boolean => {
    if (a.dataset.xuanjiNativeBypass === "1") return false;
    if (!a.hasAttribute("download")) return false;
    const href = a.getAttribute("href") || a.href || "";
    if (!href.startsWith("blob:") && !href.startsWith("data:")) return false;
    const filename = (a.getAttribute("download") || a.download || "").trim() || `xuanji-work-${Date.now()}.bin`;
    void saveUrlToAtelier(href, filename);
    return true;
  };

  document.addEventListener(
    "click",
    (ev) => {
      const target = ev.target as HTMLElement | null;
      const anchor = target?.closest?.("a[download]") as HTMLAnchorElement | null;
      if (anchor && handleAnchorSave(anchor)) {
        ev.preventDefault();
        ev.stopPropagation();
      }
    },
    true,
  );

  const origClick = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function patchedAnchorClick(this: HTMLAnchorElement) {
    if (handleAnchorSave(this)) {
      return;
    }
    return origClick.call(this);
  };

  window.addEventListener("message", (ev: MessageEvent) => {
    const d = ev?.data;
    if (d && d.type === "xuanji-save-blob" && typeof d.dataBase64 === "string" && typeof d.filename === "string") {
      void saveBase64ToAtelier(d.dataBase64, d.filename);
    }
  });
}
