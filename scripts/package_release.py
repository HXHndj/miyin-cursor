"""Reusable release packager for Miyin Cursor (Crimson Air).

Strictly consumes locked master assets under `master-assets/` and locked exported
cursors under `cursors/crimson-air/export/` without modifying any source or export
files.

Zero-Jump Character Layout (`170x170` unified canvas):
  - Miyin 104x114 chibi head is pinned at `CHAR_POS_170 = (63, 53)` across all 17 cursors.
  - All 15 everyday cursors (`01..06, 08..15, 17`) share the exact unified hotspot
    `UNIFIED_ANCHOR_170 = (25, 25)` so Miyin has 0.00 px jump when switching states.
  - `07-handwriting` and `16-location-select` share the exact same X hotspot `(25, 45)`
    to keep pencil/pin tips crisp with >= 3 px clearance.
  - All 17 Crimson Air symbols are composited at 1:1 native 64x64 full size with 0 px
    overlap against rotated ears (even at +-17 deg RotSprite peak).

Full 17/17 Animated Coverage (default):
  - Character edition (`Miyin-CrimsonAir-v<version>/`) delivers 17/17 animated `.ani`
    cursors using native 104x114 RotSprite ear-twitch + 7 zero-drift eye states, with
    every step capped at MAX_STEP_JIFFIES = 7 (<= 117 ms) to prevent Windows cold-start
    cursor-switch lag, and 5-tier (128/96/64/48/32) lossless PNG RGBA frames.
  - Pure edition (`Miyin-CrimsonAir-Pure-v<version>/`) delivers 17/17 static `.cur`
    symbols directly from locked `cursors/crimson-air/export/cur/`.

Usage:
  python -B scripts/package_release.py --version 0.1.0
  python -B scripts/package_release.py --version 0.1.0 --static-only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ani_codec import (
    MAX_STEP_JIFFIES,
    build_multires_cur_frame,
    encode_ani,
    ms_to_jiffies,
    parse_ani_blob,
)
from build_ear_twitch_gif import render_frame_104
from cur_codec import CURSOR_SPECS, STATIC_CUR_SIZES, _clean_transparent_rgb
from verify_release import verify_release

MASTER_DIR = REPO_DIR / "master-assets"
EAR_DIR = MASTER_DIR / "ear-layers"
DIFF_DIR = MASTER_DIR / "eye-diffs"
EXPORT_DIR = REPO_DIR / "cursors" / "crimson-air" / "export"

# Unified Zero-Jump Character Composition Geometry (170x170 canvas):
# Keeps all 17 symbols at 1:1 native 64x64 size with >=3px clearance even at +-17 deg ear twitch,
# while pinning all 15 common cursors to identical hotspot (25, 25) -> 0px Miyin jump!
CHAR_CANVAS_SIZE = 170
UNIFIED_ANCHOR_170 = (25, 25)
CHAR_POS_170 = (63, 53)
SPECIAL_ANCHOR_Y_170 = {
    "07-handwriting": 45,
    "16-location-select": 45,
}
ROTSPRITE_PAD = 14

INDEX_TO_MANIFEST_KEY = (
    "01-normal-select",
    "02-help-select",
    "03-work",
    "04-busy",
    "05-precision-select",
    "06-text-select",
    "07-handwriting",
    "08-unavailable",
    "09-vertical-resize",
    "10-horizontal-resize",
    "11-diagonal-resize-nw-se",
    "12-diagonal-resize-ne-sw",
    "13-move",
    "14-alternate-select",
    "15-link",
    "16-location-select",
    "17-person-select",
)

# Full 17/17 Animated Cursor Timelines for Miyin Character Edition.
# Every step is (eye_diff_key, left_ear_deg, right_ear_deg, duration_ms).
# Strictly uses native 104x114 RotSprite ear rotation + 7 zero-drift locked eye states.
# Elastic bounce curves mirror Icy Wolf v5.2.2 (~50-67ms keyframe cadence; long holds split <= 7j).
ANIMATION_TIMELINES: dict[str, dict[str, object]] = {
    "01-normal-select": {
        "ani_name": "Normal Select.ani",
        "title": "Miyin Normal Select",
        "base_eye": "open",
        "desc": "自然四阶丝滑眨眼 + 左右耳交替弹性大晃耳",
        "steps": [
            ("open",    0.0,   0.0, 1300),
            ("half",    0.0,   0.0,   50),
            ("almost",  0.0,   0.0,   50),
            ("closed",  0.0,   0.0,   67),
            ("almost",  0.0,   0.0,   50),
            ("half",    0.0,   0.0,   50),
            ("open",    0.0,   0.0, 1150),
            # Right ear elastic flick
            ("open",    0.0,  -9.0,   50),
            ("open",    0.0, -16.0,   67),
            ("open",    0.0,  +4.5,   50),
            ("open",    0.0,  -5.5,   50),
            ("open",    0.0,  +2.0,   50),
            ("open",    0.0,   0.0,  950),
            # Left ear elastic flick
            ("open",   +9.0,   0.0,   50),
            ("open",  +15.0,   0.0,   67),
            ("open",   -4.0,   0.0,   50),
            ("open",   +4.5,   0.0,   50),
            ("open",   -1.5,   0.0,   50),
            ("open",    0.0,   0.0,  350),
        ],
    },
    "02-help-select": {
        "ani_name": "Help Select.ani",
        "title": "Miyin Help Select",
        "base_eye": "open",
        "desc": "好奇单耳大翘试探 + 自然四阶眨眼 + 轻盈回应晃耳",
        "steps": [
            ("open",    0.0,   0.0,  750),
            # Curious left ear perk
            ("open",  +10.0,   0.0,   55),
            ("open",  +16.5,   0.0,   85),
            ("open",  +13.0,   0.0,  110),
            ("open",   -3.5,   0.0,   55),
            ("open",   +5.0,   0.0,   55),
            ("open",    0.0,   0.0,  520),
            # Blink
            ("half",    0.0,   0.0,   50),
            ("almost",  0.0,   0.0,   50),
            ("closed",  0.0,   0.0,   67),
            ("half",    0.0,   0.0,   50),
            ("open",    0.0,   0.0,  420),
            # Subtle right ear echo
            ("open",    0.0, -12.0,   60),
            ("open",    0.0,  +3.5,   55),
            ("open",    0.0,  -3.0,   50),
            ("open",    0.0,   0.0,  360),
        ],
    },
    "03-work": {
        "ani_name": "Work.ani",
        "title": "Miyin Working in Background",
        "base_eye": "half",
        "desc": "专注半眯眼 + 警觉交替大晃耳 + 柔和眨眼",
        "steps": [
            ("half",    0.0,   0.0,  460),
            ("half",    0.0,  -9.5,   55),
            ("half",    0.0, -15.5,   67),
            ("half",    0.0,  +4.5,   55),
            ("half",    0.0,  -4.5,   50),
            ("half",    0.0,   0.0,  340),
            ("almost",  0.0,   0.0,   55),
            ("closed",  0.0,   0.0,   80),
            ("almost",  0.0,   0.0,   55),
            ("half",    0.0,   0.0,  380),
            ("half",   +9.5,   0.0,   55),
            ("half",  +15.0,   0.0,   67),
            ("half",   -4.0,   0.0,   55),
            ("half",   +4.0,   0.0,   50),
            ("half",    0.0,   0.0,  280),
        ],
    },
    "04-busy": {
        "ani_name": "Busy.ani",
        "title": "Miyin Busy",
        "base_eye": "almost",
        "desc": "等待呼吸感轻闭眼 + 左右耳交替思考翘动",
        "steps": [
            ("almost",  0.0,   0.0,  360),
            ("almost", +9.5,   0.0,   55),
            ("almost",+14.5,   0.0,   75),
            ("almost", -3.5,   0.0,   55),
            ("almost",  0.0,   0.0,  260),
            ("closed",  0.0,   0.0,  240),
            ("closed",  0.0,  -9.5,   55),
            ("closed",  0.0, -14.5,   75),
            ("closed",  0.0,  +3.5,   55),
            ("almost",  0.0,   0.0,  220),
            ("half",    0.0,   0.0,  160),
            ("almost",  0.0,   0.0,  260),
        ],
    },
    "05-precision-select": {
        "ani_name": "Precision Select.ani",
        "title": "Miyin Precision Select",
        "base_eye": "half",
        "desc": "专注半睁盯屏 + 低频微缝眨眼 + 右耳弹性大晃（准星稳固）",
        "steps": [
            ("half",    0.0,   0.0,  950),
            ("almost",  0.0,   0.0,   55),
            ("closed",  0.0,   0.0,   75),
            ("almost",  0.0,   0.0,   55),
            ("half",    0.0,   0.0,  780),
            ("half",    0.0,  -9.0,   50),
            ("half",    0.0, -15.0,   67),
            ("half",    0.0,  +4.0,   50),
            ("half",    0.0,  -4.5,   50),
            ("half",    0.0,   0.0,  420),
        ],
    },
    "06-text-select": {
        "ani_name": "Text Select.ani",
        "title": "Miyin Text Select",
        "base_eye": "open",
        "desc": "专注输入态：轻快双连眨眼 + 间歇单耳弹性轻翘（I 型光标稳固）",
        "steps": [
            ("open",    0.0,   0.0,  820),
            ("half",    0.0,   0.0,   50),
            ("closed",  0.0,   0.0,   65),
            ("half",    0.0,   0.0,   50),
            ("open",    0.0,   0.0,  240),
            # Left ear light twitch while typing
            ("open",  +13.5,   0.0,   60),
            ("open",   -3.5,   0.0,   55),
            ("open",   +3.5,   0.0,   50),
            ("open",    0.0,   0.0,  760),
            # Double quick blink
            ("half",    0.0,   0.0,   50),
            ("closed",  0.0,   0.0,   60),
            ("open",    0.0,   0.0,  110),
            ("half",    0.0,   0.0,   50),
            ("closed",  0.0,   0.0,   60),
            ("open",    0.0,   0.0,  260),
            # Right ear light twitch
            ("open",    0.0, -13.5,   60),
            ("open",    0.0,  +3.5,   55),
            ("open",    0.0,   0.0,  360),
        ],
    },
    "07-handwriting": {
        "ani_name": "Handwriting.ani",
        "title": "Miyin Handwriting",
        "base_eye": "half",
        "desc": "专注手写半眯眼 + 柔和眨眼 + 左耳专注弹性轻晃（画笔稳固）",
        "steps": [
            ("half",    0.0,   0.0,  760),
            ("half",   +9.0,   0.0,   55),
            ("half",  +13.5,   0.0,   67),
            ("half",   -3.5,   0.0,   55),
            ("half",   +3.5,   0.0,   50),
            ("half",    0.0,   0.0,  580),
            ("almost",  0.0,   0.0,   55),
            ("closed",  0.0,   0.0,   75),
            ("almost",  0.0,   0.0,   55),
            ("half",    0.0,   0.0,  420),
        ],
    },
    "08-unavailable": {
        "ani_name": "Unavailable.ani",
        "title": "Miyin Unavailable",
        "base_eye": "pout",
        "desc": "傲娇鼓腮达咩态：双耳压低“飞机耳” + 嫌弃慢眨眼",
        "steps": [
            ("pout",   +4.0,  -4.0,  460),
            ("pout",  +11.0, -11.0,   65),
            ("pout",  +16.5, -16.5,  110),
            ("pout",  +14.0, -14.0,  340),
            ("pout",   +6.0,  -6.0,   65),
            ("pout",   +9.0,  -9.0,   65),
            ("pout",   +4.0,  -4.0,  320),
            ("closed", +4.0,  -4.0,   90),
            ("closed", +8.5,  -8.5,   80),
            ("pout",   +4.0,  -4.0,  260),
        ],
    },
    "09-vertical-resize": {
        "ani_name": "Vertical Resize.ani",
        "title": "Miyin Vertical Resize",
        "base_eye": "open",
        "desc": "垂直调整态：双耳同步弹性轻翘 + 自然四阶眨眼",
        "steps": [
            ("open",    0.0,   0.0,  520),
            ("open",   +8.0,  -8.0,   55),
            ("open",  +12.5, -12.5,   67),
            ("open",   -4.0,  +4.0,   55),
            ("open",   +4.0,  -4.0,   55),
            ("open",    0.0,   0.0,  480),
            ("half",    0.0,   0.0,   50),
            ("almost",  0.0,   0.0,   50),
            ("closed",  0.0,   0.0,   67),
            ("half",    0.0,   0.0,   50),
            ("open",    0.0,   0.0,  340),
        ],
    },
    "10-horizontal-resize": {
        "ani_name": "Horizontal Resize.ani",
        "title": "Miyin Horizontal Resize",
        "base_eye": "open",
        "desc": "水平调整态：左右耳交替横向弹性摆动 + 自然四阶眨眼",
        "steps": [
            ("open",    0.0,   0.0,  420),
            ("open",  +14.0,   0.0,   65),
            ("open",   -3.5,   0.0,   55),
            ("open",    0.0,   0.0,  160),
            ("open",    0.0, -14.0,   65),
            ("open",    0.0,  +3.5,   55),
            ("open",    0.0,   0.0,  460),
            ("half",    0.0,   0.0,   50),
            ("almost",  0.0,   0.0,   50),
            ("closed",  0.0,   0.0,   67),
            ("half",    0.0,   0.0,   50),
            ("open",    0.0,   0.0,  300),
        ],
    },
    "11-diagonal-resize-nw-se": {
        "ani_name": "Diagonal Resize 1.ani",
        "title": "Miyin Diagonal Resize NW-SE",
        "base_eye": "open",
        "desc": "对角线 ↖↘ 调整态：左耳领先斜翘 + 轻快眨眼 + 右耳跟随",
        "steps": [
            ("open",    0.0,   0.0,  460),
            ("open",  +15.0,  -5.5,   65),
            ("open",   -3.5,  +3.0,   55),
            ("open",   +4.5,  -2.0,   55),
            ("open",    0.0,   0.0,  420),
            ("half",    0.0,   0.0,   50),
            ("closed",  0.0,   0.0,   67),
            ("half",    0.0,   0.0,   50),
            ("open",    0.0, -11.5,   60),
            ("open",    0.0,  +3.5,   55),
            ("open",    0.0,   0.0,  320),
        ],
    },
    "12-diagonal-resize-ne-sw": {
        "ani_name": "Diagonal Resize 2.ani",
        "title": "Miyin Diagonal Resize NE-SW",
        "base_eye": "open",
        "desc": "对角线 ↗↙ 调整态：右耳领先斜翘 + 轻快眨眼 + 左耳跟随",
        "steps": [
            ("open",    0.0,   0.0,  460),
            ("open",   +5.5, -15.0,   65),
            ("open",   -3.0,  +3.5,   55),
            ("open",   +2.0,  -4.5,   55),
            ("open",    0.0,   0.0,  420),
            ("half",    0.0,   0.0,   50),
            ("closed",  0.0,   0.0,   67),
            ("half",    0.0,   0.0,   50),
            ("open",  +11.5,   0.0,   60),
            ("open",   -3.5,   0.0,   55),
            ("open",    0.0,   0.0,  320),
        ],
    },
    "13-move": {
        "ani_name": "Move.ani",
        "title": "Miyin Move",
        "base_eye": "blush",
        "desc": "开心红晕闭眼 + 双耳大弹性欢快轻摇 + 左右轻颤",
        "steps": [
            ("blush",   0.0,   0.0,  260),
            ("blush",  +9.0,  -9.0,   55),
            ("blush", +15.5, -15.5,   85),
            ("blush",  -5.0,  +5.0,   65),
            ("blush",  +6.0,  -6.0,   65),
            ("blush",   0.0,   0.0,  320),
            ("blush", +11.0,   0.0,   60),
            ("blush",   0.0, -11.0,   60),
            ("blush",   0.0,   0.0,  240),
        ],
    },
    "14-alternate-select": {
        "ani_name": "Alternate Select.ani",
        "title": "Miyin Alternate Select",
        "base_eye": "open",
        "desc": "候选选择态：自然四阶丝滑眨眼 + 左右耳交替大晃耳",
        "steps": [
            ("open",    0.0,   0.0, 1050),
            ("half",    0.0,   0.0,   50),
            ("almost",  0.0,   0.0,   50),
            ("closed",  0.0,   0.0,   67),
            ("half",    0.0,   0.0,   50),
            ("open",    0.0,   0.0,  900),
            ("open",    0.0, -15.0,   67),
            ("open",    0.0,  +4.5,   50),
            ("open",    0.0,  -4.5,   50),
            ("open",    0.0,   0.0,  260),
            ("open",  +15.0,   0.0,   67),
            ("open",   -4.0,   0.0,   50),
            ("open",   +4.0,   0.0,   50),
            ("open",    0.0,   0.0,  340),
        ],
    },
    "15-link": {
        "ani_name": "Link.ani",
        "title": "Miyin Link Select",
        "base_eye": "wink",
        "desc": "俏皮 Wink + 愉悦双耳同步大弹跳 + 单耳俏皮轻甩",
        "steps": [
            ("wink",    0.0,   0.0,  380),
            ("wink",   +9.0,  -9.0,   55),
            ("wink",  +15.5, -15.5,   85),
            ("wink",   -5.0,  +5.0,   65),
            ("wink",   +5.5,  -5.5,   60),
            ("wink",    0.0,   0.0,  460),
            ("wink",    0.0, -13.0,   65),
            ("wink",    0.0,  +4.5,   55),
            ("wink",    0.0,   0.0,  300),
        ],
    },
    "16-location-select": {
        "ani_name": "Location Select.ani",
        "title": "Miyin Location Select",
        "base_eye": "open",
        "desc": "定位探索态：四阶丝滑眨眼 + 好奇双耳交替张望翘动",
        "steps": [
            ("open",    0.0,   0.0,  620),
            ("open",  +15.0,   0.0,   67),
            ("open",   -3.5,   0.0,   55),
            ("open",    0.0,   0.0,  220),
            ("open",    0.0, -15.0,   67),
            ("open",    0.0,  +3.5,   55),
            ("open",    0.0,   0.0,  480),
            ("half",    0.0,   0.0,   50),
            ("almost",  0.0,   0.0,   50),
            ("closed",  0.0,   0.0,   67),
            ("half",    0.0,   0.0,   50),
            ("open",   +8.5,  -8.5,   65),
            ("open",   -3.0,  +3.0,   55),
            ("open",    0.0,   0.0,  340),
        ],
    },
    "17-person-select": {
        "ani_name": "Person Select.ani",
        "title": "Miyin Person Select",
        "base_eye": "closed",
        "desc": "温柔闭眼微笑 ↔ 闭眼红晕柔和渐变 + 双耳舒缓交替弹性轻颤",
        "steps": [
            ("closed",  0.0,   0.0,  560),
            ("closed", +11.5,  0.0,   65),
            ("closed",  -3.0,  0.0,   55),
            ("closed",  0.0,   0.0,  300),
            ("blush",   0.0,   0.0,  420),
            ("blush",  +8.5,  -8.5,   65),
            ("blush", +13.0, -13.0,   80),
            ("blush",  -4.0,  +4.0,   60),
            ("blush",   0.0,   0.0,  380),
            ("closed",  0.0, -11.5,   65),
            ("closed",  0.0,  +3.0,   55),
            ("closed",  0.0,   0.0,  340),
        ],
    },
}

WREG_ROLE_BINDINGS = (
    ("AppStarting", "work"),
    ("Arrow", "pointer"),
    ("Crosshair", "cross"),
    ("Hand", "link"),
    ("Help", "help"),
    ("IBeam", "text"),
    ("No", "unavailiable"),
    ("NWPen", "handwrt"),
    ("Person", "person"),
    ("Pin", "pin"),
    ("SizeAll", "move"),
    ("SizeNESW", "dgn2"),
    ("SizeNS", "vert"),
    ("SizeNWSE", "dgn1"),
    ("SizeWE", "horz"),
    ("UpArrow", "alternate"),
    ("Wait", "busy"),
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    fonts_dir = Path("C:/Windows/Fonts")
    for name in candidates:
        p = fonts_dir / name
        if p.is_file():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def _target_hotspot_170(mkey: str) -> tuple[int, int]:
    """Return the unified 170x170 hotspot (exact (25, 25) across all 15 everyday cursors)."""
    ax, ay = UNIFIED_ANCHOR_170
    return (ax, SPECIAL_ANCHOR_Y_170.get(mkey, ay))


def _render_inf(
    scheme_name: str,
    cur_dir_name: str,
    cursor_files: dict[str, str],
) -> bytes:
    """Render a strictly pure-ASCII + CRLF Windows 10/11 cursor installer .inf."""
    scheme_tokens = ",".join(f"%10%\\%CUR_DIR%\\%{spec[2]}%" for spec in CURSOR_SPECS)

    lines: list[str] = [
        "; Miyin Cursor - Windows 10/11 Standard 17-Cursor Scheme Installer",
        "; Right-click this file and select Install.",
        "",
        "[Version]",
        'signature="$CHICAGO$"',
        "",
        "[DefaultInstall]",
        "CopyFiles = Scheme.Cur",
        "AddReg    = Scheme.Reg, Wreg",
        "",
        "[DestinationDirs]",
        'Scheme.Cur = 10,"%CUR_DIR%"',
        "",
        "[Scheme.Reg]",
        f'HKCU,"Control Panel\\Cursors\\Schemes","%SCHEME_NAME%",,"{scheme_tokens}"',
        "",
        "[Wreg]",
        'HKCU,"Control Panel\\Cursors",,0x00020000,"%SCHEME_NAME%"',
    ]

    for reg_key, inf_var in WREG_ROLE_BINDINGS:
        lines.append(f'HKCU,"Control Panel\\Cursors",{reg_key},0x00020000,"%10%\\%CUR_DIR%\\%{inf_var}%"')

    lines.extend(
        [
            'HKCU,"Control Panel\\Cursors","Scheme Source",0x00010001,1',
            'HKLM,"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\RunOnce\\Setup","MiyinCursorOpen",,"rundll32.exe shell32.dll,Control_RunDLL main.cpl,,1"',
            "",
            "[Scheme.Cur]",
        ]
    )

    for _prefix, _default_cur, inf_var, _mode in CURSOR_SPECS:
        fname = cursor_files[inf_var]
        lines.append(f'"{fname}"')

    lines.extend(
        [
            "",
            "[Strings]",
            f'CUR_DIR       = "Cursors\\{cur_dir_name}"',
            f'SCHEME_NAME   = "{scheme_name}"',
        ]
    )

    for _prefix, _default_cur, inf_var, _mode in CURSOR_SPECS:
        fname = cursor_files[inf_var]
        lines.append(f'{inf_var:<13} = "{fname}"')

    lines.append("")
    text = "\r\n".join(lines)
    return text.encode("ascii")


def _build_edition_guide(version: str, edition_kind: str, animated_count: int) -> str:
    if edition_kind == "character":
        title = f"弥音（Miyin）鼠标指针 · Crimson Air 角色版 v{version}"
        scheme = f"Miyin Crimson Air v{version}"
        cur_sub = f"C:\\Windows\\Cursors\\MiyinCrimsonAir_v{version.replace('.', '_')}"
        feature_block = (
            "【版本亮点】\n"
            "- 统一零跳动热点设计：全部 15 个高频常用指针共享完全一致的热点坐标与弥音锚点，在普通/链接/文本/缩放/移动/忙碌间切换时弥音 Q 版形象 0 px 跳动。\n"
            f"- 全套 17 项标准光标内嵌 128 / 96 / 64 / 48 / 32 五档 32 位 RGBA，透明像素 RGB 归零杜绝亮暗底黑边。\n"
            + (
                f"- 完整 {animated_count}/17 全动态 .ani 满配覆盖：基于锁定 3 层猫耳 + 7 态零漂移眼部母版与原生 104×114 RotSprite 像素网格旋转，为全部 17 项光标分别编排贴合语义的眨眼与弹性晃耳动画。\n"
                f"- 防切态卡顿优化：全部 .ani 单步时长严格 ≤ {MAX_STEP_JIFFIES} jiffies（≤ 117ms），切态响应瞬时丝滑。\n"
                if animated_count
                else "- 当前为全套 17 项纯静态 .cur 零跳动稳定版。\n"
            )
        )
    else:
        title = f"弥音（Miyin）鼠标指针 · Crimson Air 纯净指针版 v{version}"
        scheme = f"Miyin Crimson Air Pure v{version}"
        cur_sub = f"C:\\Windows\\Cursors\\MiyinCrimsonAirPure_v{version.replace('.', '_')}"
        feature_block = (
            "【版本内容】\n"
            "- 完整包含全部 17 个 Windows 标准纯符号静态光标（.cur），不含角色立绘，适合小尺寸指针或极简办公/游戏偏好。\n"
            "- 内嵌 128 / 96 / 64 / 48 / 32 五档 32 位 RGBA 高清像素，透明像素 RGB 归零，亮/暗底均无黑边。\n"
        )

    return (
        f"====================================================================\n"
        f"{title}\n"
        f"====================================================================\n\n"
        f"{feature_block}\n"
        "【一、一键安装步骤（Win10 / Win11 通用）】\n"
        "1. 请先将压缩包完整解压到本地文件夹（切勿在压缩包预览窗口中直接右键安装）。\n"
        "2. 进入本文件夹，找到「右键选择安装.inf」：\n"
        "   - Windows 10：右键点击「右键选择安装.inf」-> 选择「安装」。\n"
        "   - Windows 11：右键点击「右键选择安装.inf」-> 点击「显示更多选项」（或按 Shift+右键）-> 选择「安装」。\n"
        "3. 如弹出 UAC 管理员权限提示，点击「是」允许将光标复制到系统目录。\n"
        "4. 安装完成后系统会自动打开「鼠标属性 -> 指针」窗口（若未自动弹出，可按 Win+R 输入 main.cpl,,1 回车打开）。\n"
        f"5. 在「方案」下拉列表中确认已选中「{scheme}」，点击「应用」->「确定」即可生效！\n\n"
        "【二、高分屏（2K / 4K）指针大小调节建议】\n"
        "- 本指针包原生内置 32 / 48 / 64 / 96 / 128 五档清晰尺寸。\n"
        "- 调整方式：打开 Windows「设置」->「辅助功能」->「鼠标指针和触控」-> 拖动「大小」滑块：\n"
        "  · 1080P 屏幕推荐：1 ~ 2 档（对应 32px / 48px）\n"
        "  · 2K 屏幕推荐：2 ~ 3 档（对应 48px / 64px）\n"
        "  · 4K 屏幕或想看清弥音角色细节推荐：3 ~ 5 档（对应 64px / 96px）\n\n"
        "【三、卸载与恢复系统默认指针】\n"
        "1. 恢复默认：按 Win+R 输入 main.cpl,,1 回车，在「方案」中选择「Windows 默认(系统方案)」，点击「应用」->「确定」。\n"
        f"2. 如需彻底删除方案：在「方案」下拉框中选中「{scheme}」点击「删除」，随后手动删除目录：\n"
        f"   {cur_sub}\n"
    )


def _build_top_level_guide(version: str, animated_count: int) -> str:
    char_folder = f"Miyin-CrimsonAir-v{version}"
    pure_folder = f"Miyin-CrimsonAir-Pure-v{version}"
    ani_note = (
        f"（{animated_count}/17 全动态 .ani 满配：全套眨眼 + 原生 RotSprite 晃耳 + 统一热点零跳动）"
        if animated_count
        else "（全套 17 项纯静态 .cur + 统一热点零跳动）"
    )
    return (
        f"====================================================================\n"
        f"Miyin Cursor（弥音 · 绯红星晶刃）v{version} 正式发布包\n"
        f"====================================================================\n\n"
        "本发布包内含两套独立完整、可直接右键安装的 Windows 10/11 鼠标指针方案：\n\n"
        f"1. {char_folder}/  —— 弥音角色版{ani_note}\n"
        f"2. {pure_folder}/  —— 纯净指针版（全套 17 项纯绯红星晶刃符号 .cur）\n\n"
        "【快速安装】\n"
        "1. 先将整个压缩包完整解压到任意本地文件夹。\n"
        "2. 进入你想安装的版本目录，右键点击「右键选择安装.inf」->「安装」（Win11 先点「显示更多选项」）。\n"
        "3. 等待「鼠标属性」自动弹出后，点击「应用」->「确定」即可。\n\n"
        "更多高分屏尺寸切换与卸载说明，请查看各版本目录内的「安装说明.txt」或预览总图：\n"
        f"- Miyin-Cursor-v{version}-Preview.png\n"
        "- CHANGELOG.md\n"
    )


def _build_character_cursors(
    export_manifest: dict[str, dict],
    out_dir: Path,
    *,
    static_only: bool,
) -> tuple[dict[str, str], dict[str, dict[str, object]], dict[str, Image.Image]]:
    """Build all 17 zero-jump 170x170 Character Edition cursors (.ani by default, or .cur if static_only)."""
    head_fg = Image.open(EAR_DIR / "head-fg-open-104x114.png").convert("RGBA")
    left_ear = Image.open(EAR_DIR / "left-ear-layer-104x114.png").convert("RGBA")
    right_ear = Image.open(EAR_DIR / "right-ear-layer-104x114.png").convert("RGBA")

    diffs: dict[str, Image.Image | None] = {
        "open": None,
        "half": Image.open(DIFF_DIR / "diff-half-blink-104x114.png").convert("RGBA"),
        "almost": Image.open(DIFF_DIR / "diff-almost-closed-104x114.png").convert("RGBA"),
        "closed": Image.open(DIFF_DIR / "diff-closed-104x114.png").convert("RGBA"),
        "blush": Image.open(DIFF_DIR / "diff-closed-blush-104x114.png").convert("RGBA"),
        "wink": Image.open(DIFF_DIR / "diff-wink-104x114.png").convert("RGBA"),
        "pout": Image.open(DIFF_DIR / "diff-pout-104x114.png").convert("RGBA"),
    }

    # Shared RotSprite 104x114 (+pad) character frame cache across all 17 cursors
    char_frame_cache: dict[tuple[str, float, float], Image.Image] = {}

    def get_char_frame(eye_key: str, left_deg: float, right_deg: float) -> Image.Image:
        cache_key = (eye_key, float(left_deg), float(right_deg))
        if cache_key not in char_frame_cache:
            char_frame_cache[cache_key] = render_frame_104(
                head_fg, left_ear, right_ear, diffs[eye_key], left_deg, right_deg, pad=ROTSPRITE_PAD
            )
        return char_frame_cache[cache_key]

    place_x = CHAR_POS_170[0] - ROTSPRITE_PAD
    place_y = CHAR_POS_170[1] - ROTSPRITE_PAD

    cursor_files: dict[str, str] = {}
    ani_report: dict[str, dict[str, object]] = {}
    preview_frames: dict[str, Image.Image] = {}

    for (_prefix, default_cur, inf_var, _mode), mkey in zip(CURSOR_SPECS, INDEX_TO_MANIFEST_KEY):
        spec = ANIMATION_TIMELINES[mkey]
        sym_tile = Image.open(EXPORT_DIR / "png" / f"{mkey}.png").convert("RGBA")
        sym_hx, sym_hy = export_manifest[mkey]["hotspot"]
        target_hx, target_hy = _target_hotspot_170(mkey)
        hotspot = (target_hx, target_hy)

        # Place exact 1:1 native 64x64 symbol onto 170x170 canvas so its hotspot hits target_hx, target_hy
        sym_canvas = Image.new("RGBA", (CHAR_CANVAS_SIZE, CHAR_CANVAS_SIZE), (0, 0, 0, 0))
        sym_offset = (target_hx - int(sym_hx), target_hy - int(sym_hy))
        sym_canvas.alpha_composite(sym_tile, sym_offset)
        sym_alpha = np.asarray(sym_canvas)[:, :, 3] > 0
        if int(np.count_nonzero(sym_alpha)) != int(np.count_nonzero(np.asarray(sym_tile)[:, :, 3] > 0)):
            raise RuntimeError(f"Symbol {mkey} clipped on {CHAR_CANVAS_SIZE}x{CHAR_CANVAS_SIZE} canvas")

        def compose_frame(eye_key: str, ld: float, rd: float) -> Image.Image:
            char_im = get_char_frame(eye_key, ld, rd)
            c_arr = np.asarray(char_im)
            ys, xs = np.where(c_arr[:, :, 3] > 0)
            x0, x1 = int(xs.min()) + place_x, int(xs.max()) + place_x
            y0, y1 = int(ys.min()) + place_y, int(ys.max()) + place_y
            if x0 < 0 or y0 < 0 or x1 >= CHAR_CANVAS_SIZE or y1 >= CHAR_CANVAS_SIZE:
                raise RuntimeError(
                    f"Frame {mkey} {(eye_key, ld, rd)} clipped out of {CHAR_CANVAS_SIZE}px canvas"
                )
            canvas = Image.new("RGBA", (CHAR_CANVAS_SIZE, CHAR_CANVAS_SIZE), (0, 0, 0, 0))
            canvas.alpha_composite(char_im, (place_x, place_y))
            char_alpha = np.asarray(canvas)[:, :, 3] > 0
            overlap = int(np.count_nonzero(char_alpha & sym_alpha))
            if overlap != 0:
                raise RuntimeError(f"Frame {mkey} {(eye_key, ld, rd)} overlaps symbol by {overlap} px")
            canvas.alpha_composite(sym_canvas, (0, 0))
            return canvas

        # Store crisp base frame for preview sheet
        preview_frames[mkey] = compose_frame(str(spec["base_eye"]), 0.0, 0.0)

        if static_only:
            cur_blob = build_multires_cur_frame(preview_frames[mkey], hotspot, use_png=False)
            (out_dir / default_cur).write_bytes(cur_blob)
            cursor_files[inf_var] = default_cur
            continue

        unique_keys: dict[tuple[str, float, float], int] = {}
        unique_cur_blobs: list[bytes] = []
        step_indices: list[int] = []
        step_jiffies: list[int] = []

        steps: list[tuple[str, float, float, int]] = spec["steps"]  # type: ignore[assignment]
        for eye_key, ld, rd, dur_ms in steps:
            fkey = (eye_key, float(ld), float(rd))
            if fkey not in unique_keys:
                frame_im = compose_frame(eye_key, ld, rd)
                cur_blob = build_multires_cur_frame(frame_im, hotspot, use_png=True)
                unique_keys[fkey] = len(unique_cur_blobs)
                unique_cur_blobs.append(cur_blob)
            step_indices.append(unique_keys[fkey])
            step_jiffies.append(ms_to_jiffies(dur_ms))

        ani_blob = encode_ani(
            unique_cur_blobs,
            step_indices,
            step_jiffies,
            name=str(spec["title"]),
            author="Miyin Cursor Project",
            max_step_jiffies=MAX_STEP_JIFFIES,
        )
        parsed = parse_ani_blob(ani_blob)
        ani_name = str(spec["ani_name"])
        (out_dir / ani_name).write_bytes(ani_blob)
        cursor_files[inf_var] = ani_name

        ani_report[ani_name] = {
            "manifest_key": mkey,
            "description": spec["desc"],
            "unique_frames": parsed["n_frames"],
            "steps": parsed["n_steps"],
            "max_step_jiffies": parsed["max_rate"],
            "total_duration_ms": int(round(sum(parsed["rates"]) * 1000.0 / 60.0)),
            "hotspot_170": [target_hx, target_hy],
            "sizes": list(STATIC_CUR_SIZES),
            "bytes": len(ani_blob),
        }

    return cursor_files, ani_report, preview_frames


def _render_preview_sheet(
    version: str,
    out_path: Path,
    preview_frames: dict[str, Image.Image],
    animated_indices: set[int],
) -> None:
    """Render a publication-grade visual overview sheet (17 Character + 17 Pure + 64/48/32 Light/Dark)."""
    W = 1680
    H = 1760
    bg_color = (244, 246, 251, 255)
    canvas = Image.new("RGBA", (W, H), bg_color)
    d = ImageDraw.Draw(canvas)

    f_title = _load_font(["msyhbd.ttc", "segoeuib.ttf", "arialbd.ttf"], 34)
    f_sub = _load_font(["msyh.ttc", "segoeui.ttf", "arial.ttf"], 18)
    f_sec = _load_font(["msyhbd.ttc", "segoeuib.ttf", "arialbd.ttf"], 22)
    f_label = _load_font(["msyhbd.ttc", "segoeuib.ttf", "arial.ttf"], 13)
    f_small = _load_font(["msyh.ttc", "segoeui.ttf", "arial.ttf"], 13)
    f_badge = _load_font(["segoeuib.ttf", "arialbd.ttf"], 11)

    NAVY = (35, 38, 64, 255)
    MUTED = (96, 104, 134, 255)
    CRIMSON = (206, 25, 61, 255)
    LIGHT_CARD = (255, 255, 255, 255)
    DARK_CARD = (34, 37, 56, 255)
    BORDER_L = (218, 224, 238, 255)
    BORDER_D = (62, 68, 98, 255)

    # Top header banner
    d.rectangle((0, 0, W, 118), fill=(31, 34, 54, 255))
    d.rectangle((0, 114, W, 118), fill=CRIMSON)
    d.text(
        (40, 22),
        f"Miyin Cursor v{version} — 弥音 · Crimson Air 全套 17 指针总览",
        font=f_title,
        fill=(255, 255, 255, 255),
    )
    ani_txt = (
        f"{len(animated_indices)}/17 全动态 .ani（眨眼 + 原生 RotSprite 晃耳 · 统一热点零跳动）"
        if animated_indices
        else "17/17 静态 .cur（统一热点零跳动）"
    )
    d.text(
        (40, 72),
        f"弥音角色版（{ani_txt}）  |  纯净指针版（17 项 .cur）  |  128 / 96 / 64 / 48 / 32 RGBA",
        font=f_sub,
        fill=(220, 226, 245, 255),
    )

    # --- Section 1: 17 Character Cursors (9 + 8 grid) ---
    y_sec1 = 142
    d.text((40, y_sec1), "一、弥音角色版（Miyin-CrimsonAir）— 统一零跳动热点 · 全套 17 项满尺寸合图", font=f_sec, fill=NAVY)
    if animated_indices:
        d.text(
            (895, y_sec1 + 4),
            f"红标 ANI = 原生 104×114 RotSprite 晃耳 + 眨眼（单步 ≤ {MAX_STEP_JIFFIES}j 防卡顿）",
            font=f_small,
            fill=CRIMSON,
        )

    card_w, card_h = 170, 212
    gap_x, gap_y = 10, 14
    start_x = 35
    start_y1 = y_sec1 + 42

    for i, mkey in enumerate(INDEX_TO_MANIFEST_KEY, 1):
        row = 0 if i <= 9 else 1
        col = (i - 1) if i <= 9 else (i - 10)
        cx = start_x + col * (card_w + gap_x)
        cy = start_y1 + row * (card_h + gap_y)
        is_dark = (i % 2 == 0)
        fill_c = DARK_CARD if is_dark else LIGHT_CARD
        border_c = BORDER_D if is_dark else BORDER_L
        txt_c = (236, 240, 252, 255) if is_dark else NAVY
        d.rounded_rectangle((cx, cy, cx + card_w, cy + card_h), radius=12, fill=fill_c, outline=border_c, width=1)

        im = preview_frames[mkey]
        thumb = _clean_transparent_rgb(im).resize((148, 148), Image.Resampling.LANCZOS)
        canvas.alpha_composite(thumb, (cx + (card_w - 148) // 2, cy + 20))

        short_name = CURSOR_SPECS[i - 1][1][:-4]
        d.text((cx + 10, cy + 7), f"{i:02d}", font=f_badge, fill=(170, 178, 206, 255) if is_dark else MUTED)
        if i in animated_indices:
            bx0, by0, bx1, by1 = cx + card_w - 44, cy + 6, cx + card_w - 8, cy + 23
            d.rounded_rectangle((bx0, by0, bx1, by1), radius=6, fill=CRIMSON)
            d.text(((bx0 + bx1) // 2, (by0 + by1) // 2), "ANI", font=f_badge, anchor="mm", fill=(255, 255, 255, 255))
        d.text((cx + card_w // 2, cy + card_h - 22), short_name, font=f_label, anchor="mm", fill=txt_c)

    # --- Section 2: 17 Pure Cursors (9 + 8 grid) ---
    y_sec2 = start_y1 + 2 * (card_h + gap_y) + 22
    d.text((40, y_sec2), "二、纯净指针版（Miyin-CrimsonAir-Pure）— 全套 17 项绯红星晶刃符号", font=f_sec, fill=NAVY)

    p_card_w, p_card_h = 170, 168
    start_y2 = y_sec2 + 42

    for i, mkey in enumerate(INDEX_TO_MANIFEST_KEY, 1):
        row = 0 if i <= 9 else 1
        col = (i - 1) if i <= 9 else (i - 10)
        cx = start_x + col * (p_card_w + gap_x)
        cy = start_y2 + row * (p_card_h + gap_y)
        is_dark = (i % 2 == 1)
        fill_c = DARK_CARD if is_dark else LIGHT_CARD
        border_c = BORDER_D if is_dark else BORDER_L
        txt_c = (236, 240, 252, 255) if is_dark else NAVY
        d.rounded_rectangle((cx, cy, cx + p_card_w, cy + p_card_h), radius=12, fill=fill_c, outline=border_c, width=1)

        im = Image.open(EXPORT_DIR / "png" / f"{mkey}.png").convert("RGBA")
        thumb = _clean_transparent_rgb(im).resize((128, 128), Image.Resampling.NEAREST)
        canvas.alpha_composite(thumb, (cx + (p_card_w - 128) // 2, cy + 16))

        short_name = CURSOR_SPECS[i - 1][1][:-4]
        d.text((cx + 10, cy + 7), f"{i:02d}", font=f_badge, fill=(170, 178, 206, 255) if is_dark else MUTED)
        d.text((cx + p_card_w // 2, cy + p_card_h - 14), short_name, font=f_label, anchor="mm", fill=txt_c)

    # --- Section 3: Real-size 64 / 48 / 32 Light & Dark Background Strip ---
    y_sec3 = start_y2 + 2 * (p_card_h + gap_y) + 24
    d.text(
        (40, y_sec3),
        "三、实际桌面尺寸 64px / 48px / 32px 明暗底实拍对照（统一热点零跳动 + 零黑边验证）",
        font=f_sec,
        fill=NAVY,
    )

    strip_x = 35
    strip_w = W - 70
    y_strip = y_sec3 + 42
    col_step = (strip_w - 130) // 17

    for p_idx, (label, p_bg, p_border, p_txt, p_sub) in enumerate(
        [
            ("明底预览（Light #FFFFFF）", (255, 255, 255, 255), BORDER_L, NAVY, MUTED),
            ("暗底预览（Dark #1E2132）", (30, 33, 50, 255), BORDER_D, (240, 244, 255, 255), (164, 172, 204, 255)),
        ]
    ):
        py = y_strip + p_idx * (286 + 18)
        d.rounded_rectangle((strip_x, py, strip_x + strip_w, py + 286), radius=14, fill=p_bg, outline=p_border, width=1)
        d.text((strip_x + 18, py + 10), label, font=f_label, fill=p_txt)

        row_specs = [
            ("角色 64px", True, 64, py + 38),
            ("角色 48px", True, 48, py + 114),
            ("角色 32px", True, 32, py + 174),
            ("纯净 48px", False, 48, py + 218),
        ]
        for r_lbl, is_char, sz, ry in row_specs:
            d.text((strip_x + 18, ry + sz // 2), r_lbl, font=f_small, anchor="lm", fill=p_sub)
            for i, mkey in enumerate(INDEX_TO_MANIFEST_KEY):
                im = (
                    preview_frames[mkey]
                    if is_char
                    else Image.open(EXPORT_DIR / "png" / f"{mkey}.png").convert("RGBA")
                )
                rs = _clean_transparent_rgb(im).resize((sz, sz), Image.Resampling.LANCZOS)
                rx = strip_x + 116 + i * col_step + (col_step - sz) // 2
                canvas.alpha_composite(rs, (rx, ry))

    d.text(
        (W // 2, H - 16),
        f"Miyin Cursor Project · Release v{version} · Zero-Jump Unified Anchor (170px) · Verified via Windows user32.LoadImageW",
        font=f_small,
        anchor="mm",
        fill=MUTED,
    )

    canvas.convert("RGB").save(out_path, optimize=True)


def package_release(version: str, *, static_only: bool = False) -> Path:
    version = version.lstrip("v")
    rel_dir = REPO_DIR / "releases" / f"v{version}"
    if rel_dir.exists():
        shutil.rmtree(rel_dir)
    rel_dir.mkdir(parents=True, exist_ok=True)

    export_manifest = json.loads((EXPORT_DIR / "manifest.json").read_text(encoding="utf-8"))

    char_folder_name = f"Miyin-CrimsonAir-v{version}"
    pure_folder_name = f"Miyin-CrimsonAir-Pure-v{version}"
    char_dir = rel_dir / char_folder_name
    pure_dir = rel_dir / pure_folder_name
    char_dir.mkdir(parents=True, exist_ok=True)
    pure_dir.mkdir(parents=True, exist_ok=True)

    ver_slug = version.replace(".", "_")

    # --- 1. Build Miyin Character Edition (Zero-Jump 170x170 + 17/17 .ani by default) ---
    char_cursor_files, ani_report, preview_frames = _build_character_cursors(
        export_manifest, char_dir, static_only=static_only
    )
    animated_indices = set() if static_only else set(range(1, 18))

    char_inf = _render_inf(
        scheme_name=f"Miyin Crimson Air v{version}",
        cur_dir_name=f"MiyinCrimsonAir_v{ver_slug}",
        cursor_files=char_cursor_files,
    )
    (char_dir / "右键选择安装.inf").write_bytes(char_inf)
    (char_dir / "安装说明.txt").write_text(
        _build_edition_guide(version, "character", len(ani_report)),
        encoding="utf-8",
    )

    # --- 2. Build Pure Pointer Edition (17/17 static .cur) ---
    pure_cursor_files: dict[str, str] = {}
    for _prefix, default_cur, inf_var, _mode in CURSOR_SPECS:
        src_cur = EXPORT_DIR / "cur" / default_cur
        assert src_cur.is_file(), f"Locked pure CUR missing: {src_cur}"
        shutil.copy2(src_cur, pure_dir / default_cur)
        pure_cursor_files[inf_var] = default_cur

    pure_inf = _render_inf(
        scheme_name=f"Miyin Crimson Air Pure v{version}",
        cur_dir_name=f"MiyinCrimsonAirPure_v{ver_slug}",
        cursor_files=pure_cursor_files,
    )
    (pure_dir / "右键选择安装.inf").write_bytes(pure_inf)
    (pure_dir / "安装说明.txt").write_text(
        _build_edition_guide(version, "pure", 0),
        encoding="utf-8",
    )

    # --- 3. Render v{version} Visual Preview Overview ---
    preview_path = rel_dir / f"Miyin-Cursor-v{version}-Preview.png"
    _render_preview_sheet(version, preview_path, preview_frames, animated_indices)

    # --- 4. Write Top-Level Guide & Verify CHANGELOG.md Exists ---
    top_guide_path = rel_dir / "安装说明.txt"
    top_guide_path.write_text(_build_top_level_guide(version, len(ani_report)), encoding="utf-8")

    changelog_path = REPO_DIR / "CHANGELOG.md"
    if not changelog_path.is_file():
        raise FileNotFoundError(f"Missing {changelog_path}; please create CHANGELOG.md before packaging.")

    # --- 5. Write Release Metadata Manifest (with SHA-256 checksums) ---
    def _inventory(folder: Path) -> list[dict[str, object]]:
        rows = []
        for p in sorted(folder.iterdir()):
            if p.is_file():
                rows.append({"file": p.name, "bytes": p.stat().st_size, "sha256": _sha256(p)})
        return rows

    release_manifest = {
        "name": "Miyin Cursor (Crimson Air)",
        "version": version,
        "built_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "character_canvas": [CHAR_CANVAS_SIZE, CHAR_CANVAS_SIZE],
        "unified_anchor": list(UNIFIED_ANCHOR_170),
        "character_pos": list(CHAR_POS_170),
        "max_step_jiffies": MAX_STEP_JIFFIES,
        "embedded_sizes": list(STATIC_CUR_SIZES),
        "static_only": static_only,
        "editions": {
            "character": {
                "folder": char_folder_name,
                "scheme_name": f"Miyin Crimson Air v{version}",
                "animated_cursors": ani_report,
                "files": _inventory(char_dir),
            },
            "pure": {
                "folder": pure_folder_name,
                "scheme_name": f"Miyin Crimson Air Pure v{version}",
                "animated_cursors": {},
                "files": _inventory(pure_dir),
            },
        },
        "preview": {
            "file": preview_path.name,
            "bytes": preview_path.stat().st_size,
            "sha256": _sha256(preview_path),
        },
    }
    manifest_path = rel_dir / "release-manifest.json"
    manifest_path.write_text(json.dumps(release_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # --- 6. Assemble Distributable ZIP ---
    zip_path = rel_dir / f"Miyin-Cursor-v{version}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for folder in (char_dir, pure_dir):
            for f in sorted(folder.iterdir()):
                if f.is_file():
                    zf.write(f, f"{folder.name}/{f.name}")
        zf.write(preview_path, preview_path.name)
        zf.write(top_guide_path, top_guide_path.name)
        zf.write(changelog_path, "CHANGELOG.md")

    release_manifest["archive"] = {
        "file": zip_path.name,
        "bytes": zip_path.stat().st_size,
        "sha256": _sha256(zip_path),
    }
    manifest_path.write_text(json.dumps(release_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # --- 7. Run Automated Release QA Verification ---
    verify_release(version)
    return zip_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Package a distributable Miyin Cursor Windows release.")
    parser.add_argument("--version", default="0.1.0", help="Release version (default: 0.1.0)")
    parser.add_argument(
        "--static-only",
        action="store_true",
        help="Package both editions as pure static 17-cursor .cur without .ani animations",
    )
    args = parser.parse_args()
    zip_path = package_release(args.version, static_only=args.static_only)
    print(f"\nRelease archive ready: {zip_path}")


if __name__ == "__main__":
    main()
