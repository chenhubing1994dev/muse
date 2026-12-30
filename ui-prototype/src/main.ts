import { mount } from "svelte";
// Legacy theme sheets load first so the 璇玑 design system (imported by App)
// always wins the cascade. Do not reorder without checking computed styles.
import "../style.css";
import "./workflow.css";
import "./value-studio.css";
import "./cyberpunk.css";
import "./creative-studio.css";
import "./design/motion.css";
import App from "./App.svelte";
import { installXuanjiSmoothScroll } from "./lib/smoothScroll";
import { installXuanjiGlobalMotion } from "./lib/xuanjiMotion";

const target = document.getElementById("app");
if (!target) {
  throw new Error("Xuanji mount point #app was not found");
}

function renderBootError(el: HTMLElement, err: unknown) {
  const msg = err instanceof Error ? `${err.message}\n${err.stack ?? ""}` : String(err);
  el.innerHTML = `<div style="min-height:100vh;padding:32px;background:#f6f1e7;color:#1f2b27;font-family:'Noto Sans CJK SC',sans-serif;">
    <h2 style="margin:0 0 8px;color:#b64234;">璇玑界面启动异常</h2>
    <p style="margin:0 0 12px;font-size:13px;color:#5b6963;">已拦截黑屏并输出诊断信息：</p>
    <pre style="white-space:pre-wrap;background:#fffcf6;border:1px solid #c9a96a;border-radius:10px;padding:12px;font-size:12px;">${msg.replace(/</g, "&lt;")}</pre>
  </div>`;
}

try {
  target.innerHTML = "";
  installXuanjiSmoothScroll();
  installXuanjiGlobalMotion();
  mount(App, { target });
} catch (err) {
  renderBootError(target, err);
}
