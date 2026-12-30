import { invoke } from "@tauri-apps/api/core";

export interface AtelierSaveResult {
  native: boolean;
  savedPath?: string;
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

export async function saveBlobToAtelier(blob: Blob, filename: string): Promise<AtelierSaveResult> {
  try {
    const b64 = await blobToBase64(blob);
    const savedPath = await invoke<string>("save_local_work", {
      filename,
      dataBase64: b64,
    });
    return { native: true, savedPath };
  } catch {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 5000);
    return { native: false };
  }
}

export async function saveUrlToAtelier(objectOrHttpUrl: string, filename: string): Promise<AtelierSaveResult> {
  const res = await fetch(objectOrHttpUrl);
  const blob = await res.blob();
  return saveBlobToAtelier(blob, filename);
}

export async function openAtelierFile(path: string): Promise<void> {
  await invoke<string>("open_local_file", { path });
}
