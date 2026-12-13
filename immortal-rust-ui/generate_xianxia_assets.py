"""Generate bespoke GuoFeng ink-wash & celestial Xianxia PNG textures for Muse Immortal Rust UI."""
from __future__ import annotations

import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)


def _fbm_1d(n: int, seed: int, octaves: int = 5, base_freq: float = 2.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    x = np.linspace(0.0, 1.0, n)
    out = np.zeros(n, dtype=np.float64)
    amp = 0.55
    freq = base_freq
    for _ in range(octaves):
        phase = rng.uniform(0.0, 2.0 * math.pi)
        out += amp * np.sin(2.0 * math.pi * freq * x + phase)
        phase2 = rng.uniform(0.0, 2.0 * math.pi)
        out += (amp * 0.5) * np.cos(2.0 * math.pi * (freq * 1.63) * x + phase2)
        amp *= 0.52
        freq *= 2.05
    out = (out - out.min()) / (out.max() - out.min() + 1e-9)
    return out


def _radial_glow(h: int, w: int, cx: float, cy: float, rx: float, ry: float, color: tuple[int, int, int], strength: float) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    d2 = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    g = np.exp(-d2 * 1.8) * strength
    arr = np.zeros((h, w, 3), dtype=np.float64)
    for c in range(3):
        arr[:, :, c] = color[c] * g
    return arr


def _paint_mountain_layer(
    img: np.ndarray,
    ridge: np.ndarray,
    base_y: float,
    height_scale: float,
    top_rgb: tuple[int, int, int],
    bot_rgb: tuple[int, int, int],
    rim_rgb: tuple[int, int, int] | None = None,
    mist_strength: float = 0.35,
) -> None:
    h, w, _ = img.shape
    yy = np.arange(h, dtype=np.float64)[:, None]
    y_ridge = (base_y - ridge * height_scale)[None, :]  # (1, w)
    mask = yy >= y_ridge
    depth = np.clip((yy - y_ridge) / max(h * 0.32, 1.0), 0.0, 1.0)

    layer = np.zeros_like(img)
    for c in range(3):
        layer[:, :, c] = top_rgb[c] * (1.0 - depth) + bot_rgb[c] * depth

    # Subtle mist at mountain base
    mist = np.clip((yy - (base_y + 18.0)) / max(h * 0.25, 1.0), 0.0, 1.0) * mist_strength
    mist_color = np.array([34.0, 56.0, 72.0])
    layer = layer * (1.0 - mist[:, :, None]) + mist_color[None, None, :] * mist[:, :, None]

    # Soft golden/jade rim light along ridge crest
    if rim_rgb is not None:
        rim = np.exp(-((yy - y_ridge) / 3.2) ** 2) * 0.42
        for c in range(3):
            layer[:, :, c] = np.clip(layer[:, :, c] + rim_rgb[c] * rim, 0.0, 255.0)

    # Smooth 2px anti-aliased edge
    alpha = np.clip((yy - y_ridge + 1.2) / 2.4, 0.0, 1.0)
    img[:] = img * (1.0 - alpha[:, :, None]) + layer * alpha[:, :, None]


def _add_cloud_bands(img: np.ndarray, seed: int, y_center: float, thickness: float, color: tuple[int, int, int], alpha_max: float) -> None:
    h, w, _ = img.shape
    wave1 = _fbm_1d(w, seed=seed, octaves=4, base_freq=1.6)
    wave2 = _fbm_1d(w, seed=seed + 19, octaves=3, base_freq=3.1)
    yy = np.arange(h, dtype=np.float64)[:, None]
    yc = (y_center + (wave1 - 0.5) * thickness * 1.4)[None, :]
    band = np.exp(-((yy - yc) / (thickness * (0.55 + 0.45 * wave2[None, :]))) ** 2)
    a = np.clip(band * alpha_max, 0.0, 0.85)
    for c in range(3):
        img[:, :, c] = img[:, :, c] * (1.0 - a) + color[c] * a


def _add_stars_and_qi(pil_img: Image.Image, seed: int, count: int = 95, gold_ratio: float = 0.35) -> Image.Image:
    rng = np.random.default_rng(seed)
    w, h = pil_img.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for _ in range(count):
        x = int(rng.uniform(0, w))
        y = int(rng.uniform(0, h * 0.62))
        r = float(rng.uniform(0.8, 2.6))
        is_gold = rng.random() < gold_ratio
        col = (245, 205, 110, int(rng.uniform(90, 210))) if is_gold else (155, 235, 225, int(rng.uniform(70, 180)))
        draw.ellipse((x - r, y - r, x + r, y + r), fill=col)
    glow = overlay.filter(ImageFilter.GaussianBlur(radius=1.8))
    base = pil_img.convert("RGBA")
    base = Image.alpha_composite(base, glow)
    base = Image.alpha_composite(base, overlay)
    return base.convert("RGB")


def _draw_pavilion_silhouette(pil_img: Image.Image, cx: int, cy: int, scale: float = 1.0, color: tuple[int, int, int] = (14, 22, 32)) -> Image.Image:
    draw = ImageDraw.Draw(pil_img)
    s = scale
    # Two-tier Xianxia eaves silhouette
    # Base terrace
    draw.rectangle((cx - 42 * s, cy, cx + 42 * s, cy + 12 * s), fill=color)
    # Pillars
    for px in (-24, -8, 8, 24):
        draw.rectangle((cx + px * s - 2 * s, cy - 20 * s, cx + px * s + 2 * s, cy), fill=color)
    # Lower upturned roof
    roof1 = [
        (cx - 54 * s, cy - 18 * s),
        (cx - 32 * s, cy - 30 * s),
        (cx + 32 * s, cy - 30 * s),
        (cx + 54 * s, cy - 18 * s),
        (cx + 42 * s, cy - 14 * s),
        (cx - 42 * s, cy - 14 * s),
    ]
    draw.polygon(roof1, fill=color)
    # Upper story
    draw.rectangle((cx - 20 * s, cy - 42 * s, cx + 20 * s, cy - 28 * s), fill=color)
    # Upper upturned roof + finial
    roof2 = [
        (cx - 38 * s, cy - 40 * s),
        (cx - 14 * s, cy - 54 * s),
        (cx, cy - 64 * s),
        (cx + 14 * s, cy - 54 * s),
        (cx + 38 * s, cy - 40 * s),
        (cx + 26 * s, cy - 37 * s),
        (cx - 26 * s, cy - 37 * s),
    ]
    draw.polygon(roof2, fill=color)
    # Warm lantern glow inside pavilion
    lantern = Image.new("RGBA", pil_img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(lantern)
    ld.ellipse((cx - 12 * s, cy - 18 * s, cx + 12 * s, cy - 2 * s), fill=(255, 200, 95, 165))
    lantern = lantern.filter(ImageFilter.GaussianBlur(radius=5 * s))
    return Image.alpha_composite(pil_img.convert("RGBA"), lantern).convert("RGB")


def generate_main_backdrop() -> Path:
    w, h = 1440, 860
    yy = np.linspace(0.0, 1.0, h)[:, None]
    # Deep ink-indigo to emerald-mist vertical sky gradient
    top = np.array([7.0, 11.0, 20.0])
    mid = np.array([14.0, 26.0, 40.0])
    bot = np.array([10.0, 18.0, 26.0])
    img = np.zeros((h, w, 3), dtype=np.float64)
    upper = np.clip(yy / 0.55, 0.0, 1.0)
    lower = np.clip((yy - 0.55) / 0.45, 0.0, 1.0)
    for c in range(3):
        grad = np.where(yy < 0.55, top[c] * (1 - upper) + mid[c] * upper, mid[c] * (1 - lower) + bot[c] * lower)
        img[:, :, c] = grad

    # Celestial golden moon + jade aurora glow
    img += _radial_glow(h, w, w * 0.78, h * 0.22, w * 0.26, h * 0.26, (238, 186, 82), 0.38)
    img += _radial_glow(h, w, w * 0.78, h * 0.22, w * 0.06, h * 0.09, (255, 236, 175), 0.72)
    img += _radial_glow(h, w, w * 0.28, h * 0.42, w * 0.34, h * 0.22, (42, 168, 155), 0.22)

    # 4 layered GuoFeng ink-wash mountain ranges (far -> near)
    _paint_mountain_layer(img, _fbm_1d(w, 11, 5, 1.8), h * 0.60, h * 0.24, (28, 56, 72), (14, 28, 40), (130, 195, 190), 0.45)
    _add_cloud_bands(img, 21, h * 0.62, 34.0, (120, 185, 185), 0.16)
    _paint_mountain_layer(img, _fbm_1d(w, 33, 5, 2.3), h * 0.72, h * 0.26, (20, 44, 58), (11, 20, 30), (225, 180, 90), 0.38)
    _add_cloud_bands(img, 41, h * 0.74, 40.0, (175, 205, 210), 0.18)
    _paint_mountain_layer(img, _fbm_1d(w, 55, 5, 2.9), h * 0.86, h * 0.24, (13, 25, 36), (7, 11, 18), (64, 180, 165), 0.22)
    _add_cloud_bands(img, 67, h * 0.89, 30.0, (95, 145, 155), 0.14)

    # Subtle Xuan paper grain
    rng = np.random.default_rng(99)
    grain = rng.normal(0.0, 2.2, size=(h, w, 1))
    img = np.clip(img + grain, 0.0, 255.0).astype(np.uint8)

    pil_img = Image.fromarray(img, mode="RGB")
    pil_img = _add_stars_and_qi(pil_img, seed=108, count=120, gold_ratio=0.4)
    pil_img = _draw_pavilion_silhouette(pil_img, int(w * 0.82), int(h * 0.63), scale=0.85, color=(12, 20, 30))

    out = ASSETS_DIR / "xianxia_bg.png"
    pil_img.save(out, optimize=True)
    return out


def generate_hero_banner() -> Path:
    w, h = 1120, 210
    yy = np.linspace(0.0, 1.0, h)[:, None]
    xx = np.linspace(0.0, 1.0, w)[None, :]
    img = np.zeros((h, w, 3), dtype=np.float64)
    img[:, :, 0] = 10.0 + 18.0 * (1.0 - yy) + 12.0 * xx
    img[:, :, 1] = 20.0 + 32.0 * (1.0 - yy) + 14.0 * (1.0 - xx)
    img[:, :, 2] = 34.0 + 30.0 * (1.0 - yy)

    # Golden sunrise & jade spirit river glow
    img += _radial_glow(h, w, w * 0.72, h * 0.38, w * 0.24, h * 0.52, (240, 182, 65), 0.55)
    img += _radial_glow(h, w, w * 0.72, h * 0.38, w * 0.05, h * 0.24, (255, 240, 185), 0.85)
    img += _radial_glow(h, w, w * 0.22, h * 0.55, w * 0.28, h * 0.45, (38, 196, 178), 0.34)

    _paint_mountain_layer(img, _fbm_1d(w, 201, 5, 2.4), h * 0.88, h * 0.58, (24, 58, 72), (10, 20, 30), (242, 195, 92), 0.42)
    _add_cloud_bands(img, 209, h * 0.80, 26.0, (210, 228, 225), 0.24)
    _paint_mountain_layer(img, _fbm_1d(w, 215, 4, 3.2), h * 0.98, h * 0.42, (12, 24, 34), (7, 11, 18), (48, 205, 186), 0.20)

    img = np.clip(img, 0.0, 255.0).astype(np.uint8)
    pil_img = Image.fromarray(img, mode="RGB")
    pil_img = _add_stars_and_qi(pil_img, seed=233, count=75, gold_ratio=0.5)
    pil_img = _draw_pavilion_silhouette(pil_img, int(w * 0.83), int(h * 0.62), scale=0.72, color=(13, 21, 31))

    out = ASSETS_DIR / "hero_banner.png"
    pil_img.save(out, optimize=True)
    return out


def generate_sect_banner() -> Path:
    w, h = 1120, 180
    yy = np.linspace(0.0, 1.0, h)[:, None]
    img = np.zeros((h, w, 3), dtype=np.float64)
    img[:, :, 0] = 12.0 + 16.0 * (1.0 - yy)
    img[:, :, 1] = 28.0 + 34.0 * (1.0 - yy)
    img[:, :, 2] = 32.0 + 22.0 * (1.0 - yy)

    # Jade alchemy aura + warm gold furnace light
    img += _radial_glow(h, w, w * 0.78, h * 0.42, w * 0.22, h * 0.55, (45, 212, 191), 0.48)
    img += _radial_glow(h, w, w * 0.62, h * 0.55, w * 0.16, h * 0.45, (234, 179, 8), 0.42)
    _paint_mountain_layer(img, _fbm_1d(w, 307, 5, 2.6), h * 0.92, h * 0.52, (18, 54, 56), (9, 22, 26), (110, 235, 210), 0.35)
    _add_cloud_bands(img, 319, h * 0.82, 22.0, (185, 235, 225), 0.22)

    img = np.clip(img, 0.0, 255.0).astype(np.uint8)
    pil_img = Image.fromarray(img, mode="RGB")
    pil_img = _add_stars_and_qi(pil_img, seed=347, count=65, gold_ratio=0.45)
    pil_img = _draw_pavilion_silhouette(pil_img, int(w * 0.79), int(h * 0.66), scale=0.68, color=(10, 24, 28))

    out = ASSETS_DIR / "sect_hall_banner.png"
    pil_img.save(out, optimize=True)
    return out


if __name__ == "__main__":
    p1 = generate_main_backdrop()
    p2 = generate_hero_banner()
    p3 = generate_sect_banner()
    print(f"Generated: {p1.name} ({p1.stat().st_size}B), {p2.name} ({p2.stat().st_size}B), {p3.name} ({p3.stat().st_size}B)")
