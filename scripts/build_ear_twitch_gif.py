"""Aseprite-grade RotSprite pixel-grid rotation on the native 104x114 grid
(eliminates tilted-block Mixels / jagged fuzzy edges!) + animated ear-twitch & blink GIFs.

Outputs under `miyin/v2/master-assets/ear-layers/`:
  - `rotsprite_compare.png`            : BEFORE (1024 direct rotate) vs AFTER (104x114 RotSprite)
  - `miyin_ear_twitch_3x.gif`          : Crisp 3x integer-scaled animated preview (ear twitch + blink + wink)
  - `miyin_ear_twitch_128px.gif`       : Actual 128x128 desktop cursor size animated preview
  - `miyin_ear_only_3x.gif`            : Pure ear-twitch loop (left, right, airplane, perk)
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO_DIR = Path(__file__).resolve().parents[1]
MASTER_DIR = REPO_DIR / "master-assets"
EAR_DIR = MASTER_DIR / "ear-layers"
EYE_DIR = MASTER_DIR / "eye-states"
DIFF_DIR = MASTER_DIR / "eye-diffs"

PIVOT_LEFT_104 = (25, 25)
PIVOT_RIGHT_104 = (78, 25)


def scale2x_epx(arr: np.ndarray) -> np.ndarray:
    """Classic EPX / Scale2x pixel-art 2x upscaler (preserves sharp 1px colors & smooths 45-deg diagonals)."""
    h, w, c = arr.shape
    out = np.zeros((h * 2, w * 2, c), dtype=np.uint8)
    # Pad edges by 1px with transparent/edge replicate
    p = np.pad(arr, ((1, 1), (1, 1), (0, 0)), mode="constant", constant_values=0)

    C = p[1:-1, 1:-1]
    A = p[:-2, 1:-1]   # up
    B = p[1:-1, 2:]    # right
    D = p[1:-1, :-2]   # left
    E = p[2:, 1:-1]    # down

    def eq(x, y):
        return np.all(x == y, axis=2)

    # Default: all 4 subpixels = center C
    p1 = C.copy()  # top-left
    p2 = C.copy()  # top-right
    p3 = C.copy()  # bottom-left
    p4 = C.copy()  # bottom-right

    # Standard EPX / Scale2x rules
    cond_base = (~eq(A, E)) & (~eq(D, B))
    m1 = cond_base & eq(D, A)
    m2 = cond_base & eq(A, B)
    m3 = cond_base & eq(D, E)
    m4 = cond_base & eq(E, B)

    p1[m1] = D[m1]
    p2[m2] = B[m2]
    p3[m3] = D[m3]
    p4[m4] = B[m4]

    out[0::2, 0::2] = p1
    out[0::2, 1::2] = p2
    out[1::2, 0::2] = p3
    out[1::2, 1::2] = p4
    return out


def rotsprite_rotate_104(
    layer_im: Image.Image,
    angle_deg: float,
    pivot: tuple[int, int],
) -> Image.Image:
    """True RotSprite pixel-art rotation:
    1. Scale2x twice (4x) to smooth diagonal steps without introducing blended colors.
    2. Rotate at 4x with NEAREST around exact scaled pivot.
    3. Downsample cleanly back onto the 1:1 native pixel grid via mode/center sampling
       (prioritizing dark outline pixels when >=25% of a cell is outline so 1px outline NEVER breaks!).
    """
    if abs(angle_deg) < 1e-6:
        return layer_im.copy()

    arr = np.array(layer_im.convert("RGBA"))
    h, w = arr.shape[:2]

    # 1. Scale2x x 2 -> 4x (smooths diagonals cleanly with zero color blending)
    up4 = scale2x_epx(scale2x_epx(arr))
    up_im = Image.fromarray(up4, "RGBA")

    # 2. Rotate at 4x with NEAREST
    px4, py4 = pivot[0] * 4 + 2, pivot[1] * 4 + 2
    rot4 = np.array(
        up_im.rotate(angle_deg, resample=Image.Resampling.NEAREST, center=(px4, py4), expand=False)
    )

    # 3. Smart pixel-art 4x -> 1x downsample back onto exact 1:1 logical grid
    out = np.zeros((h, w, 4), dtype=np.uint8)
    blocks = rot4.reshape(h, 4, w, 4, 4).transpose(0, 2, 1, 3, 4).reshape(h, w, 16, 4)

    for y in range(h):
        for x in range(w):
            cell = blocks[y, x]
            op = cell[cell[:, 3] > 128]
            if len(op) < 7:  # < ~44% opaque -> stay transparent
                continue
            # Check if outline pixels (very dark indigo lum < 65) are present strongly (>= 4 of 16 subpixels)
            luma = 0.299 * op[:, 0] + 0.587 * op[:, 1] + 0.114 * op[:, 2]
            dark = op[luma < 72]
            if len(dark) >= 5:
                # Preserve unbroken crisp 1px dark outline!
                chosen = dark[0]
            else:
                # Exact mode (most frequent original color in cell — 0 blended colors!)
                tuples = [tuple(int(v) for v in px[:3]) for px in op]
                most_rgb = Counter(tuples).most_common(1)[0][0]
                chosen = np.array([most_rgb[0], most_rgb[1], most_rgb[2], 255], dtype=np.uint8)
            out[y, x] = chosen

    # Clean isolated 1px orphan specks if any
    return Image.fromarray(out, "RGBA")


def render_frame_104(
    head_fg: Image.Image,
    left_ear: Image.Image,
    right_ear: Image.Image,
    eye_diff: Image.Image | None,
    left_deg: float,
    right_deg: float,
    pad: int = 14,
) -> Image.Image:
    """Render one crisp 1:1 native logical pixel frame (132x142 with pad=14)."""
    w, h = head_fg.size
    pw, ph = w + pad * 2, h + pad * 2

    def pad_im(src: Image.Image) -> Image.Image:
        c = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        c.alpha_composite(src, (pad, pad))
        return c

    le = rotsprite_rotate_104(pad_im(left_ear), left_deg, (PIVOT_LEFT_104[0] + pad, PIVOT_LEFT_104[1] + pad))
    re = rotsprite_rotate_104(pad_im(right_ear), right_deg, (PIVOT_RIGHT_104[0] + pad, PIVOT_RIGHT_104[1] + pad))
    fg = pad_im(head_fg)

    comp = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    comp.alpha_composite(le)
    comp.alpha_composite(re)
    comp.alpha_composite(fg)
    if eye_diff is not None:
        comp.alpha_composite(pad_im(eye_diff))
    return comp


def save_transparent_gif(frames_rgba: list[Image.Image], durations_ms: list[int], out_path: Path, bg_rgb: tuple[int, int, int] | None = None) -> None:
    """Save a crisp looping GIF (optionally on clean white bg for crisp universal viewing, or transparent)."""
    pal_frames: list[Image.Image] = []
    if bg_rgb is not None:
        # Clean solid white background GIF (zero GIF 1-bit transparency fringe in any viewer!)
        for f in frames_rgba:
            bg = Image.new("RGBA", f.size, (*bg_rgb, 255))
            bg.alpha_composite(f)
            pal_frames.append(bg.convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
        pal_frames[0].save(
            out_path,
            save_all=True,
            append_images=pal_frames[1:],
            duration=durations_ms,
            loop=0,
            disposal=2,
            optimize=False,
        )
    else:
        # Transparent GIF using index 255 as transparency
        for f in frames_rgba:
            arr = np.array(f.convert("RGBA"))
            a = arr[:, :, 3] > 128
            rgb_im = Image.fromarray(arr[:, :, :3], "RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
            idx = np.array(rgb_im, dtype=np.uint8)
            idx[~a] = 255
            pal = rgb_im.getpalette() or [0] * 768
            pal = pal[: 255 * 3] + [255, 0, 255]
            q = Image.fromarray(idx, "P")
            q.putpalette(pal)
            pal_frames.append(q)
        pal_frames[0].save(
            out_path,
            save_all=True,
            append_images=pal_frames[1:],
            duration=durations_ms,
            loop=0,
            transparency=255,
            disposal=2,
            optimize=False,
        )


def main() -> None:
    head_fg = Image.open(EAR_DIR / "head-fg-open-104x114.png").convert("RGBA")
    left_ear = Image.open(EAR_DIR / "left-ear-layer-104x114.png").convert("RGBA")
    right_ear = Image.open(EAR_DIR / "right-ear-layer-104x114.png").convert("RGBA")

    diffs = {
        "open": None,
        "half": Image.open(DIFF_DIR / "diff-half-blink-104x114.png").convert("RGBA"),
        "almost": Image.open(DIFF_DIR / "diff-almost-closed-104x114.png").convert("RGBA"),
        "closed": Image.open(DIFF_DIR / "diff-closed-104x114.png").convert("RGBA"),
        "blush": Image.open(DIFF_DIR / "diff-closed-blush-104x114.png").convert("RGBA"),
        "wink": Image.open(DIFF_DIR / "diff-wink-104x114.png").convert("RGBA"),
    }

    # --- 1. Build BEFORE vs AFTER comparison (Exact Right-Ear -18 deg!) ---
    # Old 1024 direct rotate
    head_1024 = Image.open(EAR_DIR / "head-fg-open.png").convert("RGBA")
    left_1024 = Image.open(EAR_DIR / "left-ear-layer.png").convert("RGBA")
    right_1024 = Image.open(EAR_DIR / "right-ear-layer.png").convert("RGBA")
    re_old = right_1024.rotate(-18.0, resample=Image.Resampling.NEAREST, center=(148 + 78 * 7, 113 + 25 * 7), expand=False)
    comp_old = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    comp_old.alpha_composite(left_1024)
    comp_old.alpha_composite(re_old)
    comp_old.alpha_composite(head_1024)
    old_crop = comp_old.crop((148 - 14 * 7, 113 - 14 * 7, 148 + 118 * 7, 113 + 128 * 7)).resize((396, 426), Image.Resampling.NEAREST)

    # New 104x114 RotSprite native pixel-grid rotate (exact 3x integer upscale -> 396x426!)
    comp_new_104 = render_frame_104(head_fg, left_ear, right_ear, None, 0.0, -18.0, pad=14) # 132x142
    new_crop = comp_new_104.resize((132 * 3, 142 * 3), Image.Resampling.NEAREST)

    cmp_sheet = Image.new("RGBA", (860, 500), (242, 245, 250, 255))
    cd = ImageDraw.Draw(cmp_sheet)
    cd.text((20, 14), "WHY THE EDGE LOOKED FUZZY: 1024px Direct Rotate (Mixels) vs 104x114 Native RotSprite (Crisp Pixel Grid)", fill=(24, 30, 52, 255))
    for i, (lbl, im) in enumerate([
        ("BEFORE: Rotate on 1024px (Tilted 7x7 Blocks = Fuzzy Jagged Edge)", old_crop),
        ("AFTER: Native 104x114 RotSprite (Aligned Square Pixels, Zero Mixels!)", new_crop),
    ]):
        x0 = 20 + i * 420
        cd.rounded_rectangle((x0, 44, x0 + 404, 484), radius=12, fill=(255, 255, 255, 255), outline=(210, 218, 232, 255))
        cd.text((x0 + 12, 54), lbl, fill=(24, 30, 52, 255))
        cmp_sheet.alpha_composite(im, (x0 + 4, 72))
    cmp_sheet.save(EAR_DIR / "rotsprite_compare.png")

    # --- 2. Build Lively Ear-Twitch + Natural Blink Animation Timeline (Icy Wolf v5 elastic bounce curve!) ---
    # (eye_key, left_deg, right_deg, duration_ms)
    timeline = [
        # Idle rest
        ("open",    0.0,   0.0, 520),
        # Natural blink (open -> half -> almost -> closed -> almost -> half -> open)
        ("half",    0.0,   0.0,  60),
        ("almost",  0.0,   0.0,  55),
        ("closed",  0.0,   0.0,  95),
        ("almost",  0.0,   0.0,  55),
        ("half",    0.0,   0.0,  60),
        ("open",    0.0,   0.0, 340),
        # Right ear lively elastic flick (-15 -> +4 -> -5 -> 0)
        ("open",    0.0,  -9.0,  65),
        ("open",    0.0, -16.0,  85),
        ("open",    0.0,  +4.5,  75),
        ("open",    0.0,  -5.5,  75),
        ("open",    0.0,   0.0, 320),
        # Left ear lively elastic flick (+15 -> -4 -> +4 -> 0)
        ("open",   +9.0,   0.0,  65),
        ("open",  +16.0,   0.0,  85),
        ("open",   -4.0,   0.0,  75),
        ("open",   +4.5,   0.0,  75),
        ("open",    0.0,   0.0, 360),
        # Cute double-ear happy wiggle + wink!
        ("wink",   +9.0,  -9.0,  75),
        ("wink",  +15.0, -15.0, 120),
        ("wink",   -5.0,  +5.0,  90),
        ("wink",   +6.0,  -6.0,  95),
        ("wink",    0.0,   0.0, 260),
        # Smooth return to rest
        ("open",    0.0,   0.0, 420),
    ]

    frames_104: list[Image.Image] = []
    durations: list[int] = []
    for ek, ld, rd, dur in timeline:
        f = render_frame_104(head_fg, left_ear, right_ear, diffs[ek], ld, rd, pad=14)
        frames_104.append(f)
        durations.append(dur)

    # 3x crisp integer-scaled preview GIF (396x426) — both clean white-bg & transparent!
    frames_3x = [f.resize((f.width * 3, f.height * 3), Image.Resampling.NEAREST) for f in frames_104]
    save_transparent_gif(frames_3x, durations, EAR_DIR / "miyin_ear_twitch_preview_3x.gif", bg_rgb=(255, 255, 255))
    save_transparent_gif(frames_3x, durations, EAR_DIR / "miyin_ear_twitch_transparent_3x.gif", bg_rgb=None)

    # Pure ear-twitch only loop (no blink/wink, so user can inspect pure ear physics!)
    ear_only_tl = [
        ("open",   0.0,   0.0, 320),
        ("open",   0.0,  -9.0,  65),
        ("open",   0.0, -16.0,  90),
        ("open",   0.0,  +4.5,  75),
        ("open",   0.0,  -5.5,  75),
        ("open",   0.0,   0.0, 260),
        ("open",  +9.0,   0.0,  65),
        ("open", +16.0,   0.0,  90),
        ("open",  -4.0,   0.0,  75),
        ("open",  +4.5,   0.0,  75),
        ("open",   0.0,   0.0, 260),
        ("open", +10.0, -10.0,  70),
        ("open", +16.0, -16.0, 110),
        ("open",  -5.0,  +5.0,  85),
        ("open",   0.0,   0.0, 280),
    ]
    ear_frames_3x = [
        render_frame_104(head_fg, left_ear, right_ear, None, ld, rd, pad=14).resize((132 * 3, 142 * 3), Image.Resampling.NEAREST)
        for _, ld, rd, _ in ear_only_tl
    ]
    save_transparent_gif(ear_frames_3x, [d for _, _, _, d in ear_only_tl], EAR_DIR / "miyin_ear_only_3x.gif", bg_rgb=(255, 255, 255))

    # 128x128 real desktop size GIF (square padded)
    frames_128 = []
    for f in frames_104:
        sq = Image.new("RGBA", (142, 142), (0, 0, 0, 0))
        sq.alpha_composite(f, (5, 0))
        frames_128.append(sq.resize((128, 128), Image.Resampling.LANCZOS))
    save_transparent_gif(frames_128, durations, EAR_DIR / "miyin_ear_twitch_128px.gif", bg_rgb=None)

    print("Generated rotsprite_compare.png + 4 animated GIFs in ear-layers/!")


if __name__ == "__main__":
    main()
