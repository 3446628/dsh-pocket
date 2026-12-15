#!/usr/bin/env python3
"""dsh-go fork rebrand: swap upstream identity for yours.

Only touches what users see and the system keys off:
  iOS      Info.plist (display name / URL scheme / UTType / App Group), pbxproj (Bundle ID), entitlements
  Android  build.gradle.kts (applicationId / appLabel), string literals in Kotlin
  Dart     l10n (app_zh.arb / app_en.arb / parts/*.arb): brand words and repo links

Usage:
  python brand.py --name "DSH Pocket" --bundle com.dshpocket.app --scheme dshpocket \
                  --repo owner/dsh-pocket --dry-run
  # drop --dry-run once the report looks right

Safety rules baked in:
- Code files (.kt/.kts/.swift/.dart/.xml) are edited ONLY inside double-quoted
  string literals, so `package` / `import` lines never move.
- Comments, LICENSE and THIRD_PARTY_NOTICES keep upstream attribution (AGPL).
- Long tokens first: group.x before bare bundle, or the prefix gets clipped.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

UP = {
    "name": "DSH Go",
    "name_alt": "DSH-Go",
    "bundle": "io.github.ccch1mneyyy.dshgo",
    "app_id": "io.github.ccch1mneyyy.dsh_app",
    "group": "group.io.github.ccch1mneyyy.dshgo",
    "scheme": "dshgo",
    "repo": "ccch1mneyyy/dsh-Go",
}

# full-text rewrite (structure files and translation payloads)
WHOLE_SUFFIXES = {".plist", ".pbxproj", ".entitlements", ".arb", ".json"}
# string-literal-only rewrite (source code)
LITERAL_SUFFIXES = {".dart", ".swift", ".kt", ".kts", ".gradle", ".xml"}
SCOPE = ["app/ios", "app/android", "app/lib/l10n", "app/lib/links", "app/lib/hub", "app/lib/shell", "app/lib/settings"]


def build_pairs(name: str, bundle: str, scheme: str, repo: str) -> list[tuple[str, str]]:
    return [
        (UP["group"], "group." + bundle),
        (UP["bundle"] + ".companion-widget", bundle + ".companion-widget"),
        (UP["bundle"] + ".share", bundle + ".share"),
        (UP["bundle"], bundle),
        (UP["app_id"], bundle),
        ("application/vnd." + UP["scheme"] + "+json", "application/vnd." + scheme + "+json"),
        (UP["repo"], repo),
        (UP["name_alt"], name),
        (UP["name"], name),
    ]


def swap_bare_scheme(text: str, old: str, new: str) -> tuple[str, int]:
    pat = re.compile(r"<string>" + re.escape(old) + r"</string>")
    return pat.sub("<string>" + new + "</string>", text), len(pat.findall(text))


def rewrite_literals(text: str, pairs: list[tuple[str, str]]) -> tuple[str, int]:
    """Replace only inside "..." literals; leaves package/import/comment text alone."""
    hits = 0
    out = []
    last = 0
    for m in re.finditer(r'"([^"\\\n]*(?:\\.[^"\\\n]*)*)"', text):
        body = m.group(1)
        new_body = body
        for old, new in pairs:
            if old and old in new_body:
                hits += new_body.count(old)
                new_body = new_body.replace(old, new)
        if new_body != body:
            out.append(text[last:m.start()])
            out.append('"' + new_body + '"')
            last = m.end()
    out.append(text[last:])
    return "".join(out), hits


def iter_files(root: Path):
    for sub in SCOPE:
        base = root / sub
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if p.is_file() and p.suffix in (WHOLE_SUFFIXES | LITERAL_SUFFIXES):
                yield p


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--name", required=True, help="App display name")
    ap.add_argument("--bundle", required=True, help="Bundle ID, e.g. com.you.dshgo")
    ap.add_argument("--scheme", required=True, help="URL scheme, lowercase alnum")
    ap.add_argument("--repo", required=True, help="your GitHub repo owner/name")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if not re.fullmatch(r"[a-z][a-z0-9]*", a.scheme):
        print("scheme must be lowercase alnum starting with a letter", file=sys.stderr)
        return 2
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", a.bundle):
        print("bundle allows only letters, digits, dot, dash, underscore", file=sys.stderr)
        return 2

    root = Path(a.root).resolve()
    pairs = build_pairs(a.name, a.bundle, a.scheme, a.repo)
    # 文案层面只换品牌词与仓库链接，避免把 bundle 写进 UI 文本
    text_pairs = [(UP["name_alt"], a.name), (UP["name"], a.name), (UP["repo"], a.repo)]

    touched: list[tuple[str, int]] = []
    total = 0
    skipped_refs = 0
    for path in iter_files(root):
        try:
            raw = path.read_bytes().decode("utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        suffix = path.suffix
        text = raw
        hits = 0
        if suffix in WHOLE_SUFFIXES:
            for old, new in pairs:
                if old in text:
                    hits += text.count(old)
                    text = text.replace(old, new)
            if suffix in (".plist", ".pbxproj"):
                text, c = swap_bare_scheme(text, UP["scheme"], a.scheme)
                hits += c
        else:
            use = text_pairs if suffix == ".dart" else pairs
            text, hits = rewrite_literals(text, use)
            # source files keep their package/import statements; report if present so nothing hides
            if suffix in (".kt", ".dart") and UP["app_id"] in raw and hits == 0:
                skipped_refs += 1
        if hits:
            touched.append((path.relative_to(root).as_posix(), hits))
            total += hits
            if not a.dry_run:
                path.write_bytes(text.encode("utf-8"))

    print(("[dry-run] " if a.dry_run else "") + f"{total} replacements across {len(touched)} files")
    for rel, n in sorted(touched, key=lambda x: -x[1])[:30]:
        print(f"  {n:4d}  {rel}")
    if len(touched) > 30:
        print(f"  ... {len(touched) - 30} more files")
    if skipped_refs:
        print()
        print(f"{skipped_refs} code files keep the upstream package path (expected: Kotlin/Dart "
              "package names are not user-visible and must match the directory layout)")

    print("\nManual follow-ups (deliberately untouched):")
    print("  - app/assets/brand/ and AppIcon*.appiconset / mipmap-* image assets")
    print("  - upstream attribution in comments, LICENSE, THIRD_PARTY_NOTICES, About page (AGPL)")
    print("  - NS*UsageDescription permission strings, if you want your own wording")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
