"""Standalone Windows .cur multi-resolution 32-bit RGBA DIB encoder & validator."""
from __future__ import annotations

from struct import pack, unpack_from
import numpy as np
from PIL import Image

STATIC_CUR_SIZES = (128, 96, 64, 48, 32)

# Standard 17-cursor Windows Control Panel\Cursors\Schemes order:
# (layer_prefix, cur_filename, inf_var, hotspot_mode)
CURSOR_SPECS = (
    ("01", "Normal Select.cur",     "pointer",      "project_hotspot"),
    ("02", "Help Select.cur",       "help",         "project_hotspot"),
    ("03", "Work.cur",              "work",         "project_hotspot"),
    ("04", "Busy.cur",              "busy",         "center"),
    ("05", "Precision Select.cur",  "cross",        "center"),
    ("06", "Text Select.cur",       "text",         "center"),
    ("07", "Handwriting.cur",       "handwrt",      "pencil_tip"),
    ("08", "Unavailable.cur",       "unavailiable", "center"),
    ("09", "Vertical Resize.cur",   "vert",         "center"),
    ("10", "Horizontal Resize.cur", "horz",         "center"),
    ("11", "Diagonal Resize 1.cur", "dgn1",         "center"),
    ("12", "Diagonal Resize 2.cur", "dgn2",         "center"),
    ("13", "Move.cur",              "move",         "center"),
    ("14", "Alternate Select.cur",  "alternate",    "top_center"),
    ("15", "Link.cur",              "link",         "finger_tip"),
    ("16", "Location Select.cur",   "pin",          "bottom_center"),
    ("17", "Person Select.cur",     "person",       "center"),
)


def _clean_transparent_rgb(im: Image.Image) -> Image.Image:
    arr = np.array(im.convert("RGBA"))
    arr[arr[:, :, 3] == 0, :3] = 0
    return Image.fromarray(arr, "RGBA")


def _encode_cur_dib(image: Image.Image) -> bytes:
    """Encode a 32-bit RGBA image into a Windows CUR DIB payload (BITMAPINFOHEADER + BGRA XOR + 1-bit AND)."""
    clean_rgba = _clean_transparent_rgb(image)
    width, height = clean_rgba.size
    if not (1 <= width <= 256 and 1 <= height <= 256):
        raise ValueError(f"Unsupported CUR size: {width}x{height}")

    bottom_up = clean_rgba.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    pixels = bottom_up.tobytes("raw", "BGRA")

    mask_row_bytes = ((width + 31) // 32) * 4
    mask = bytearray(mask_row_bytes * height)
    alpha_bytes = bottom_up.getchannel("A").tobytes()
    for y in range(height):
        row_off = y * width
        mask_off = y * mask_row_bytes
        for x in range(width):
            if alpha_bytes[row_off + x] == 0:
                mask[mask_off + (x >> 3)] |= 0x80 >> (x & 7)

    dib_header = pack(
        "<IiiHH6I",
        40,
        width,
        height * 2,
        1,
        32,
        0,
        len(pixels) + len(mask),
        0, 0, 0, 0,
    )
    return dib_header + pixels + bytes(mask)


def encode_cur_multi(entries: list[tuple[Image.Image, tuple[int, int]]]) -> bytes:
    count = len(entries)
    header = pack("<HHH", 0, 2, count)
    dir_entries: list[bytes] = []
    blobs: list[bytes] = []
    offset = 6 + 16 * count

    for img, (hx, hy) in entries:
        w, h = img.size
        dib = _encode_cur_dib(img)
        w_byte = 0 if w == 256 else w
        h_byte = 0 if h == 256 else h
        dir_entries.append(pack("<BBBBHHII", w_byte, h_byte, 0, 0, hx, hy, len(dib), offset))
        blobs.append(dib)
        offset += len(dib)

    return header + b"".join(dir_entries) + b"".join(blobs)


def verify_cur_blob(blob: bytes) -> list[tuple[int, int, int, int]]:
    reserved, typ, count = unpack_from("<HHH", blob, 0)
    assert reserved == 0 and typ == 2 and count == len(STATIC_CUR_SIZES), f"Bad CUR header: {(reserved, typ, count)}"
    info = []
    for i in range(count):
        off = 6 + i * 16
        wb, hb, _, _, hx, hy, sz, img_off = unpack_from("<BBBBHHII", blob, off)
        w = 256 if wb == 0 else wb
        h = 256 if hb == 0 else hb
        assert img_off + sz <= len(blob), "CUR entry exceeds file size"
        assert 0 <= hx < w and 0 <= hy < h, f"Hotspot out of range: {(hx, hy)} in {w}x{h}"
        info.append((w, h, hx, hy))
    return info
