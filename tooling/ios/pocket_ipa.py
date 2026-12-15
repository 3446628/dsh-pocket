#!/usr/bin/env python3
"""Build the DSH Pocket unsigned iOS IPA on Linux -- no Xcode involved.

Why a repack instead of a compile: producing an .ipa from source needs Xcode on
macOS. The upstream project already publishes an unsigned arm64 build for the
exact release we track, so the only work left for this fork is branding. We
therefore take that artifact, replace what is user-visible, and leave every
payload byte that matters (code, frameworks, resources) alone, which keeps the
result installable after self-signing.

Pipeline (fails closed -- no partial IPA is ever left behind):

  1. resolve upstream IPA (http download with sha256 pin, or a local file)
  2. rebuild the four loose AppIcon PNGs from the master 1024x1024 art
  3. rewrite Info.plist brand strings; drop the compiled-icon reference so iOS
     actually reads those loose PNGs
  4. equal-length in-place patch of the Dart AOT snapshot
  5. write the IPA
  6. re-audit the written IPA from scratch; non-zero exit if any check fails

Only third-party dependency: Pillow (image resize).

Usage:
  python tooling/ios/pocket_ipa.py \
      --upstream-url https://.../dsh-go-2.0.0-ios-unsigned.ipa \
      --upstream-sha256 5939a8... \
      --icon tooling/ios/branding/AppIcon-1024.png \
      --out dist/DSH-Pocket-2.0.0-unsigned.ipa \
      --report dist/audit.json
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import plistlib
import re
import struct
import sys
import urllib.request
import zipfile
from pathlib import Path

from PIL import Image

NEW_NAME = "DSH Pocket"
OLD_NAMES = ("DSH Go", "dsh_app")

# Equal-length replacements inside the AOT snapshot. A blanket "dsh-go" -> brand
# rewrite is wrong: most occurrences there are API paths (/dsh-go/v1/...),
# storage keys and model directory names -- changing them breaks networking and
# login. Only the user-visible telemetry sentence is rewritten.
SNAP_PHRASES = (
    ("DSH Go", "Pocket"),
    ("The dsh-go anonymous", "The Pocket anonymous"),
)

# Identity-bearing keys are never touched: bundle id, URL scheme, app group and
# background task ids must stay byte-identical to what the engine expects.
PROTECTED_KEYS = {
    "CFBundleIdentifier",
    "DSHCompanionAccessGroup",
    "BGTaskSchedulerPermittedIdentifiers",
    "UTTypeIdentifier",
    "UIApplicationShortcutItemType",
    "CFBundleURLSchemes",
    "CFBundleURLName",
}

APP = "Payload/Runner.app"
INFO_PLIST = APP + "/Info.plist"
BINARIES = (APP + "/Runner", APP + "/Frameworks/App.framework/App")
SNAPSHOT = APP + "/Frameworks/App.framework/App"

# bundle path -> pixel edge, matching CFBundleIconFiles (incl. iPad variants)
ICON_TARGETS = {
    APP + "/AppIcon60x60@2x.png": 120,
    APP + "/AppIcon60x60@3x.png": 180,
    APP + "/AppIcon76x76@1x~ipad.png": 76,
    APP + "/AppIcon76x76@2x~ipad.png": 152,
}

OLD_BRANDS = (b"DSH Go", b"dsh-go", b"DSHGO")


def log(msg: str) -> None:
    print(msg, flush=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_upstream(args, workdir: Path) -> Path:
    if args.upstream:
        p = Path(args.upstream).resolve()
        if not p.exists():
            raise SystemExit(f"upstream not found: {p}")
        return p
    if not args.upstream_url:
        raise SystemExit("need --upstream or --upstream-url")
    dst = workdir / "upstream.ipa"
    if dst.exists() and dst.stat().st_size > 0:
        log(f"upstream cached: {dst}")
        return dst
    log(f"downloading {args.upstream_url}")
    req = urllib.request.Request(args.upstream_url, headers={"User-Agent": "dsh-pocket-ci"})
    tmp = dst.with_suffix(".part")
    with urllib.request.urlopen(req, timeout=300) as resp, open(tmp, "wb") as f:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total and done % (32 << 20) < (1 << 20):
                log(f"  {done/1048576:.0f}/{total/1048576:.0f} MB")
    tmp.replace(dst)
    log(f"downloaded {dst} ({dst.stat().st_size/1048576:.1f} MB)")
    return dst


def build_icons(master: Path) -> dict[str, bytes]:
    src = Image.open(master)
    if src.mode != "RGBA":
        src = src.convert("RGBA")
    if src.size != (1024, 1024):
        raise SystemExit(f"master icon must be 1024x1024, got {src.size}")
    out = {}
    for name, px in ICON_TARGETS.items():
        buf = io.BytesIO()
        src.resize((px, px), Image.LANCZOS).save(buf, format="PNG", optimize=True)
        out[name] = buf.getvalue()
        log(f"  icon {name} -> {px}x{px} ({len(out[name])} bytes)")
    return out


def rebrand(value, path: str, notes: list[str]):
    if isinstance(value, dict):
        return {k: rebrand(v, f"{path}.{k}" if path else k, notes) for k, v in value.items()}
    if isinstance(value, list):
        return [rebrand(v, path, notes) for v in value]
    if isinstance(value, str):
        if path.rsplit(".", 1)[-1] in PROTECTED_KEYS:
            return value
        out = value
        for old in OLD_NAMES:
            out = out.replace(old, NEW_NAME)
        if out != value:
            notes.append(f"{path}: {value!r} -> {out!r}")
        return out
    return value


def patch_plist(blob: bytes) -> tuple[bytes, list[str], list[str]]:
    data = plistlib.loads(blob)
    notes: list[str] = []
    data = rebrand(data, "", notes)
    # Upstream points the home-screen icon at a compiled "AppIcon" inside
    # Assets.car. We cannot recompile that asset catalog, so drop the reference
    # and let iOS fall back to the loose CFBundleIconFiles PNGs written above.
    # CFBundleAlternateIcons is left alone: it still targets Assets.car.
    dropped: list[str] = []
    for key in ("CFBundleIcons", "CFBundleIcons~ipad"):
        primary = (data.get(key) or {}).get("CFBundlePrimaryIcon")
        if isinstance(primary, dict) and "CFBundleIconName" in primary:
            dropped.append(f"{key}.CFBundlePrimaryIcon.CFBundleIconName="
                           f"{primary.pop('CFBundleIconName')!r}")
    if not notes and not dropped:
        return blob, notes, dropped
    return plistlib.dumps(data, fmt=plistlib.FMT_BINARY), notes, dropped


def patch_snapshot(raw: bytes) -> tuple[bytes, dict[str, int]]:
    counts: dict[str, int] = {}
    for src_s, dst_s in SNAP_PHRASES:
        if len(src_s.encode("latin-1")) != len(dst_s.encode("latin-1")):
            raise SystemExit(f"equal-length constraint broken: {src_s!r} -> {dst_s!r}")
        c = 0
        for enc in ("latin-1", "utf-16-le"):
            o, t = src_s.encode(enc), dst_s.encode(enc)
            c += raw.count(o)
            raw = raw.replace(o, t)
        if c:
            counts[src_s] = c
    return raw, counts


def png_dims(b: bytes):
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return list(struct.unpack(">II", b[16:24]))
    return None


def audit(ipa: Path, upstream: Path) -> dict:
    problems: list[str] = []
    warn: list[str] = []
    z = zipfile.ZipFile(ipa)
    names = z.namelist()
    up = zipfile.ZipFile(upstream)

    info = z.read(INFO_PLIST)
    pl = plistlib.loads(info)
    primary = ((pl.get("CFBundleIcons") or {}).get("CFBundlePrimaryIcon") or {})

    icons = []
    for n in sorted(x for x in names if re.search(r"AppIcon.*\.png$", x)):
        data = z.read(n)
        old = up.read(n) if n in up.namelist() else None
        icons.append({"path": n, "dims": png_dims(data), "bytes": len(data),
                      "changed_vs_upstream": old is None or data != old})
        if old is not None and data == old:
            problems.append(f"icon not replaced: {n}")
    if not icons:
        problems.append("no loose AppIcon*.png in the bundle")
    if primary.get("CFBundleIconName"):
        problems.append("CFBundleIcons.CFBundlePrimaryIcon.CFBundleIconName still set "
                        "-> iOS reads the compiled Assets.car icon, loose PNGs ignored")
    if not primary.get("CFBundleIconFiles"):
        problems.append("CFBundlePrimaryIcon.CFBundleIconFiles missing")

    for pat in OLD_BRANDS:
        if pat in info:
            problems.append(f"old brand bytes left in Info.plist: {pat!r}")

    snap = {}
    if SNAPSHOT in names:
        cur = z.read(SNAPSHOT)
        snap["size"] = len(cur)
        snap["old_brand_counts"] = {p.decode(): cur.count(p) for p in OLD_BRANDS}
        if snap["old_brand_counts"].get("DSH Go"):
            problems.append(f"snapshot still contains {snap['old_brand_counts']['DSH Go']}x 'DSH Go'")
        snap["visible_dsh_go_phrases"] = cur.count(b"The dsh-go anonymous")
        if snap["visible_dsh_go_phrases"]:
            problems.append("snapshot still shows 'The dsh-go anonymous ...'")
        snap["kept_identifier_hits"] = {"dsh-go (url/path/key)": cur.count(b"dsh-go")}
        if SNAPSHOT in up.namelist():
            old = up.read(SNAPSHOT)
            snap["same_length"] = len(old) == len(cur)
            if not snap["same_length"]:
                problems.append("snapshot length changed vs upstream (not an in-place patch)")
            snap["differing_bytes"] = sum(1 for x, y in zip(cur, old) if x != y)
    else:
        problems.append("snapshot binary not found")

    app_sig = [n for n in names if n.startswith(APP + "/_CodeSignature")]
    fw_sig = [n for n in names if "_CodeSignature/" in n and not n.startswith(APP + "/_CodeSignature")]
    signing = {
        "app_level_code_signature": bool(app_sig),
        "framework_code_signature_dirs": sorted({n.split("/_CodeSignature")[0] for n in fw_sig}),
        "has_embedded_provision": APP + "/embedded.mobileprovision" in names,
    }
    if signing["app_level_code_signature"] or signing["has_embedded_provision"]:
        problems.append("bundle still carries an app-level signature/provision profile")
    if fw_sig:
        warn.append("frameworks keep upstream _CodeSignature dirs (re-signed on sideload)")

    arch = None
    if APP + "/Runner" in names:
        head = z.read(APP + "/Runner")[:4096]
        cputype = struct.unpack("<i", head[4:8])[0] if len(head) >= 8 else None
        arch = {"magic": head[:4].hex(), "cputype": cputype}
        if cputype != 0x0100000C:
            warn.append(f"unexpected cputype {cputype} (expected arm64 0x0100000C)")

    return {
        "ipa": str(ipa),
        "sha256": sha256_file(ipa),
        "size_mb": round(ipa.stat().st_size / 1048576, 1),
        "entries": len(names),
        "brand": {k: pl.get(k) for k in ("CFBundleDisplayName", "CFBundleName",
                                         "CFBundleShortVersionString", "CFBundleVersion",
                                         "MinimumOSVersion", "CFBundleIdentifier")},
        "icons": icons,
        "snapshot": snap,
        "signing": signing,
        "arch": arch,
        "problems": problems,
        "warnings": warn,
        "ok": not problems,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upstream", help="local upstream .ipa")
    ap.add_argument("--upstream-url")
    ap.add_argument("--upstream-sha256", default="")
    ap.add_argument("--icon", default="tooling/ios/branding/AppIcon-1024.png")
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", default="")
    a = ap.parse_args()

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = out.parent / "_work"
    work.mkdir(parents=True, exist_ok=True)

    up_path = fetch_upstream(a, work)
    up_sha = sha256_file(up_path)
    log(f"upstream sha256 = {up_sha}")
    if a.upstream_sha256 and a.upstream_sha256.lower() != up_sha:
        raise SystemExit(f"sha256 mismatch: pinned {a.upstream_sha256}, got {up_sha}")

    master = Path(a.icon)
    if not master.exists():
        raise SystemExit(f"master icon missing: {master}")
    log(f"master icon {master} sha256={sha256_file(master)[:16]}...")
    icons = build_icons(master)

    stats = {"icons": len(icons), "plist_strings": 0, "icon_name_dropped": 0, "snapshot": 0}

    with zipfile.ZipFile(up_path) as zf:
        info = zf.infolist()
        present = {i.filename for i in info}
        absent = [n for n in ICON_TARGETS if n not in present]
        if absent:
            log(f"note: upstream lacks {len(absent)} icon slot(s), will append: {absent}")
        payload: dict[str, bytes] = dict(icons)

        plist_blob, notes, dropped = patch_plist(zf.read(INFO_PLIST))
        payload[INFO_PLIST] = plist_blob
        stats["plist_strings"] = len(notes)
        stats["icon_name_dropped"] = len(dropped)
        for n in notes[:20]:
            log(f"  plist {n}")
        for d in dropped:
            log(f"  plist drop {d}")

        for name in BINARIES:
            raw = payload.get(name) or zf.read(name)
            patched, counts = patch_snapshot(raw)
            if len(patched) != len(raw):
                raise SystemExit(f"size changed while patching {name}; refusing to write")
            payload[name] = patched
            stats["snapshot"] += sum(counts.values())
            if counts:
                log(f"  snapshot {name}: " + ", ".join(f"{k!r}={v}" for k, v in counts.items()))

        tmp = out.with_name(out.stem + ".tmp.ipa")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
            for item in info:
                blob = payload.get(item.filename) or zf.read(item.filename)
                zi = zipfile.ZipInfo(item.filename, date_time=item.date_time)
                zi.external_attr = item.external_attr
                zi.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(zi, blob)
            for name in absent:
                zi = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
                zi.external_attr = 0o644 << 16
                zi.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(zi, payload[name])

    if out.exists():
        out.unlink()
    tmp.replace(out)
    log(f"wrote {out} ({out.stat().st_size/1048576:.1f} MB) stats={json.dumps(stats)}")

    rep = audit(out, up_path)
    rep["upstream"] = {"path": str(up_path), "sha256": up_sha}
    rep["stats"] = stats
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    log(json.dumps({k: rep[k] for k in ("ok", "sha256", "size_mb", "problems", "warnings")},
                   ensure_ascii=False, indent=2))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("### DSH Pocket unsigned IPA\n\n")
            f.write(f"- file: `{out.name}`\n- size: {rep['size_mb']} MB\n")
            f.write(f"- sha256: `{rep['sha256']}`\n")
            f.write(f"- bundle: `{rep['brand'].get('CFBundleIdentifier')}` "
                    f"name `{rep['brand'].get('CFBundleDisplayName')}` "
                    f"ver `{rep['brand'].get('CFBundleShortVersionString')}`\n")
            f.write(f"- icons replaced: {len(rep['icons'])}, "
                    f"snapshot patched: {rep['snapshot'].get('differing_bytes')} bytes\n")
            f.write(f"- audit ok: **{rep['ok']}** problems: {rep['problems']}\n")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
