#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Non-destructive build-time injector for PiliPlusTV.

Usage:
    python3 tv_plugin/inject.py apply   # Inject TV plugin hooks (idempotent)
    python3 tv_plugin/inject.py revert  # Remove all hooks and restore exact upstream files
    python3 tv_plugin/inject.py check   # Report status of all 8 target files
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Tuple

ROOT = Path(__file__).resolve().parent.parent

DART_IMPORT = "import 'package:PiliPlus/plugin/piliplus_tv/piliplus_tv.dart';"
MARKER_START = "// [PiliPlusTV:START]"
MARKER_END = "// [PiliPlusTV:END]"
XML_START = "<!-- [PiliPlusTV:START] -->"
XML_END = "<!-- [PiliPlusTV:END] -->"


def read_text(rel_path: str) -> Tuple[str, str]:
    """Read file preserving exact newline convention."""
    path = ROOT / rel_path
    with path.open("r", encoding="utf-8", newline="") as f:
        text = f.read()
    eol = "\r\n" if "\r\n" in text else "\n"
    return text, eol


def write_text(rel_path: str, text: str) -> None:
    path = ROOT / rel_path
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(text)


def add_dart_import(text: str, eol: str) -> str:
    if DART_IMPORT in text:
        return text
    lines = text.splitlines(keepends=True)
    last_import_idx = -1
    for i, line in enumerate(lines):
        if line.lstrip().startswith("import "):
            last_import_idx = i
    if last_import_idx < 0:
        return f"{MARKER_START}{eol}{DART_IMPORT}{eol}{MARKER_END}{eol}{text}"
    insert_at = last_import_idx + 1
    block = f"{MARKER_START}{eol}{DART_IMPORT}{eol}{MARKER_END}{eol}"
    lines.insert(insert_at, block)
    return "".join(lines)


def remove_dart_import(text: str) -> str:
    pattern = re.compile(
        r"// \[PiliPlusTV:START\]\r?\n"
        + re.escape(DART_IMPORT)
        + r"\r?\n// \[PiliPlusTV:END\]\r?\n"
    )
    return pattern.sub("", text)


def find_matching_paren(text: str, open_idx: int) -> int:
    """Find matching ')' for '(' at open_idx, ignoring strings and comments."""
    depth = 0
    i = open_idx
    n = len(text)
    while i < n:
        ch = text[i]
        # Line comment
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            nl = text.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        # Block comment
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        # String literal
        if ch in ("'", '"'):
            quote = ch
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError(f"Unmatched '(' at index {open_idx}")


# ---------------------------------------------------------------------------
# 1. lib/main.dart
# ---------------------------------------------------------------------------
MAIN_ANCHOR = "  ScaledWidgetsFlutterBinding.instance.scaleFactor = Pref.uiScale;"


def apply_main(text: str, eol: str) -> str:
    if "PiliPlusTvPlugin.initDefaults();" in text:
        return text
    text = add_dart_import(text, eol)
    if MAIN_ANCHOR not in text:
        raise ValueError("Anchor not found in lib/main.dart")
    hook = (
        f"  {MARKER_START}{eol}"
        f"  await PiliPlusTvPlugin.initDefaults();{eol}"
        f"  {MARKER_END}{eol}"
    )
    return text.replace(MAIN_ANCHOR, hook + MAIN_ANCHOR, 1)


def revert_main(text: str) -> str:
    text = remove_dart_import(text)
    pattern = re.compile(
        r"  // \[PiliPlusTV:START\]\r?\n"
        r"  await PiliPlusTvPlugin\.initDefaults\(\);\r?\n"
        r"  // \[PiliPlusTV:END\]\r?\n"
    )
    return pattern.sub("", text)


def check_main(text: str) -> bool:
    return DART_IMPORT in text and "PiliPlusTvPlugin.initDefaults();" in text


# ---------------------------------------------------------------------------
# 2. lib/utils/recommend_filter.dart
# ---------------------------------------------------------------------------
FILTER_ANCHOR = "  static bool filterWithExempt(BaseVideoItemModel videoItem) {"


def apply_recommend_filter(text: str, eol: str) -> str:
    if "RcmdDateFilter.filter(" in text:
        return text
    text = add_dart_import(text, eol)
    if FILTER_ANCHOR not in text:
        raise ValueError("Anchor not found in lib/utils/recommend_filter.dart")
    hook = (
        f"{FILTER_ANCHOR}{eol}"
        f"    {MARKER_START}{eol}"
        f"    if (RcmdDateFilter.filter(videoItem.pubdate)) {{{eol}"
        f"      return true;{eol}"
        f"    }}{eol}"
        f"    {MARKER_END}"
    )
    return text.replace(FILTER_ANCHOR, hook, 1)


def revert_recommend_filter(text: str) -> str:
    text = remove_dart_import(text)
    pattern = re.compile(
        r"\r?\n    // \[PiliPlusTV:START\]\r?\n"
        r"    if \(RcmdDateFilter\.filter\(videoItem\.pubdate\)\) \{\r?\n"
        r"      return true;\r?\n"
        r"    \}\r?\n"
        r"    // \[PiliPlusTV:END\]"
    )
    return pattern.sub("", text)


def check_recommend_filter(text: str) -> bool:
    return DART_IMPORT in text and "RcmdDateFilter.filter(" in text


# ---------------------------------------------------------------------------
# 3. lib/pages/rcmd/controller.dart
# ---------------------------------------------------------------------------
RCMD_CTL_START_RE = re.compile(
    r"(  @override\r?\n  Future<LoadingState> customGetData\(\) \{\r?\n)"
    r"    return (switch \(rcmdSource\) \{[\s\S]*?\n    \};)"
)


def apply_rcmd_controller(text: str, eol: str) -> str:
    if "RcmdDateFilter.fetchRcmd(" in text:
        return text
    text = add_dart_import(text, eol)
    m = RCMD_CTL_START_RE.search(text)
    if not m:
        raise ValueError("customGetData switch not found in lib/pages/rcmd/controller.dart")
    header = m.group(1)
    switch_body = m.group(2)
    # Remove trailing semicolon from switch expression to embed inside closure
    assert switch_body.endswith("};")
    switch_expr = switch_body[:-1].replace("freshIdx: page", "freshIdx: idx")
    # Indent switch body by 2 extra spaces inside fetch closure
    lines = switch_expr.splitlines()
    indented = eol.join("  " + line for line in lines)
    wrapped = (
        f"{header}"
        f"    {MARKER_START}{eol}"
        f"    return RcmdDateFilter.fetchRcmd({eol}"
        f"      page: page,{eol}"
        f"      isAppSource: rcmdSource == RcmdSource.app,{eol}"
        f"      fetch: (idx) => {indented.lstrip()},{eol}"
        f"    );{eol}"
        f"    {MARKER_END}"
    )
    return text[: m.start()] + wrapped + text[m.end() :]


def revert_rcmd_controller(text: str) -> str:
    text = remove_dart_import(text)
    pattern = re.compile(
        r"    // \[PiliPlusTV:START\]\r?\n"
        r"    return RcmdDateFilter\.fetchRcmd\(\r?\n"
        r"      page: page,\r?\n"
        r"      isAppSource: rcmdSource == RcmdSource\.app,\r?\n"
        r"      fetch: \(idx\) => (switch \(rcmdSource\) \{[\s\S]*?\n      \}),\r?\n"
        r"    \);\r?\n"
        r"    // \[PiliPlusTV:END\]"
    )
    m = pattern.search(text)
    if not m:
        return text
    inner_switch = m.group(1).replace("freshIdx: idx", "freshIdx: page")
    lines = inner_switch.splitlines()
    # Unindent lines 1..end by 2 spaces
    restored_lines = [lines[0]] + [
        line[2:] if line.startswith("  ") else line for line in lines[1:]
    ]
    eol = "\r\n" if "\r\n" in m.group(0) else "\n"
    restored = f"    return {eol.join(restored_lines)};"
    return text[: m.start()] + restored + text[m.end() :]


def check_rcmd_controller(text: str) -> bool:
    return DART_IMPORT in text and "RcmdDateFilter.fetchRcmd(" in text


# ---------------------------------------------------------------------------
# 4. lib/pages/setting/models/recommend_settings.dart
# ---------------------------------------------------------------------------
RCMD_SETTINGS_RE = re.compile(
    r"(List<SettingsModel> get recommendSettings => \[[\s\S]*?\r?\n)(\];)"
)


def apply_recommend_settings(text: str, eol: str) -> str:
    if "...RcmdDateFilter.settingsModels," in text:
        return text
    text = add_dart_import(text, eol)
    m = RCMD_SETTINGS_RE.search(text)
    if not m:
        raise ValueError("recommendSettings list not found in lib/pages/setting/models/recommend_settings.dart")
    insert = (
        f"  {MARKER_START}{eol}"
        f"  ...RcmdDateFilter.settingsModels,{eol}"
        f"  {MARKER_END}{eol}"
    )
    return text[: m.start(2)] + insert + m.group(2) + text[m.end(2) :]


def revert_recommend_settings(text: str) -> str:
    text = remove_dart_import(text)
    pattern = re.compile(
        r"  // \[PiliPlusTV:START\]\r?\n"
        r"  \.\.\.RcmdDateFilter\.settingsModels,\r?\n"
        r"  // \[PiliPlusTV:END\]\r?\n"
    )
    return pattern.sub("", text)


def check_recommend_settings(text: str) -> bool:
    return DART_IMPORT in text and "...RcmdDateFilter.settingsModels," in text


# ---------------------------------------------------------------------------
# 5. lib/pages/video/widgets/player_focus.dart
# ---------------------------------------------------------------------------
PLAYER_FOCUS_ANCHOR = "    final key = event.logicalKey;"


def apply_player_focus(text: str, eol: str) -> str:
    if "TvRemote.handlePlayerKey(" in text:
        return text
    text = add_dart_import(text, eol)
    if PLAYER_FOCUS_ANCHOR not in text:
        raise ValueError("Anchor not found in lib/pages/video/widgets/player_focus.dart")
    hook = (
        f"{PLAYER_FOCUS_ANCHOR}{eol}"
        f"    {MARKER_START}{eol}"
        f"    if (TvRemote.handlePlayerKey({eol}"
        f"      event: event,{eol}"
        f"      plPlayerController: plPlayerController,{eol}"
        f"      onSendDanmaku: onSendDanmaku,{eol}"
        f"      canPlay: canPlay,{eol}"
        f"    )) {{{eol}"
        f"      return true;{eol}"
        f"    }}{eol}"
        f"    {MARKER_END}"
    )
    return text.replace(PLAYER_FOCUS_ANCHOR, hook, 1)


def revert_player_focus(text: str) -> str:
    text = remove_dart_import(text)
    pattern = re.compile(
        r"\r?\n    // \[PiliPlusTV:START\]\r?\n"
        r"    if \(TvRemote\.handlePlayerKey\([\s\S]*?\)\) \{\r?\n"
        r"      return true;\r?\n"
        r"    \}\r?\n"
        r"    // \[PiliPlusTV:END\]"
    )
    return pattern.sub("", text)


def check_player_focus(text: str) -> bool:
    return DART_IMPORT in text and "TvRemote.handlePlayerKey(" in text


# ---------------------------------------------------------------------------
# 6. lib/pages/home/view.dart
# ---------------------------------------------------------------------------
HOME_COLUMN_ANCHOR = "    return Column("


def apply_home_view(text: str, eol: str) -> str:
    if "TvRemote.wrapHome(" in text:
        return text
    text = add_dart_import(text, eol)
    start = text.find(HOME_COLUMN_ANCHOR)
    if start < 0:
        raise ValueError("return Column( not found in lib/pages/home/view.dart")
    open_paren = text.index("(", start)
    close_paren = find_matching_paren(text, open_paren)
    semi = text.index(";", close_paren)
    original_column = text[start + len("    return ") : semi]
    lines = original_column.splitlines()
    indented = eol.join("  " + line if i > 0 else line for i, line in enumerate(lines))
    wrapped = (
        f"    {MARKER_START}{eol}"
        f"    return TvRemote.wrapHome({eol}"
        f"      onRefresh: _homeController.onRefresh,{eol}"
        f"      child: {indented},{eol}"
        f"    );{eol}"
        f"    {MARKER_END}"
    )
    return text[:start] + wrapped + text[semi + 1 :]


def revert_home_view(text: str) -> str:
    text = remove_dart_import(text)
    pattern = re.compile(
        r"    // \[PiliPlusTV:START\]\r?\n"
        r"    return TvRemote\.wrapHome\(\r?\n"
        r"      onRefresh: _homeController\.onRefresh,\r?\n"
        r"      child: (Column\([\s\S]*?\)),\r?\n"
        r"    \);\r?\n"
        r"    // \[PiliPlusTV:END\]"
    )
    m = pattern.search(text)
    if not m:
        return text
    inner = m.group(1)
    lines = inner.splitlines()
    restored_lines = [lines[0]] + [
        line[2:] if line.startswith("  ") else line for line in lines[1:]
    ]
    eol = "\r\n" if "\r\n" in m.group(0) else "\n"
    return text[: m.start()] + "    return " + eol.join(restored_lines) + ";" + text[m.end() :]


def check_home_view(text: str) -> bool:
    return DART_IMPORT in text and "TvRemote.wrapHome(" in text


# ---------------------------------------------------------------------------
# 7. android/app/build.gradle.kts
# ---------------------------------------------------------------------------
GRADLE_ANCHOR = "        versionName = flutter.versionName"


def apply_gradle(text: str, eol: str) -> str:
    if 'abiFilters += listOf("armeabi-v7a", "arm64-v8a")' in text:
        return text
    if GRADLE_ANCHOR not in text:
        raise ValueError("Anchor not found in android/app/build.gradle.kts")
    hook = (
        f"{GRADLE_ANCHOR}{eol}"
        f"        {MARKER_START}{eol}"
        f"        ndk {{{eol}"
        f'            abiFilters += listOf("armeabi-v7a", "arm64-v8a"){eol}'
        f"        }}{eol}"
        f"        {MARKER_END}"
    )
    return text.replace(GRADLE_ANCHOR, hook, 1)


def revert_gradle(text: str) -> str:
    pattern = re.compile(
        r"\r?\n        // \[PiliPlusTV:START\]\r?\n"
        r"        ndk \{\r?\n"
        r'            abiFilters \+= listOf\("armeabi-v7a", "arm64-v8a"\)\r?\n'
        r"        \}\r?\n"
        r"        // \[PiliPlusTV:END\]"
    )
    return pattern.sub("", text)


def check_gradle(text: str) -> bool:
    return 'abiFilters += listOf("armeabi-v7a", "arm64-v8a")' in text


# ---------------------------------------------------------------------------
# 8. android/app/src/main/AndroidManifest.xml
# ---------------------------------------------------------------------------
MANIFEST_APP_ANCHOR = '    <application xmlns:tools="http://schemas.android.com/tools"'
MANIFEST_BANNER_ATTR = 'android:banner="@mipmap/ic_launcher"'
MANIFEST_LAUNCHER_ANCHOR = '                <category android:name="android.intent.category.LAUNCHER" />'


def apply_manifest(text: str, eol: str) -> str:
    if XML_START in text:
        return text
    if MANIFEST_APP_ANCHOR not in text:
        raise ValueError("<application> anchor not found in AndroidManifest.xml")
    if MANIFEST_LAUNCHER_ANCHOR not in text:
        raise ValueError("LAUNCHER category anchor not found in AndroidManifest.xml")

    features = (
        f"    {XML_START}{eol}"
        f'    <uses-feature android:name="android.hardware.touchscreen" android:required="false" />{eol}'
        f'    <uses-feature android:name="android.software.leanback" android:required="false" />{eol}'
        f"    {XML_END}{eol}"
    )
    text = text.replace(MANIFEST_APP_ANCHOR, features + MANIFEST_APP_ANCHOR, 1)

    if MANIFEST_BANNER_ATTR not in text:
        text = text.replace(
            '        android:label="@string/app_name"',
            f'        android:label="@string/app_name"{eol}        {MANIFEST_BANNER_ATTR}',
            1,
        )

    leanback_cat = (
        f"{MANIFEST_LAUNCHER_ANCHOR}{eol}"
        f"                {XML_START}{eol}"
        f'                <category android:name="android.intent.category.LEANBACK_LAUNCHER" />{eol}'
        f"                {XML_END}"
    )
    text = text.replace(MANIFEST_LAUNCHER_ANCHOR, leanback_cat, 1)
    return text


def revert_manifest(text: str) -> str:
    features_re = re.compile(
        r"    <!-- \[PiliPlusTV:START\] -->\r?\n"
        r'    <uses-feature android:name="android\.hardware\.touchscreen" android:required="false" />\r?\n'
        r'    <uses-feature android:name="android\.software\.leanback" android:required="false" />\r?\n'
        r"    <!-- \[PiliPlusTV:END\] -->\r?\n"
    )
    text = features_re.sub("", text)
    banner_re = re.compile(r'\r?\n        android:banner="@mipmap/ic_launcher"')
    text = banner_re.sub("", text)
    leanback_re = re.compile(
        r"\r?\n                <!-- \[PiliPlusTV:START\] -->\r?\n"
        r'                <category android:name="android\.intent\.category\.LEANBACK_LAUNCHER" />\r?\n'
        r"                <!-- \[PiliPlusTV:END\] -->"
    )
    text = leanback_re.sub("", text)
    return text


def check_manifest(text: str) -> bool:
    return (
        "android.intent.category.LEANBACK_LAUNCHER" in text
        and "android.software.leanback" in text
        and MANIFEST_BANNER_ATTR in text
    )


TARGETS = [
    ("lib/main.dart", apply_main, revert_main, check_main),
    ("lib/utils/recommend_filter.dart", apply_recommend_filter, revert_recommend_filter, check_recommend_filter),
    ("lib/pages/rcmd/controller.dart", apply_rcmd_controller, revert_rcmd_controller, check_rcmd_controller),
    ("lib/pages/setting/models/recommend_settings.dart", apply_recommend_settings, revert_recommend_settings, check_recommend_settings),
    ("lib/pages/video/widgets/player_focus.dart", apply_player_focus, revert_player_focus, check_player_focus),
    ("lib/pages/home/view.dart", apply_home_view, revert_home_view, check_home_view),
    ("android/app/build.gradle.kts", apply_gradle, revert_gradle, check_gradle),
    ("android/app/src/main/AndroidManifest.xml", apply_manifest, revert_manifest, check_manifest),
]


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("apply", "revert", "check"):
        print("Usage: python3 tv_plugin/inject.py <apply|revert|check>")
        return 2

    cmd = sys.argv[1]
    if cmd == "apply":
        for rel_path, apply_fn, _, _ in TARGETS:
            text, eol = read_text(rel_path)
            updated = apply_fn(text, eol)
            if updated != text:
                write_text(rel_path, updated)
                print(f"[APPLIED] {rel_path}")
            else:
                print(f"[SKIP]    {rel_path} (already applied)")
        return 0

    if cmd == "revert":
        for rel_path, _, revert_fn, _ in TARGETS:
            text, _ = read_text(rel_path)
            updated = revert_fn(text)
            if updated != text:
                write_text(rel_path, updated)
                print(f"[REVERT]  {rel_path}")
            else:
                print(f"[CLEAN]   {rel_path}")
        return 0

    # check
    all_applied = True
    all_clean = True
    for rel_path, _, _, check_fn in TARGETS:
        text, _ = read_text(rel_path)
        applied = check_fn(text)
        has_marker = MARKER_START in text or XML_START in text
        if applied:
            all_clean = False
            print(f"[applied] {rel_path}")
        elif has_marker:
            all_applied = False
            all_clean = False
            print(f"[partial] {rel_path}")
        else:
            all_applied = False
            print(f"[clean]   {rel_path}")

    if all_applied:
        print("Status: all 8 TV plugin hooks are APPLIED.")
        return 0
    if all_clean:
        print("Status: all 8 upstream files are CLEAN.")
        return 0
    print("Status: INCONSISTENT partial state detected.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
