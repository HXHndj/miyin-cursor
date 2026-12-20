"""Standalone Windows RIFF .ani animated cursor encoder & strict validator.

Each animation frame embeds a full multi-resolution (128/96/64/48/32) 32-bit RGBA
PNG-compressed .cur blob with transparent pixels RGB-zeroed. Using PNG payloads inside
each embedded .cur keeps all directory entry offsets well under 65,535 bytes so Windows
user32.dll LoadImageW / LoadAniIcon decodes all five resolutions bit-identically with
exact hotspots across Win10/Win11 DPI and CursorBaseSize scales.

Additionally, every animation step duration is automatically capped at
MAX_STEP_JIFFIES = 7 (<= 117 ms) via repeated `seq ` references to prevent Windows
global animation timer cold-start lag when switching between cursors.
"""
from __future__ import annotations

import io
from struct import pack, unpack_from
from typing import Any

from PIL import Image

from cur_codec import STATIC_CUR_SIZES, _clean_transparent_rgb, verify_cur_blob

AF_ICON = 0x00000001
AF_SEQUENCE = 0x00000002
MAX_STEP_JIFFIES = 7


def encode_cur_multi_png(entries: list[tuple[Image.Image, tuple[int, int]]]) -> bytes:
    """Encode multi-resolution 32-bit RGBA PNG-compressed .cur blob (transparent RGB=0)."""
    count = len(entries)
    header = pack("<HHH", 0, 2, count)
    dir_entries: list[bytes] = []
    blobs: list[bytes] = []
    offset = 6 + 16 * count

    for img, (hx, hy) in entries:
        clean = _clean_transparent_rgb(img)
        w, h = clean.size
        if not (1 <= w <= 256 and 1 <= h <= 256):
            raise ValueError(f"Unsupported CUR size: {w}x{h}")
        bio = io.BytesIO()
        clean.save(bio, format="PNG", compress_level=6)
        payload = bio.getvalue()
        wb = 0 if w == 256 else w
        hb = 0 if h == 256 else h
        dir_entries.append(pack("<BBBBHHII", wb, hb, 0, 0, hx, hy, len(payload), offset))
        blobs.append(payload)
        offset += len(payload)

    blob = header + b"".join(dir_entries) + b"".join(blobs)
    verify_cur_blob(blob)
    return blob


def build_multires_cur_frame(
    im: Image.Image,
    hotspot: tuple[int, int],
    *,
    use_png: bool = True,
) -> bytes:
    """Pack a square RGBA frame into a 5-size (128/96/64/48/32) .cur blob."""
    size = im.width
    if im.width != im.height:
        raise ValueError(f"Cursor frame must be square, got {im.size}")
    entries: list[tuple[Image.Image, tuple[int, int]]] = []
    master = tuple(round((t + 0.5) * 128 / size - 0.5) for t in hotspot)
    src_hot_px = im.getpixel(hotspot)
    for n in STATIC_CUR_SIZES:
        hot = tuple((t * n + 64) // 128 for t in master)
        resample = Image.Resampling.NEAREST if (n % size == 0) else Image.Resampling.LANCZOS
        img = _clean_transparent_rgb(im.resize((n, n), resample))
        if src_hot_px[3] and img.getpixel(hot)[3] < 180:
            img.putpixel(hot, src_hot_px)
        entries.append((img, hot))
    if use_png:
        return encode_cur_multi_png(entries)
    from cur_codec import encode_cur_multi

    return encode_cur_multi(entries)


def _riff_chunk(fourcc: bytes, payload: bytes) -> bytes:
    if len(fourcc) != 4:
        raise ValueError(f"Invalid FOURCC: {fourcc!r}")
    pad = b"\x00" if (len(payload) & 1) else b""
    return fourcc + pack("<I", len(payload)) + payload + pad


def _riff_list(list_type: bytes, chunks: list[bytes]) -> bytes:
    if len(list_type) != 4:
        raise ValueError(f"Invalid LIST type: {list_type!r}")
    return _riff_chunk(b"LIST", list_type + b"".join(chunks))


def ms_to_jiffies(ms: int) -> int:
    """Convert milliseconds to Windows ANI jiffies (1 jiffy = 1/60 s ~= 16.67 ms)."""
    return max(1, int(round(ms * 60.0 / 1000.0)))


def encode_ani(
    cur_frames: list[bytes],
    step_indices: list[int],
    step_jiffies: list[int],
    name: str = "",
    author: str = "Miyin Cursor Project",
    max_step_jiffies: int = MAX_STEP_JIFFIES,
) -> bytes:
    """Encode deduplicated multi-resolution .cur frames into a Windows RIFF ACON .ani blob.

    Any step exceeding `max_step_jiffies` is split into evenly distributed repeated `seq `
    steps so total timing is preserved while eliminating Windows cursor-switch cold-start lag.
    """
    if not cur_frames:
        raise ValueError("cur_frames must not be empty")
    if len(step_indices) != len(step_jiffies) or not step_indices:
        raise ValueError("step_indices and step_jiffies must be non-empty and equal length")

    n_frames = len(cur_frames)
    for idx in step_indices:
        if not (0 <= idx < n_frames):
            raise ValueError(f"Frame index out of range: {idx} not in [0, {n_frames})")
    for j in step_jiffies:
        if j < 1:
            raise ValueError(f"Jiffy duration must be >= 1, got {j}")

    # Validate every frame is a clean multi-res .cur with matching dimensions/hotspots
    first_meta = verify_cur_blob(cur_frames[0])
    for i, blob in enumerate(cur_frames[1:], 1):
        meta = verify_cur_blob(blob)
        if meta != first_meta:
            raise ValueError(f"Frame {i} CUR layout {meta} != frame 0 layout {first_meta}")

    # Expand long hold steps into <= max_step_jiffies sub-steps referencing the same frame
    split_indices: list[int] = []
    split_jiffies: list[int] = []
    for idx, total_j in zip(step_indices, step_jiffies):
        if max_step_jiffies > 0 and total_j > max_step_jiffies:
            n_chunks = (total_j + max_step_jiffies - 1) // max_step_jiffies
            base_j, rem = divmod(total_j, n_chunks)
            for c_idx in range(n_chunks):
                split_indices.append(idx)
                split_jiffies.append(base_j + (1 if c_idx < rem else 0))
        else:
            split_indices.append(idx)
            split_jiffies.append(total_j)

    n_steps = len(split_indices)
    use_seq = split_indices != list(range(n_frames))
    flags = AF_ICON | (AF_SEQUENCE if use_seq else 0)
    default_rate = split_jiffies[0]

    top_chunks: list[bytes] = []

    # Optional ASCII metadata chunk (LIST INFO)
    info_chunks: list[bytes] = []
    if name:
        info_chunks.append(_riff_chunk(b"INAM", name.encode("ascii") + b"\x00"))
    if author:
        info_chunks.append(_riff_chunk(b"IART", author.encode("ascii") + b"\x00"))
    if info_chunks:
        top_chunks.append(_riff_list(b"INFO", info_chunks))

    # anih header (36 bytes): cbSize, nFrames, nSteps, cx, cy, cBitCount, cPlanes, JifRate, flags
    anih_payload = pack(
        "<9I",
        36,
        n_frames,
        n_steps,
        0,
        0,
        0,
        0,
        default_rate,
        flags,
    )
    top_chunks.append(_riff_chunk(b"anih", anih_payload))

    # rate chunk (1 DWORD jiffy count per playback step)
    rate_payload = pack(f"<{n_steps}I", *split_jiffies)
    top_chunks.append(_riff_chunk(b"rate", rate_payload))

    # seq chunk when frames are reused across steps
    if use_seq:
        seq_payload = pack(f"<{n_steps}I", *split_indices)
        top_chunks.append(_riff_chunk(b"seq ", seq_payload))

    # LIST fram containing icon chunks (each is a complete multi-res .cur)
    icon_chunks = [_riff_chunk(b"icon", blob) for blob in cur_frames]
    top_chunks.append(_riff_list(b"fram", icon_chunks))

    body = b"ACON" + b"".join(top_chunks)
    return b"RIFF" + pack("<I", len(body)) + body


def parse_ani_blob(blob: bytes) -> dict[str, Any]:
    """Parse and strictly validate a Windows RIFF ACON .ani binary blob."""
    if len(blob) < 12 or blob[:4] != b"RIFF" or blob[8:12] != b"ACON":
        raise ValueError("Not a valid RIFF ACON .ani file")
    riff_size = unpack_from("<I", blob, 4)[0]
    if 8 + riff_size != len(blob):
        raise ValueError(f"RIFF size mismatch: header says {8 + riff_size}, actual {len(blob)}")

    pos = 12
    anih: tuple[int, ...] | None = None
    rates: list[int] | None = None
    seq: list[int] | None = None
    frames: list[bytes] = []
    info: dict[str, str] = {}

    while pos < len(blob):
        if pos + 8 > len(blob):
            raise ValueError("Truncated RIFF chunk header")
        cid = blob[pos : pos + 4]
        csz = unpack_from("<I", blob, pos + 4)[0]
        data_start = pos + 8
        data_end = data_start + csz
        if data_end > len(blob):
            raise ValueError(f"Truncated chunk {cid!r}")
        data = blob[data_start:data_end]
        pos = data_end + (csz & 1)

        if cid == b"anih":
            if csz != 36:
                raise ValueError(f"Invalid anih size: {csz}")
            anih = unpack_from("<9I", data, 0)
        elif cid == b"rate":
            if csz % 4 != 0:
                raise ValueError(f"Invalid rate chunk size: {csz}")
            rates = list(unpack_from(f"<{csz // 4}I", data, 0))
        elif cid == b"seq ":
            if csz % 4 != 0:
                raise ValueError(f"Invalid seq chunk size: {csz}")
            seq = list(unpack_from(f"<{csz // 4}I", data, 0))
        elif cid == b"LIST":
            if csz < 4:
                raise ValueError("Empty LIST chunk")
            ltype = data[:4]
            lpos = 4
            while lpos < len(data):
                scid = data[lpos : lpos + 4]
                scsz = unpack_from("<I", data, lpos + 4)[0]
                sstart = lpos + 8
                send = sstart + scsz
                if send > len(data):
                    raise ValueError(f"Truncated LIST subchunk {scid!r}")
                sdata = data[sstart:send]
                lpos = send + (scsz & 1)
                if ltype == b"fram" and scid == b"icon":
                    frames.append(sdata)
                elif ltype == b"INFO":
                    info[scid.decode("ascii", errors="replace")] = sdata.rstrip(b"\x00").decode(
                        "ascii", errors="replace"
                    )

    if anih is None:
        raise ValueError("Missing anih chunk")
    cb_size, n_frames, n_steps, _w, _h, _bc, _pl, disp_rate, flags = anih
    if cb_size != 36:
        raise ValueError(f"Unexpected anih cbSize={cb_size}")
    if not (flags & AF_ICON):
        raise ValueError("ANI must set AF_ICON flag")
    if len(frames) != n_frames or n_frames == 0:
        raise ValueError(f"Frame count mismatch: anih={n_frames}, fram={len(frames)}")
    if rates is not None and len(rates) != n_steps:
        raise ValueError(f"Rate length mismatch: {len(rates)} != {n_steps}")
    if flags & AF_SEQUENCE:
        if seq is None or len(seq) != n_steps:
            raise ValueError("AF_SEQUENCE set but seq chunk missing or wrong length")
        if any(not (0 <= idx < n_frames) for idx in seq):
            raise ValueError("seq contains out-of-range frame index")
    else:
        if n_steps != n_frames:
            raise ValueError(f"Without AF_SEQUENCE, nSteps ({n_steps}) must equal nFrames ({n_frames})")
        seq = list(range(n_frames))

    if rates is None:
        rates = [disp_rate] * n_steps

    frame_metas = [verify_cur_blob(f) for f in frames]
    for i, m in enumerate(frame_metas[1:], 1):
        if m != frame_metas[0]:
            raise ValueError(f"Frame {i} CUR metadata {m} != frame 0 {frame_metas[0]}")

    return {
        "n_frames": n_frames,
        "n_steps": n_steps,
        "default_rate": disp_rate,
        "max_rate": max(rates),
        "flags": flags,
        "rates": rates,
        "seq": seq,
        "frames": frames,
        "cur_meta": frame_metas[0],
        "info": info,
    }
