#!/usr/bin/env python3
"""生成 DSH Pocket 的全套图标资产。

图形语言：一个开口的口袋里探出一条鲸尾 —— 深海 + 装得下东西。
输出：
  icons/ios/        4 张 1024 AppIcon + 4 张 512 LaunchIcon
  icons/android/    mipmap-*/ic_launcher[_*][_round|_foreground].png（5 密度 × 4 主题 × 3 形态）
  icons/preview.png 一排预览
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SS = 4
S = 1024
W = S * SS

THEMES = {
    "AppIcon": dict(
        bg_in=(38, 62, 108), bg_out=(8, 18, 38),
        main=(234, 243, 255), tail=(150, 196, 255), glow=(90, 140, 220),
    ),
    "AppIconFrost": dict(
        bg_in=(240, 246, 255), bg_out=(188, 208, 235),
        main=(26, 44, 74), tail=(62, 106, 178), glow=(255, 255, 255),
    ),
    "AppIconInk": dict(
        bg_in=(32, 34, 40), bg_out=(8, 9, 12),
        main=(242, 243, 248), tail=(176, 190, 210), glow=(90, 96, 110),
    ),
    "AppIconNight": dict(
        bg_in=(52, 34, 92), bg_out=(14, 10, 32),
        main=(238, 230, 255), tail=(168, 140, 224), glow=(120, 90, 190),
    ),
}

# Android 文件名 → 主题
ANDROID_SETS = {
    "": "AppIcon",
    "_frost": "AppIconFrost",
    "_ink": "AppIconInk",
    "_night": "AppIconNight",
}
DENSITIES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
FG_DENSITIES = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}


def radial_bg(w: int, c_in, c_out) -> Image.Image:
    yy, xx = np.mgrid[0:w, 0:w].astype(np.float32)
    cx, cy = w * 0.5, w * 0.42
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (w * 0.78)
    d = np.clip(d, 0.0, 1.0) ** 1.15
    arr = np.zeros((w, w, 3), dtype=np.float32)
    for i in range(3):
        arr[..., i] = c_in[i] + (c_out[i] - c_in[i]) * d
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def soft_glow(w: int, color, center, radius, alpha) -> Image.Image:
    layer = Image.new("L", (w, w), 0)
    d = ImageDraw.Draw(layer)
    r = radius * w
    d.ellipse([center[0] * w - r, center[1] * w - r, center[0] * w + r, center[1] * w + r],
              fill=int(alpha * 255))
    layer = layer.filter(ImageFilter.GaussianBlur(radius * w * 0.45))
    solid = Image.new("RGB", (w, w), color)
    return Image.composite(solid, Image.new("RGB", (w, w), (0, 0, 0)), layer)


def cubic(p0, p1, p2, p3, n=64):
    out = []
    for i in range(n + 1):
        t = i / n
        m = 1 - t
        out.append((
            m**3 * p0[0] + 3 * m * m * t * p1[0] + 3 * m * t * t * p2[0] + t**3 * p3[0],
            m**3 * p0[1] + 3 * m * m * t * p1[1] + 3 * m * t * t * p2[1] + t**3 * p3[1],
        ))
    return out


def draw_pocket(d: ImageDraw.ImageDraw, w: int, color):
    u = w / 1024.0
    cx, cy, r = 512 * u, 566 * u, 246 * u
    d.pieslice([cx - r, cy - r, cx + r, cy + r], start=0, end=180, fill=color)
    lip = 24 * u
    d.rounded_rectangle([cx - r - lip, cy - lip * 0.85, cx + r + lip, cy + lip * 0.85],
                        radius=lip * 0.85, fill=color)


def draw_tail(d: ImageDraw.ImageDraw, w: int, color):
    u = w / 1024.0

    def M(p):
        return (p[0] * u, p[1] * u)

    pts = [M((496, 610))]
    pts += cubic(M((496, 610)), M((494, 596)), M((494, 588)), M((496, 580)))
    pts += cubic(M((496, 580)), M((424, 508)), M((332, 438)), M((272, 372)))
    pts += cubic(M((272, 372)), M((300, 366)), M((332, 372)), M((360, 384)))
    pts += cubic(M((360, 384)), M((420, 418)), M((472, 448)), M((512, 486)))
    pts += cubic(M((512, 486)), M((552, 448)), M((604, 418)), M((664, 384)))
    pts += cubic(M((664, 384)), M((692, 372)), M((724, 366)), M((752, 372)))
    pts += cubic(M((752, 372)), M((692, 438)), M((600, 508)), M((528, 580)))
    pts += cubic(M((528, 580)), M((530, 588)), M((530, 596)), M((528, 610)))
    d.polygon(pts, fill=color)


def subject_layer(w: int, theme: dict) -> Image.Image:
    """透明底的主体（口袋 + 鲸尾 + 气泡）。"""
    layer = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    draw_pocket(d, w, theme["main"])
    draw_tail(d, w, theme["tail"])
    u = w / 1024.0
    for cx, cy, r, a in ((790, 300, 21, 175), (852, 236, 13, 135), (728, 212, 9, 105)):
        d.ellipse([(cx - r) * u, (cy - r) * u, (cx + r) * u, (cy + r) * u],
                  fill=theme["main"] + (a,))
    return layer


def full_icon(theme: dict, size: int = S) -> Image.Image:
    base = radial_bg(W, theme["bg_in"], theme["bg_out"]).convert("RGB")
    glow = soft_glow(W, theme["glow"], (0.5, 0.95), 0.55, 0.35)
    base = Image.blend(base, Image.blend(base, glow, 0.55), 0.45)
    img = Image.alpha_composite(base.convert("RGBA"), subject_layer(W, theme))
    return img.convert("RGB").resize((size, size), Image.Resampling.LANCZOS)


def foreground(theme: dict, size: int, inner: float = 0.70) -> Image.Image:
    """adaptive icon 前景：透明底，主体缩进安全区。"""
    canvas = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    sub = subject_layer(W, theme)
    side = int(W * inner)
    sub = sub.resize((side, side), Image.Resampling.LANCZOS)
    canvas.alpha_composite(sub, ((W - side) // 2, (W - side) // 2))
    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def circular(img: Image.Image) -> Image.Image:
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).ellipse([0, 0, img.size[0] - 1, img.size[1] - 1], fill=255)
    out = img.convert("RGBA")
    out.putalpha(mask)
    return out


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    ios = root / "icons" / "ios"
    andr = root / "icons" / "android"
    ios.mkdir(parents=True, exist_ok=True)
    andr.mkdir(parents=True, exist_ok=True)

    cache = {name: full_icon(t) for name, t in THEMES.items()}

    for name, img in cache.items():
        img.save(ios / f"{name}-1024.png", "PNG", optimize=True)
        img.resize((512, 512), Image.Resampling.LANCZOS).save(
            ios / f"Launch{name.replace('AppIcon', 'Icon')}-512.png", "PNG", optimize=True)

    for suffix, theme_name in ANDROID_SETS.items():
        theme = THEMES[theme_name]
        for dens, px in DENSITIES.items():
            d = andr / f"mipmap-{dens}"
            d.mkdir(parents=True, exist_ok=True)
            base = cache[theme_name].resize((px, px), Image.Resampling.LANCZOS)
            base.save(d / f"ic_launcher{suffix}.png", "PNG", optimize=True)
            circular(base).save(d / f"ic_launcher{suffix}_round.png", "PNG", optimize=True)
        for dens, px in FG_DENSITIES.items():
            d = andr / f"mipmap-{dens}"
            foreground(theme, px).save(d / f"ic_launcher{suffix}_foreground.png", "PNG", optimize=True)

    tiles = [cache[n].resize((256, 256), Image.Resampling.LANCZOS) for n in THEMES]
    sheet = Image.new("RGB", (272 * len(tiles) + 16, 288), (24, 24, 28))
    for i, t in enumerate(tiles):
        sheet.paste(t, (16 + i * 272, 16))
    sheet.save(root / "icons" / "preview.png")

    n_ios = len(list(ios.glob("*.png")))
    n_and = len(list(andr.rglob("*.png")))
    print(f"ios={n_ios} android={n_and}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
