#!/usr/bin/env python3
"""把 icons/ 下的资产装进上游工作树，并改写 Android 的渐变背景与 themed-icon 矢量。

用法：
  python apply_icons.py --src D:\\dshgo-fork          # 直接改工作树
  python apply_icons.py --src D:\\dshgo-fork --dry-run
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

IOS_MAP = {
    "AppIcon-1024.png": "app/ios/Runner/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png",
    "AppIconFrost-1024.png": "app/ios/Runner/Assets.xcassets/AppIconFrost.appiconset/AppIconFrost-1024.png",
    "AppIconInk-1024.png": "app/ios/Runner/Assets.xcassets/AppIconInk.appiconset/AppIconInk-1024.png",
    "AppIconNight-1024.png": "app/ios/Runner/Assets.xcassets/AppIconNight.appiconset/AppIconNight-1024.png",
    "LaunchIcon-512.png": "app/ios/Runner/Assets.xcassets/LaunchIconMist.imageset/LaunchIconMist.png",
    "LaunchIconFrost-512.png": "app/ios/Runner/Assets.xcassets/LaunchIconFrost.imageset/LaunchIconFrost.png",
    "LaunchIconInk-512.png": "app/ios/Runner/Assets.xcassets/LaunchIconInk.imageset/LaunchIconInk.png",
    "LaunchIconNight-512.png": "app/ios/Runner/Assets.xcassets/LaunchIconNight.imageset/LaunchIconNight.png",
}

BG_COLORS = {
    "ic_launcher_background": ("#FF26406C", "#FF081226"),
    "ic_launcher_frost_background": ("#FFF0F6FF", "#FFBCD0EB"),
    "ic_launcher_ink_background": ("#FF202228", "#FF08090C"),
    "ic_launcher_night_background": ("#FF34225C", "#FF0E0A20"),
}

BG_XML = """<?xml version="1.0" encoding="utf-8"?>
<!-- Launcher background: radial deep-sea gradient matching the app icon art. -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    xmlns:aapt="http://schemas.android.com/aapt"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <path android:pathData="M0,0h108v108h-108z">
        <aapt:attr name="android:fillColor">
            <gradient
                android:type="radial"
                android:centerX="54"
                android:centerY="45"
                android:gradientRadius="80">
                <item android:offset="0" android:color="{inner}" />
                <item android:offset="1" android:color="{outer}" />
            </gradient>
        </aapt:attr>
    </path>
</vector>
"""

MONO_XML = """<?xml version="1.0" encoding="utf-8"?>
<!-- Themed-icon (Android 13+) layer: pocket + whale tail silhouette. -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <path
        android:fillColor="#FFFFFFFF"
        android:pathData="M48,52 L36,34 L43,31 L54,46 L65,31 L72,34 L60,52 Z" />
    <path
        android:fillColor="#FFFFFFFF"
        android:pathData="M32,58 A22,22 0 0 1 76,58 Z" />
    <path
        android:fillColor="#FFFFFFFF"
        android:pathData="M32,52 h44 a3,3 0 0 1 0,6 h-44 a3,3 0 0 1 0,-6 z" />
</vector>
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="上游工作树根目录")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    src = Path(a.src).resolve()
    ios_src = root / "icons" / "ios"
    and_src = root / "icons" / "android"
    res = src / "app/android/app/src/main/res"

    n = 0
    for name, rel in IOS_MAP.items():
        s = ios_src / name
        d = src / rel
        if not s.exists():
            print(f"missing {s}")
            continue
        if not a.dry_run:
            shutil.copyfile(s, d)
        n += 1

    for sub in sorted(and_src.glob("mipmap-*")):
        for f in sorted(sub.glob("*.png")):
            target = res / sub.name / f.name
            if not a.dry_run:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, target)
            n += 1

    for stem, (inner, outer) in BG_COLORS.items():
        target = res / "drawable" / f"{stem}.xml"
        if not a.dry_run:
            target.write_text(BG_XML.format(inner=inner, outer=outer), encoding="utf-8")
        n += 1

    if not a.dry_run:
        (res / "drawable" / "ic_launcher_monochrome.xml").write_text(MONO_XML, encoding="utf-8")
    n += 1

    print(("[dry-run] " if a.dry_run else "") + f"{n} assets applied to {src}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
