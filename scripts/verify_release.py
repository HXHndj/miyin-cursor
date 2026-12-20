"""Automated QA verification for packaged Miyin Cursor releases.

Checks:
1. Every .cur and .ani in each edition folder loads cleanly via Windows native
   user32.LoadImageW across all 5 resolutions (128, 96, 64, 48, 32) with exact
   bitmap dimensions and hotspots matching the file headers.
2. Every .ani passes strict RIFF ACON structure validation, enforces
   max_rate <= MAX_STEP_JIFFIES (7 jiffies / <= 117 ms) to prevent Windows switch lag,
   and every embedded frame passes CUR validation + transparent pixel RGB==0 check.
3. Character Edition enforces the Zero-Jump Unified Anchor invariant: all 15 everyday
   cursors share identical Windows hotspots across all 5 resolutions (128/96/64/48/32),
   and Handwriting/Location Select share the exact same X hotspot.
4. Every INF installer is strictly pure ASCII + CRLF, lists all 17 standard
   Windows cursors in exact Schemes order, binds all 17 Wreg cursor roles plus
   main.cpl,,1 post-install launch, and references 100% existing files.
5. The final release .zip archive passes CRC integrity and completeness checks.
"""
from __future__ import annotations

import argparse
import ctypes as c
import io
import re
import sys
import zipfile
from ctypes import wintypes as w
from pathlib import Path
from struct import unpack_from

import numpy as np
from PIL import Image

REPO_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ani_codec import MAX_STEP_JIFFIES, parse_ani_blob
from cur_codec import CURSOR_SPECS, STATIC_CUR_SIZES, verify_cur_blob

EXPECTED_INF_VARS = [spec[2] for spec in CURSOR_SPECS]
UNIFIED_ANCHOR_SLOTS = {
    "pointer", "help", "work", "busy", "cross", "text", "unavailiable",
    "vert", "horz", "dgn1", "dgn2", "move", "alternate", "link", "person",
}
SPECIAL_Y_SLOTS = {"handwrt", "pin"}

EXPECTED_WREG_KEYS = {
    "Arrow": "pointer",
    "Help": "help",
    "AppStarting": "work",
    "Wait": "busy",
    "Crosshair": "cross",
    "IBeam": "text",
    "NWPen": "handwrt",
    "No": "unavailiable",
    "SizeNS": "vert",
    "SizeWE": "horz",
    "SizeNWSE": "dgn1",
    "SizeNESW": "dgn2",
    "SizeAll": "move",
    "UpArrow": "alternate",
    "Hand": "link",
    "Pin": "pin",
    "Person": "person",
}


class _IconInfo(c.Structure):
    _fields_ = [
        ("icon", w.BOOL),
        ("x", w.DWORD),
        ("y", w.DWORD),
        ("mask", w.HBITMAP),
        ("color", w.HBITMAP),
    ]


def _init_win32():
    u = c.WinDLL("user32", use_last_error=True)
    g = c.WinDLL("gdi32")
    u.LoadImageW.restype = w.HANDLE
    u.LoadImageW.argtypes = [w.HINSTANCE, w.LPCWSTR, w.UINT, c.c_int, c.c_int, w.UINT]
    u.GetIconInfo.argtypes = [w.HANDLE, c.POINTER(_IconInfo)]
    u.DestroyCursor.argtypes = [w.HANDLE]
    g.DeleteObject.argtypes = [w.HANDLE]
    g.GetObjectW.argtypes = [w.HANDLE, c.c_int, w.LPVOID]
    return u, g


def _verify_cur_transparent_rgb_zero(blob: bytes, label: str) -> None:
    """Verify every embedded DIB or PNG image inside a CUR blob has RGB==0 wherever alpha==0."""
    meta = verify_cur_blob(blob)
    for i, (width, height, _hx, _hy) in enumerate(meta):
        off = 6 + i * 16
        sz, img_off = unpack_from("<II", blob, off + 8)
        payload = blob[img_off : img_off + sz]
        if payload[:8] == b"\x89PNG\r\n\x1a\n":
            im = Image.open(io.BytesIO(payload)).convert("RGBA")
            assert im.size == (width, height), f"{label} entry {i} PNG size mismatch"
            arr = np.asarray(im)
            zero_alpha = arr[:, :, 3] == 0
            if np.any(zero_alpha):
                bad = int(np.count_nonzero(arr[zero_alpha, :3]))
                assert bad == 0, f"{label} entry {i} ({width}px) has {bad} non-zero RGB channels on transparent px"
        else:
            hdr_sz, dib_w, dib_h, planes, bpp = unpack_from("<IiiHH", payload, 0)
            assert hdr_sz == 40 and dib_w == width and dib_h == height * 2 and planes == 1 and bpp == 32, (
                f"{label} entry {i} invalid DIB header"
            )
            px = np.frombuffer(payload, dtype=np.uint8, count=width * height * 4, offset=40).reshape(
                height, width, 4
            )
            zero_alpha = px[:, :, 3] == 0
            if np.any(zero_alpha):
                bad = int(np.count_nonzero(px[zero_alpha, :3]))
                assert bad == 0, f"{label} entry {i} ({width}px) DIB has {bad} non-zero RGB channels on transparent px"


def _verify_win32_load(
    u, g, path: Path, expected_meta: list[tuple[int, int, int, int]]
) -> tuple[int, dict[int, tuple[int, int]]]:
    """Load cursor file with Windows user32.LoadImageW across all 5 sizes and verify dims & hotspots."""
    checks = 0
    hotspots_by_size: dict[int, tuple[int, int]] = {}
    for width, height, hx, hy in expected_meta:
        handle = u.LoadImageW(None, str(path), 2, width, height, 0x00000010)
        assert handle, f"LoadImageW failed for {path.name} @ {width}x{height} (err={c.get_last_error()})"
        info = _IconInfo()
        try:
            assert u.GetIconInfo(handle, c.byref(info)), f"GetIconInfo failed for {path.name}"
            buf = c.create_string_buffer(64)
            assert g.GetObjectW(info.color, 64, buf), f"GetObjectW failed for {path.name}"
            bmp_w, bmp_h = unpack_from("<ii", buf.raw, 4)
            assert (bmp_w, bmp_h) == (width, height), (
                f"{path.name} @ {width}x{height}: got bitmap {(bmp_w, bmp_h)}"
            )
            assert (info.x, info.y) == (hx, hy), (
                f"{path.name} @ {width}x{height}: hotspot {(info.x, info.y)} != expected {(hx, hy)}"
            )
            hotspots_by_size[width] = (int(info.x), int(info.y))
            checks += 1
        finally:
            for obj in (info.mask, info.color):
                if obj:
                    g.DeleteObject(obj)
            u.DestroyCursor(handle)
    return checks, hotspots_by_size


def verify_inf_file(inf_path: Path) -> list[tuple[str, str]]:
    """Validate INF encoding (pure ASCII + CRLF), sections, 17-cursor order, and file existence."""
    raw = inf_path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), f"{inf_path}: must not have UTF-8 BOM"
    non_ascii = [b for b in raw if b >= 0x80]
    assert not non_ascii, f"{inf_path}: contains {len(non_ascii)} non-ASCII bytes"

    assert b"\r\n" in raw, f"{inf_path}: missing CRLF line endings"
    stripped = raw.replace(b"\r\n", b"")
    assert b"\n" not in stripped and b"\r" not in stripped, f"{inf_path}: inconsistent line endings (non-CRLF)"

    text = raw.decode("ascii")
    sections: dict[str, list[str]] = {}
    cur_sec: str | None = None
    for line in text.split("\r\n"):
        s = line.strip()
        if not s or s.startswith(";"):
            continue
        if s.startswith("[") and s.endswith("]"):
            cur_sec = s[1:-1]
            sections.setdefault(cur_sec, [])
        elif cur_sec is not None:
            sections[cur_sec].append(s)

    for req in ("Version", "DefaultInstall", "DestinationDirs", "Scheme.Reg", "Wreg", "Scheme.Cur", "Strings"):
        assert req in sections, f"{inf_path}: missing section [{req}]"

    strings: dict[str, str] = {}
    for line in sections["Strings"]:
        m = re.match(r'^([A-Za-z0-9_]+)\s*=\s*"([^"]*)"$', line)
        assert m, f"{inf_path}: malformed [Strings] line: {line}"
        strings[m.group(1)] = m.group(2)

    assert "CUR_DIR" in strings and "SCHEME_NAME" in strings, f"{inf_path}: missing CUR_DIR or SCHEME_NAME"

    scheme_lines = [l for l in sections["Scheme.Reg"] if "Control Panel\\Cursors\\Schemes" in l]
    assert len(scheme_lines) == 1, f"{inf_path}: expected 1 Scheme.Reg line, found {len(scheme_lines)}"
    m_val = re.search(r',,"([^"]+)"$', scheme_lines[0])
    assert m_val, f"{inf_path}: malformed Scheme.Reg value: {scheme_lines[0]}"
    entries = m_val.group(1).split(",")
    assert len(entries) == 17, f"{inf_path}: expected 17 entries in Schemes, got {len(entries)}"

    referenced: list[tuple[str, str]] = []
    for idx, (entry, expected_var) in enumerate(zip(entries, EXPECTED_INF_VARS), 1):
        expected_token = f"%10%\\%CUR_DIR%\\{f'%{expected_var}%'}"
        assert entry == expected_token, (
            f"{inf_path}: Scheme slot {idx} is {entry!r}, expected {expected_token!r}"
        )
        assert expected_var in strings, f"{inf_path}: missing string var %{expected_var}%"
        fname = strings[expected_var]
        assert (inf_path.parent / fname).is_file(), f"{inf_path}: referenced cursor missing: {fname}"
        referenced.append((expected_var, fname))

    copy_files = [l.strip('"') for l in sections["Scheme.Cur"]]
    assert copy_files == [fn for _, fn in referenced], (
        f"{inf_path}: [Scheme.Cur] list != referenced 17 files"
    )

    wreg_text = "\n".join(sections["Wreg"])
    for reg_key, var_name in EXPECTED_WREG_KEYS.items():
        pat = f'HKCU,"Control Panel\\Cursors",{reg_key},0x00020000,"%10%\\%CUR_DIR%\\{f"%{var_name}%"}"'
        assert pat in wreg_text, f"{inf_path}: missing [Wreg] binding for {reg_key} -> %{var_name}%"
    assert 'HKCU,"Control Panel\\Cursors","Scheme Source",0x00010001,1' in wreg_text, (
        f"{inf_path}: missing Scheme Source DWORD=1 in [Wreg]"
    )
    assert "main.cpl,,1" in wreg_text and "RunOnce\\Setup" in wreg_text, (
        f"{inf_path}: missing RunOnce\\Setup main.cpl,,1 launch in [Wreg]"
    )

    return referenced


def verify_edition(u, g, edition_dir: Path, *, check_unified_anchor: bool) -> dict[str, int]:
    """Run full QA validation on a single edition directory."""
    inf_path = edition_dir / "右键选择安装.inf"
    readme_path = edition_dir / "安装说明.txt"
    assert inf_path.is_file(), f"Missing INF: {inf_path}"
    assert readme_path.is_file() and readme_path.stat().st_size > 200, f"Missing or empty {readme_path}"

    referenced = verify_inf_file(inf_path)
    assert len(referenced) == 17

    load_checks = 0
    cur_count = 0
    ani_count = 0
    ani_unique_frames = 0
    max_ani_jiffies = 0
    hotspots_by_slot: dict[str, dict[int, tuple[int, int]]] = {}

    for inf_var, fname in referenced:
        fpath = edition_dir / fname
        blob = fpath.read_bytes()
        if fname.lower().endswith(".cur"):
            cur_count += 1
            meta = verify_cur_blob(blob)
            assert [m[0] for m in meta] == list(STATIC_CUR_SIZES), f"{fpath}: unexpected CUR sizes {meta}"
            _verify_cur_transparent_rgb_zero(blob, fname)
            c_cnt, hs_map = _verify_win32_load(u, g, fpath, meta)
            load_checks += c_cnt
            hotspots_by_slot[inf_var] = hs_map
        elif fname.lower().endswith(".ani"):
            ani_count += 1
            parsed = parse_ani_blob(blob)
            assert parsed["max_rate"] <= MAX_STEP_JIFFIES, (
                f"{fpath}: max step rate {parsed['max_rate']}j exceeds MAX_STEP_JIFFIES={MAX_STEP_JIFFIES}"
            )
            max_ani_jiffies = max(max_ani_jiffies, int(parsed["max_rate"]))
            meta = parsed["cur_meta"]
            assert [m[0] for m in meta] == list(STATIC_CUR_SIZES), f"{fpath}: unexpected ANI frame sizes {meta}"
            for fi, fblob in enumerate(parsed["frames"]):
                _verify_cur_transparent_rgb_zero(fblob, f"{fname}[frame {fi}]")
            ani_unique_frames += parsed["n_frames"]
            c_cnt, hs_map = _verify_win32_load(u, g, fpath, meta)
            load_checks += c_cnt
            hotspots_by_slot[inf_var] = hs_map
        else:
            raise AssertionError(f"Unsupported cursor extension: {fname}")

    # Verify Zero-Jump Unified Anchor invariant for Character Edition
    if check_unified_anchor:
        ref_hs = hotspots_by_slot["pointer"]
        for slot in sorted(UNIFIED_ANCHOR_SLOTS):
            assert hotspots_by_slot[slot] == ref_hs, (
                f"Zero-jump violation in {edition_dir.name}: slot '{slot}' hotspots "
                f"{hotspots_by_slot[slot]} != pointer hotspots {ref_hs}"
            )
        for slot in sorted(SPECIAL_Y_SLOTS):
            for sz in STATIC_CUR_SIZES:
                assert hotspots_by_slot[slot][sz][0] == ref_hs[sz][0], (
                    f"X-anchor mismatch in {edition_dir.name}: slot '{slot}' @ {sz}px has X="
                    f"{hotspots_by_slot[slot][sz][0]} != {ref_hs[sz][0]}"
                )

    return {
        "cursors": len(referenced),
        "cur_files": cur_count,
        "ani_files": ani_count,
        "ani_unique_frames": ani_unique_frames,
        "max_ani_jiffies": max_ani_jiffies,
        "win32_load_checks": load_checks,
    }


def verify_release(version: str) -> dict[str, object]:
    rel_dir = REPO_DIR / "releases" / f"v{version}"
    assert rel_dir.is_dir(), f"Release directory does not exist: {rel_dir}"

    char_dir = rel_dir / f"Miyin-CrimsonAir-v{version}"
    pure_dir = rel_dir / f"Miyin-CrimsonAir-Pure-v{version}"
    preview_png = rel_dir / f"Miyin-Cursor-v{version}-Preview.png"
    zip_path = rel_dir / f"Miyin-Cursor-v{version}.zip"
    manifest_path = rel_dir / "release-manifest.json"

    for p in (char_dir, pure_dir):
        assert p.is_dir(), f"Missing edition dir: {p}"
    for p in (preview_png, zip_path, manifest_path):
        assert p.is_file() and p.stat().st_size > 0, f"Missing release artifact: {p}"

    with Image.open(preview_png) as pim:
        assert pim.width >= 1200 and pim.height >= 900, f"Unexpected preview size: {pim.size}"

    u, g = _init_win32()
    char_res = verify_edition(u, g, char_dir, check_unified_anchor=True)
    pure_res = verify_edition(u, g, pure_dir, check_unified_anchor=False)

    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        assert bad is None, f"Corrupted entry in zip: {bad}"
        names = set(zf.namelist())
        for ed_name in (char_dir.name, pure_dir.name):
            assert f"{ed_name}/右键选择安装.inf" in names, f"ZIP missing {ed_name}/右键选择安装.inf"
            assert f"{ed_name}/安装说明.txt" in names, f"ZIP missing {ed_name}/安装说明.txt"
        assert preview_png.name in names, f"ZIP missing {preview_png.name}"
        assert "CHANGELOG.md" in names, "ZIP missing CHANGELOG.md"
        assert "安装说明.txt" in names, "ZIP missing top-level 安装说明.txt"

    total_checks = char_res["win32_load_checks"] + pure_res["win32_load_checks"]
    summary = {
        "version": version,
        "character_edition": char_res,
        "pure_edition": pure_res,
        "total_win32_load_checks": total_checks,
        "zip_entries": len(names),
        "zip_bytes": zip_path.stat().st_size,
    }
    print(f"[PASS] Miyin Cursor v{version} QA verified!")
    print(
        f"  - Character Edition ({char_dir.name}): "
        f"{char_res['cur_files']} .cur + {char_res['ani_files']} .ani "
        f"({char_res['ani_unique_frames']} unique multi-res frames, max_step={char_res['max_ani_jiffies']}j <= {MAX_STEP_JIFFIES}j), "
        f"{char_res['win32_load_checks']}/{char_res['cursors']*5} Win32 LoadImageW checks OK, "
        f"Zero-Jump Unified Anchor (15/17) OK, INF ASCII+CRLF OK"
    )
    print(
        f"  - Pure Edition      ({pure_dir.name}): "
        f"{pure_res['cur_files']} .cur + {pure_res['ani_files']} .ani, "
        f"{pure_res['win32_load_checks']}/{pure_res['cursors']*5} Win32 LoadImageW checks OK, INF ASCII+CRLF OK"
    )
    print(
        f"  - Release ZIP       ({zip_path.name}): "
        f"{len(names)} entries, {zip_path.stat().st_size / 1024:.1f} KB, CRC OK"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify a packaged Miyin Cursor release.")
    parser.add_argument("--version", required=True, help="Release semver string, e.g. 0.1.0")
    args = parser.parse_args()
    verify_release(args.version.lstrip("v"))


if __name__ == "__main__":
    main()
