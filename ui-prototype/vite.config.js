import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";

export default defineConfig({
  plugins: [svelte()],
  clearScreen: false,
  cacheDir: ".cache/vite",
  optimizeDeps: {    // Svelte's source files are served as native ESM; do not ask esbuild to
    // crawl the protected node_modules tree on this Windows workspace.
    noDiscovery: true,
    include: [],
    exclude: ["svelte", "clsx"],
  },
  server: {
    host: "127.0.0.1",
    port: 1420,
    strictPort: true,
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    // Modern Tauri WebView2 / Chromium supports ESNext natively; skipping esbuild
    // chunk transpile/minify avoids Windows temp-file delete locks (`esbuild-* Access is denied`).
    target: "esnext",
    minify: false,
    rollupOptions: {
      input: {
        main: "index.html",
        showcase: "showcase.html",
        reviewDesk: "review-desk.html",
        unitEconomics: "unit-economics.html",
        consciousnessMap: "consciousness-map.html",
        xuanshuLab: "xuanshu-lab.html",
        evolutionLab: "evolution-lab.html",
        researchBridge: "research-bridge.html",
        videoFactory: "video-factory.html",
        portal: "portal.html",
        os: "os.html",
      },
    },
  },
});
