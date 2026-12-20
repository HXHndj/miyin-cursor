"""Deterministic Pixel Art Pipeline & Automated QA Engine for Miyin v2 (64x64 logical grid).

Core mechanisms:
1. Pink-safe magenta (#FF00FF) keying (exterior + enclosed interior holes) protecting
   Miyin's warm pink blush, pink inner ears, and crimson star hairclip.
2. Grid-aligned core-patch medoid sampling to eliminate AI anti-aliasing ("pixel soup").
3. Strict binary alpha (0 / 255) & zeroed RGB on transparent pixels.
4. Curated Miyin master palette snapping for cohesive, editable pixel assets.
5. Automated QA checklist verification.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, asdict
from pathlib import Path
import json
import math
from typing import Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont


# Curated Miyin v2 Master Palette (luminous, crisp, high-readability at 32-64px)
# Organized by material ramp for clean editing in Pixel Studio.
MIYIN_V2_PALETTE: list[str] = [
    # Outlines (deep cool indigo-slate, never muddy black)
    "#232640",  # main 1px outline
    "#3F4970",  # soft inner outline / dark hair crease

    # Ice-periwinkle hair ramp (brighter, cleaner, less grey than v1)
    "#5E77A8",  # hair deep shadow
    "#829ED0",  # hair mid shadow
    "#A9C4EB",  # hair base
    "#CCE0FA",  # hair light
    "#EBF4FF",  # hair specular highlight

    # Skin & warm blush ramp
    "#FFEFE8",  # skin highlight
    "#FDE0D2",  # skin base
    "#EDBEA9",  # skin shadow
    "#F6A8B8",  # warm cheek blush & inner ear mid
    "#FAD0DA",  # inner ear light pink
    "#E37E96",  # mouth / deep blush accent

    # Warm amber-brown eye ramp
    "#472622",  # upper lash / pupil dark
    "#7A442E",  # iris deep amber
    "#B86F3C",  # iris mid warm brown
    "#E8A854",  # iris bright honey gold
    "#FDE18E",  # iris lower glow

    # Signature crimson 5-point star hairclip ramp
    "#730E24",  # ruby deep shadow
    "#B81B38",  # ruby mid
    "#E83350",  # ruby bright
    "#FF8298",  # ruby specular

    # Lolita dress: creamy white lace & sky-blue ribbons + royal blue hem trim
    "#FFFFFF",  # pure white highlight (eyes, ear fluff, pointer edge)
    "#FFF8EE",  # cream lace light
    "#F4E3CA",  # cream lace shadow
    "#90C2F2",  # sky-blue bow / dress mid
    "#5996DC",  # sky-blue bow shadow
    "#3563C2",  # royal blue skirt ribbon accent

    # Warm gold accent (optional tiny bell / shoe buckle)
    "#D99B38",  # gold mid
    "#F7D47A",  # gold highlight
]


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


MIYIN_PALETTE_RGB = np.array([hex_to_rgb(c) for c in MIYIN_V2_PALETTE], dtype=np.float32)


def is_magenta_bg_mask(rgb: np.ndarray, strict: bool = False) -> np.ndarray:
    """Pink-safe magenta detector.

    Pure #FF00FF magenta has high R, high B, very low G, and R ~= B.
    Miyin's blush/inner ear pink has high G (>145) and R > B.
    Miyin's crimson star has high R and low B (R - B > 60).
    """
    r = rgb[:, :, 0].astype(np.int16)
    g = rgb[:, :, 1].astype(np.int16)
    b = rgb[:, :, 2].astype(np.int16)

    min_rb = np.minimum(r, b)
    diff_rb = np.abs(r - b)

    if strict:
        # Very strict magenta core (for interior enclosed pockets)
        return (
            (r >= 185)
            & (b >= 175)
            & (g <= 95)
            & ((min_rb - g) >= 105)
            & (diff_rb <= 60)
        )
    else:
        # Exterior flood-fill magenta (handles mild AI anti-aliasing fringe)
        return (
            (r >= 135)
            & (b >= 130)
            & (g <= 145)
            & ((min_rb - g) >= 42)
            & (diff_rb <= 85)
            & ((r - b) <= 55)  # protect warm pink/red
        )


def key_out_magenta(im: Image.Image) -> Image.Image:
    """Remove exterior magenta background + enclosed interior magenta pockets safely."""
    arr = np.array(im.convert("RGBA"))
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]
    h, w = alpha.shape

    cand_ext = is_magenta_bg_mask(rgb, strict=False) | (alpha < 128)
    bg = np.zeros((h, w), dtype=bool)

    # 1. Flood-fill from all 4 image edges using exterior magenta mask
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        for y in (0, h - 1):
            if cand_ext[y, x] and not bg[y, x]:
                bg[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if cand_ext[y, x] and not bg[y, x]:
                bg[y, x] = True
                q.append((y, x))

    while q:
        cy, cx = q.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < h and 0 <= nx < w and not bg[ny, nx] and cand_ext[ny, nx]:
                bg[ny, nx] = True
                q.append((ny, nx))

    # 2. Enclosed interior magenta holes (e.g. between arms/hair/legs): use strict magenta seed,
    #    then expand locally inside cand_ext
    cand_int = is_magenta_bg_mask(rgb, strict=True) & (~bg)
    ys, xs = np.where(cand_int)
    for y, x in zip(ys, xs):
        if not bg[y, x]:
            bg[y, x] = True
            q.append((y, x))
    while q:
        cy, cx = q.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < h and 0 <= nx < w and not bg[ny, nx] and cand_ext[ny, nx]:
                bg[ny, nx] = True
                q.append((ny, nx))

    # 3. Strip 1-2px magenta fringe touching bg where pixel is magenta-tinted (B > G+25 and R > G+25 and not dark outline)
    r = rgb[:, :, 0].astype(np.int16)
    g = rgb[:, :, 1].astype(np.int16)
    b = rgb[:, :, 2].astype(np.int16)
    fringe_like = (
        ((np.minimum(r, b) - g) >= 22)
        & (np.abs(r - b) <= 75)
        & ((r - b) <= 45)
        & (g < 185)
    )
    for _ in range(3):
        touch = np.zeros_like(bg)
        touch[1:, :] |= bg[:-1, :]
        touch[:-1, :] |= bg[1:, :]
        touch[:, 1:] |= bg[:, :-1]
        touch[:, :-1] |= bg[:, 1:]
        new_bg = touch & (~bg) & fringe_like
        if not new_bg.any():
            break
        bg |= new_bg

    out = arr.copy()
    out[bg] = [0, 0, 0, 0]
    out[~bg, 3] = 255
    return Image.fromarray(out, "RGBA")


def detect_native_grid(
    im: Image.Image,
    p_min: float = 10.0,
    p_max: float = 28.0,
    steps: int = 361,
) -> tuple[float, float, float, float]:
    """Detect the exact native logical pixel pitch (px, py) and grid boundary phases (ph_x, ph_y)
    by maximizing 1D RGB gradient energy along periodic grid lines.
    """
    arr = np.array(im.convert("RGBA")).astype(np.float32)
    gx = np.abs(np.diff(arr[:, :, :3], axis=1)).mean(axis=(0, 2))
    gy = np.abs(np.diff(arr[:, :, :3], axis=0)).mean(axis=(1, 2))

    def _best_axis(g: np.ndarray) -> tuple[float, float]:
        best_score = -1.0
        best_p = 16.0
        best_ph = 0.0
        n = len(g)
        for p in np.linspace(p_min, p_max, steps):
            for ph in np.linspace(0.0, p, 32, endpoint=False):
                idx = np.round(np.arange(ph, n, p)).astype(np.int32)
                idx = idx[(idx >= 0) & (idx < n)]
                if len(idx) == 0:
                    continue
                score = float(g[idx].mean())
                if score > best_score:
                    best_score = score
                    best_p = float(p)
                    best_ph = float(ph)
        # Fine phase refinement around best_p
        for p in np.linspace(max(p_min, best_p - 0.15), min(p_max, best_p + 0.15), 31):
            for ph in np.linspace(0.0, p, 64, endpoint=False):
                idx = np.round(np.arange(ph, n, p)).astype(np.int32)
                idx = idx[(idx >= 0) & (idx < n)]
                score = float(g[idx].mean())
                if score > best_score:
                    best_score = score
                    best_p = float(p)
                    best_ph = float(ph)
        return best_p, best_ph

    px, ph_x = _best_axis(gx)
    py, ph_y = _best_axis(gy)
    return px, py, ph_x, ph_y


def sample_native_grid(
    raw_im: Image.Image,
    core_ratio: float = 0.50,
    fg_threshold: float = 0.45,
    crop_transparent: bool = True,
    force_grid: tuple[float, float, float, float] | None = None,
) -> tuple[Image.Image, tuple[float, float, float, float]]:
    """Recover the EXACT 1:1 native logical pixel sprite by detecting its physical block grid
    and taking the central-core medoid of every cell (0% interpolation blur, uniform 1px outlines).
    """
    keyed = key_out_magenta(raw_im)
    arr = np.array(keyed)
    sh, sw, _ = arr.shape

    px, py, ph_x, ph_y = force_grid if force_grid is not None else detect_native_grid(raw_im)

    # Grid boundary coordinates: edges lie at ph + k*p + 0.5 (since diff index i is between pixel i and i+1)
    xs = [ph_x + 0.5 + k * px for k in range(-1, int(math.ceil(sw / px)) + 2)]
    ys = [ph_y + 0.5 + k * py for k in range(-1, int(math.ceil(sh / py)) + 2)]
    # Keep intervals fully or mostly inside image
    x_cells = [(xs[i], xs[i + 1]) for i in range(len(xs) - 1) if xs[i + 1] > 0.5 and xs[i] < sw - 0.5]
    y_cells = [(ys[i], ys[i + 1]) for i in range(len(ys) - 1) if ys[i + 1] > 0.5 and ys[i] < sh - 0.5]

    gw, gh = len(x_cells), len(y_cells)
    margin = (1.0 - core_ratio) * 0.5
    out = np.zeros((gh, gw, 4), dtype=np.uint8)

    for gy, (y0f, y1f) in enumerate(y_cells):
        cy0 = max(0, min(sh - 1, int(math.floor(y0f + (y1f - y0f) * margin))))
        cy1 = max(cy0 + 1, min(sh, int(math.ceil(y1f - (y1f - y0f) * margin))))
        for gx, (x0f, x1f) in enumerate(x_cells):
            cx0 = max(0, min(sw - 1, int(math.floor(x0f + (x1f - x0f) * margin))))
            cx1 = max(cx0 + 1, min(sw, int(math.ceil(x1f - (x1f - x0f) * margin))))

            patch = arr[cy0:cy1, cx0:cx1]
            p_fg = patch[:, :, 3] > 0
            if p_fg.mean() < fg_threshold:
                continue
            fg_pixels = patch[p_fg][:, :3].astype(np.float32)
            med = np.median(fg_pixels, axis=0)
            dists = np.sum((fg_pixels - med) ** 2, axis=1)
            best_rgb = fg_pixels[int(np.argmin(dists))]
            out[gy, gx, :3] = np.clip(np.round(best_rgb), 0, 255).astype(np.uint8)
            out[gy, gx, 3] = 255

    out = remove_orphan_specks(out, min_pixels=4)
    im = Image.fromarray(out, "RGBA")
    if crop_transparent:
        bbox = im.getbbox()
        if bbox is not None:
            im = im.crop(bbox)
    return im, (px, py, ph_x, ph_y)


def sample_sprite_to_box(
    raw_im: Image.Image,
    target_box_w: int,
    target_box_h: int,
    crop_to_fg: bool = True,
    core_ratio: float = 0.50,
    fg_threshold: float = 0.45,
) -> Image.Image:
    """Deterministically sample a high-res keyed sprite onto an exact logical pixel grid
    using cell-core medoid sampling (no interpolation blur, no blended intermediate colors).
    """
    keyed = key_out_magenta(raw_im)
    arr = np.array(keyed)
    fg = arr[:, :, 3] > 0

    if not fg.any():
        raise ValueError("No foreground pixels found after magenta keying!")

    if crop_to_fg:
        ys, xs = np.where(fg)
        y0, y1 = int(ys.min()), int(ys.max()) + 1
        x0, x1 = int(xs.min()), int(xs.max()) + 1
        arr = arr[y0:y1, x0:x1]
        fg = arr[:, :, 3] > 0

    sh, sw = fg.shape
    # Fit aspect ratio strictly inside (target_box_w, target_box_h)
    scale = min(target_box_w / sw, target_box_h / sh)
    gw = max(4, int(round(sw * scale)))
    gh = max(4, int(round(sh * scale)))
    gw = min(gw, target_box_w)
    gh = min(gh, target_box_h)

    cell_w = sw / gw
    cell_h = sh / gh
    margin_frac = (1.0 - core_ratio) * 0.5

    out = np.zeros((gh, gw, 4), dtype=np.uint8)
    for gy in range(gh):
        cy0 = int(math.floor((gy + margin_frac) * cell_h))
        cy1 = max(cy0 + 1, int(math.ceil((gy + 1.0 - margin_frac) * cell_h)))
        cy0 = max(0, min(sh - 1, cy0))
        cy1 = max(cy0 + 1, min(sh, cy1))

        for gx in range(gw):
            cx0 = int(math.floor((gx + margin_frac) * cell_w))
            cx1 = max(cx0 + 1, int(math.ceil((gx + 1.0 - margin_frac) * cell_w)))
            cx0 = max(0, min(sw - 1, cx0))
            cx1 = max(cx0 + 1, min(sw, cx1))

            patch = arr[cy0:cy1, cx0:cx1]
            p_fg = patch[:, :, 3] > 0
            if p_fg.mean() < fg_threshold:
                continue

            fg_pixels = patch[p_fg][:, :3].astype(np.float32)
            # Pick medoid: actual foreground pixel closest to median RGB (preserves crisp color!)
            med = np.median(fg_pixels, axis=0)
            dists = np.sum((fg_pixels - med) ** 2, axis=1)
            best_rgb = fg_pixels[int(np.argmin(dists))]
            out[gy, gx, :3] = np.clip(np.round(best_rgb), 0, 255).astype(np.uint8)
            out[gy, gx, 3] = 255

    return Image.fromarray(out, "RGBA")


def snap_to_palette(
    im: Image.Image,
    palette_hex: Sequence[str] = MIYIN_V2_PALETTE,
    enforce_outline: bool = True,
    outline_hex: str = "#232640",
) -> Image.Image:
    """Snap opaque pixels to a curated harmonious palette using perceptual weighted RGB distance."""
    arr = np.array(im.convert("RGBA"))
    fg = arr[:, :, 3] > 0
    if not fg.any():
        return im

    pal = np.array([hex_to_rgb(c) for c in palette_hex], dtype=np.float32)
    # Perceptual weights (redmean approximation)
    weights = np.array([2.2, 4.0, 2.8], dtype=np.float32)

    pts = arr[fg, :3].astype(np.float32)  # (N, 3)
    diff = pts[:, None, :] - pal[None, :, :]  # (N, P, 3)
    dist2 = np.sum((diff ** 2) * weights[None, None, :], axis=2)
    idx = np.argmin(dist2, axis=1)

    out = np.zeros_like(arr)
    out[fg, :3] = pal[idx].astype(np.uint8)
    out[fg, 3] = 255

    # Remove tiny isolated 1-2px noise specks
    out = remove_orphan_specks(out, min_pixels=4)

    # Optionally harmonize dark outer boundary pixels to the exact main outline color
    if enforce_outline:
        solid = out[:, :, 3] > 0
        h, w = solid.shape
        er = solid.copy()
        er[0, :] = er[-1, :] = er[:, 0] = er[:, -1] = False
        er[1:-1, 1:-1] &= solid[:-2, 1:-1] & solid[2:, 1:-1] & solid[1:-1, :-2] & solid[1:-1, 2:]
        border = solid & (~er)
        luma = 0.299 * out[:, :, 0] + 0.587 * out[:, :, 1] + 0.114 * out[:, :, 2]
        out_rgb = hex_to_rgb(outline_hex)
        # Only snap dark border pixels (avoid overwriting bright highlights if unoutlined)
        out[border & (luma < 110), :3] = out_rgb

    return Image.fromarray(out, "RGBA")


def remove_orphan_specks(arr: np.ndarray, min_pixels: int = 4) -> np.ndarray:
    """Remove tiny disconnected foreground specks left over after sampling."""
    a = arr[:, :, 3] > 0
    h, w = a.shape
    vis = np.zeros_like(a)
    keep = np.zeros_like(a)
    for y in range(h):
        for x in range(w):
            if a[y, x] and not vis[y, x]:
                q = deque([(y, x)])
                vis[y, x] = True
                pts = []
                while q:
                    cy, cx = q.popleft()
                    pts.append((cy, cx))
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            if dy == 0 and dx == 0:
                                continue
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < h and 0 <= nx < w and a[ny, nx] and not vis[ny, nx]:
                                vis[ny, nx] = True
                                q.append((ny, nx))
                if len(pts) >= min_pixels:
                    for py, px in pts:
                        keep[py, px] = True
    out = arr.copy()
    out[~keep] = [0, 0, 0, 0]
    return out


def ensure_crisp_1px_outline(im: Image.Image, outline_hex: str = "#232640") -> Image.Image:
    """Ensure every foreground pixel touching transparency has a clean 1px dark outline around
    the outer silhouette only where missing (preserves existing outline pixels).
    """
    arr = np.array(im.convert("RGBA"))
    m = arr[:, :, 3] > 0
    dil = m.copy()
    dil[1:, :] |= m[:-1, :]
    dil[:-1, :] |= m[1:, :]
    dil[:, 1:] |= m[:, :-1]
    dil[:, :-1] |= m[:, 1:]
    out = arr.copy()
    ring = dil & (~m)
    out[ring, :3] = hex_to_rgb(outline_hex)
    out[ring, 3] = 255
    return Image.fromarray(out, "RGBA")


def draw_true_pixel_normal_arrow(
    canvas_size: int = 64,
    ox: int = 2,
    oy: int = 2,
    style: str = "crystal_star",
) -> tuple[Image.Image, tuple[int, int]]:
    """Hand-crafted 1:1 true-pixel Normal Select pointer matching Miyin's exact palette & 1px outline.

    Returns (rgba_image, (hotspot_x, hotspot_y)).
    Grid-authored pixel by pixel so it has ZERO vector锯齿 and reads razor-sharp at 32/48/64px!
    """
    # Exact pixel-art map (15 wide x 20 tall)
    # Legend:
    # '.' = transparent
    # 'O' = #232640 (1px indigo outline)
    # 'W' = #FFFFFF (crisp white top/left bevel highlight)
    # 'L' = #EBF4FF (ice white body)
    # 'B' = #CCE0FA (pale sky-blue body)
    # 'M' = #A9C4EB (periwinkle mid shadow)
    # 'S' = #829ED0 (cool blue deep bevel)
    # 'R' = #E83350 (tiny ruby accent gem)
    # 'P' = #FF8298 (ruby gem highlight)
    # 'D' = #B81B38 (ruby gem shadow)
    if style == "crystal_star":
        pattern = [
            "O..............",
            "OO.............",
            "OWO............",
            "OWWO...........",
            "OWWLO..........",
            "OWWLLO.........",
            "OWWLLBO........",
            "OWWLLBBO.......",
            "OWWLLBBBO......",
            "OWWLLBBBBO.....",
            "OWWLLBBBBBO....",
            "OWWLLBBBBMMO...",
            "OWWLLBMMMMMMO..",
            "OWWLBOOOOOOOO..",
            "OWWBO.OWMOO....",
            "OWBO..OWMMO....",
            "OBO....OPRO....",
            "OO.....ORDRO...",
            "O.......ODO....",
            "........OO.....",
        ]
    else:  # "classic_clean": super clean classic ice-crystal pointer
        pattern = [
            "O..............",
            "OO.............",
            "OWO............",
            "OWWO...........",
            "OWWLO..........",
            "OWWLLO.........",
            "OWWLLBO........",
            "OWWLLBBO.......",
            "OWWLLBBBO......",
            "OWWLLBBBBO.....",
            "OWWLLBBBBBO....",
            "OWWLLBBBBMMO...",
            "OWWLLBMMMMMMO..",
            "OWWLBOOOOOOOO..",
            "OWWBO.OWBMO....",
            "OWBO..OWBMO....",
            "OBO....OWBMO...",
            "OO.....OWSMO...",
            "O.......OSSO...",
            "........OOO....",
        ]

    cmap = {
        "O": hex_to_rgb("#232640"),
        "W": hex_to_rgb("#FFFFFF"),
        "L": hex_to_rgb("#EBF4FF"),
        "B": hex_to_rgb("#CCE0FA"),
        "M": hex_to_rgb("#A9C4EB"),
        "S": hex_to_rgb("#829ED0"),
        "R": hex_to_rgb("#E83350"),
        "P": hex_to_rgb("#FF8298"),
        "D": hex_to_rgb("#B81B38"),
    }

    arr = np.zeros((canvas_size, canvas_size, 4), dtype=np.uint8)
    for dy, row in enumerate(pattern):
        for dx, ch in enumerate(row):
            if ch != ".":
                y, x = oy + dy, ox + dx
                if 0 <= x < canvas_size and 0 <= y < canvas_size:
                    arr[y, x, :3] = cmap[ch]
                    arr[y, x, 3] = 255
    return Image.fromarray(arr, "RGBA"), (ox, oy)


def compose_cursor_64(
    char_tile: Image.Image,
    symbol_layer: Image.Image,
    char_anchor_br: tuple[int, int] = (62, 62),
    canvas_size: int = 64,
) -> tuple[Image.Image, Image.Image, int]:
    """Place sampled character tile at bottom-right anchor (leaving >=1px margin for 0 clips)
    and composite with symbol layer. Returns (composed, char_layer_64, overlap_pixels).
    """
    char_layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    cw, ch = char_tile.size
    px = max(1, min(canvas_size - 1 - cw, char_anchor_br[0] - cw))
    py = max(1, min(canvas_size - 1 - ch, char_anchor_br[1] - ch))
    char_layer.alpha_composite(char_tile, (px, py))

    c_arr = np.array(char_layer)
    s_arr = np.array(symbol_layer)
    overlap = int(((c_arr[:, :, 3] > 0) & (s_arr[:, :, 3] > 0)).sum())

    comp = char_layer.copy()
    comp.alpha_composite(symbol_layer)
    return comp, char_layer, overlap


@dataclass
class QAResult:
    name: str
    passed: bool
    width: int
    height: int
    expected_size: tuple[int, int]
    semi_transparent_pixels: int
    transparent_nonzero_rgb_pixels: int
    magenta_residue_pixels: int
    edge_clip_pixels: int
    unique_colors: int
    hotspot: tuple[int, int]
    hotspot_is_opaque: bool
    issues: list[str]


def run_qa_checks(
    im: Image.Image,
    name: str,
    hotspot: tuple[int, int],
    expected_size: tuple[int, int] = (64, 64),
    allow_bottom_touch: bool = False,
) -> QAResult:
    """Run automated QA checklist on a 1:1 logical pixel cursor asset."""
    arr = np.array(im.convert("RGBA"))
    h, w, _ = arr.shape
    a = arr[:, :, 3]
    rgb = arr[:, :, :3]

    semi = int(((a > 0) & (a < 255)).sum())
    dirty_rgb = int(((a == 0) & (rgb.sum(axis=2) > 0)).sum())

    fg = a == 255
    mag = int((fg & is_magenta_bg_mask(rgb, strict=True)).sum())

    # Edge clip check (top, left, right, and optionally bottom 1px border)
    top_clips = int(fg[0, :].sum())
    left_clips = int(fg[:, 0].sum())
    right_clips = int(fg[:, -1].sum())
    bottom_clips = 0 if allow_bottom_touch else int(fg[-1, :].sum())
    clips = top_clips + left_clips + right_clips + bottom_clips

    uniq = int(len(np.unique(rgb[fg].reshape(-1, 3), axis=0))) if fg.any() else 0
    hx, hy = hotspot
    hs_ok = bool(0 <= hx < w and 0 <= hy < h and fg[hy, hx])

    issues: list[str] = []
    if (w, h) != expected_size:
        issues.append(f"Size {(w, h)} != expected {expected_size}")
    if semi > 0:
        issues.append(f"Semi-transparent pixels: {semi} (must be 0)")
    if dirty_rgb > 0:
        issues.append(f"Transparent pixels with non-zero RGB: {dirty_rgb}")
    if mag > 0:
        issues.append(f"Magenta residue pixels: {mag}")
    if clips > 0:
        issues.append(f"Edge clipping pixels: {clips} (T={top_clips}, B={bottom_clips}, L={left_clips}, R={right_clips})")
    if not hs_ok:
        issues.append(f"Hotspot {hotspot} is not on an opaque pixel")

    return QAResult(
        name=name,
        passed=len(issues) == 0,
        width=w,
        height=h,
        expected_size=expected_size,
        semi_transparent_pixels=semi,
        transparent_nonzero_rgb_pixels=dirty_rgb,
        magenta_residue_pixels=mag,
        edge_clip_pixels=clips,
        unique_colors=uniq,
        hotspot=hotspot,
        hotspot_is_opaque=hs_ok,
        issues=issues,
    )


def save_qa_report(results: list[QAResult], out_path: Path) -> None:
    out_path.write_text(
        json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
