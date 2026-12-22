# Muse「璇玑 Atelier」Rune Native GPU HUD Prototype

Opt-in native GPU companion HUD prototype powered by [anomalyco/rune](https://github.com/anomalyco/rune) (`dev` @ `8f37e3e`), rendered directly via Vulkan / `wgpu` with zero Chromium/WebView overhead and analytic spring motion (`motion::SNAPPY`).

## Measured CachyOS Benchmark (`rustc 1.100.1`, Vulkan)
- Incremental rebuild: **`1.16s`**
- Cold start → GPU init → CJK render (156 glyphs, 164 GPU instances, 23 layout nodes) → PNG exit: **`0.263s`**
- GPU init: **`25.3 ms`**
- First frame CPU: **`84.34 ms`**
- Output snapshot: `/tmp/muse-atelier-hud.png` (`72 KB`)

## Quick Build (Sparse Checkout)
```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/anomalyco/rune.git /tmp/rune-src
cd /tmp/rune-src && git sparse-checkout set crates themes examples/hello
cp "/run/media/zll/software/AI AGENT/Muse/tools/muse-rune-hud/src/main.rs" examples/hello/src/main.rs
cargo build -p hello && ./target/debug/hello --snap /tmp/muse-atelier-hud.png --scene active
```
