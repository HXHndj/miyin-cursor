"""Miyin Crimson • build new editable projects once, then export current edits."""
import sys, math, json, zipfile, argparse
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
D=Path(__file__).resolve().parent
REPO=D.parents[1]
sys.path[:0]=[str(REPO/'scripts')]
from pixelstudio import Project, encode, decode, ROOT
from pixel_pipeline import ensure_crisp_1px_outline as edge, snap_to_palette
from cur_codec import CURSOR_SPECS, STATIC_CUR_SIZES, encode_cur_multi, verify_cur_blob
roles=json.loads((REPO/'scripts'/'manifest.json').read_text(encoding='utf8'))['cursors']
pal=['#'+v for v in '232640 740E28 960F30 B81836 CE193D E82A4A F84762 FF768E FF9DAF FFD6E0 FFFFFF FFF8EE FFE9C7 FFE697 F7D47A EEB453 D99B38 B57024 864319 D9AF84'.split()]
N,B,M,R,C,A,P,L,H,S,W,I,Q,Y,G,O,T,J,K,U=pal
def blank(n=64):return Image.new('RGBA',(n,n))
def poly(im,pts,c):ImageDraw.Draw(im).polygon(pts,c)
def line(im,pts,c,w=1,joint=None):ImageDraw.Draw(im).line(pts,c,w,joint=joint)
def _clean_top_right_badge(sheet_im, rect, target_size):
    """Extract ONLY the upper-right ? or hourglass badge cleanly from sheet.png (no old-arrow slivers)."""
    sub = sheet_im.crop(rect)
    arr = np.array(sub)
    # Keep only solid components in the upper-right corner (strictly detached from old arrow)
    from collections import deque
    a = arr[:, :, 3] >= 185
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
                    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and a[ny, nx] and not vis[ny, nx]:
                            vis[ny, nx] = True
                            q.append((ny, nx))
                # Keep components whose centroid is in the right half & upper half of rect
                xs = [p[1] for p in pts]
                ys = [p[0] for p in pts]
                if len(pts) >= 25 and (sum(xs) / len(pts)) > w * 0.62 and (sum(ys) / len(pts)) < h * 0.55:
                    for py, px in pts:
                        keep[py, px] = True
    out = arr.copy()
    out[~keep] = 0
    im_clean = Image.fromarray(out, 'RGBA')
    bb = im_clean.getbbox()
    im_clean = im_clean.crop(bb)
    scale = min(target_size[0] / im_clean.width, target_size[1] / im_clean.height)
    nw = max(4, int(round(im_clean.width * scale)))
    nh = max(4, int(round(im_clean.height * scale)))
    res = im_clean.resize((nw, nh), Image.Resampling.BOX)
    ra = np.array(res)
    m = ra[:, :, 3] >= 160
    ra[~m] = 0
    ra[m, 3] = 255
    ra = np.array(snap_to_palette(Image.fromarray(ra), pal, False))
    core = m & np.logical_and.reduce([np.roll(m, k, axis=t) for k in (-1, 1) for t in (0, 1)])
    ra[m & ~core] = [35, 38, 64, 255]
    return Image.fromarray(ra, 'RGBA')


def _build_arrow_01():
    """Sample user's new ruby-crystal barbed arrow (source/arrow_01.png) cleanly onto 64x64."""
    raw = Image.open(D / 'source/arrow_01.png').convert('RGBA')
    ra = np.array(raw)
    m = ra[:, :, 3] >= 185
    ys, xs = np.where(m)
    crop = raw.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    # Native logical size is ~39x44; fit cleanly to 39x43 with crisp core medoid sampling
    gw, gh = 39, 43
    ca = np.array(crop)
    sh, sw = ca.shape[:2]
    cw, ch = sw / gw, sh / gh
    out = np.zeros((gh, gw, 4), dtype=np.uint8)
    for gy in range(gh):
        y0 = max(0, int(math.floor((gy + 0.22) * ch)))
        y1 = min(sh, max(y0 + 1, int(math.ceil((gy + 0.78) * ch))))
        for gx in range(gw):
            x0 = max(0, int(math.floor((gx + 0.22) * cw)))
            x1 = min(sw, max(x0 + 1, int(math.ceil((gx + 0.78) * cw))))
            patch = ca[y0:y1, x0:x1]
            fg = patch[:, :, 3] >= 180
            if fg.mean() < 0.42:
                continue
            pts = patch[fg][:, :3].astype(np.float32)
            med = np.median(pts, axis=0)
            best = pts[int(np.argmin(np.sum((pts - med) ** 2, axis=1)))]
            out[gy, gx, :3] = np.clip(np.round(best), 0, 255).astype(np.uint8)
            out[gy, gx, 3] = 255
    tile = blank()
    tile.alpha_composite(Image.fromarray(out, 'RGBA'), (7, 9))
    arr = np.array(tile)
    mask = arr[:, :, 3] > 0
    arr = np.array(snap_to_palette(Image.fromarray(arr), pal, False))
    core = mask & np.logical_and.reduce([np.roll(mask, k, axis=t) for k in (-1, 1) for t in (0, 1)])
    arr[mask & ~core] = [35, 38, 64, 255]
    return arr


def _split_layers(arr):
    mask = arr[:, :, 3] > 0
    navy = (arr == [35, 38, 64, 255]).all(axis=2)
    red = (arr[:, :, 0].astype(int) - arr[:, :, 1] > 48) & (arr[:, :, 2] > arr[:, :, 1])
    layers = []
    for name, m in [('描边', navy), ('绯红', red), ('珍珠与金边', mask & ~navy & ~red)]:
        if m.any():
            a = arr.copy()
            a[~m] = 0
            layers.append((name, Image.fromarray(a)))
    return layers


def _ds_hi_to_64(im_hi, ss=8, thr=0.45):
    """Medoid-sample an (64*ss)x(64*ss) RGBA image cleanly onto 64x64 with binary alpha."""
    a = np.array(im_hi)
    blocks = a.reshape(64, ss, 64, ss, 4).transpose(0, 2, 1, 3, 4).reshape(64, 64, ss * ss, 4)
    out = np.zeros((64, 64, 4), dtype=np.uint8)
    for y in range(64):
        for x in range(64):
            cell = blocks[y, x]
            op = cell[cell[:, 3] > 128]
            if len(op) < ss * ss * thr:
                continue
            med = np.median(op[:, :3], axis=0)
            best = op[int(np.argmin(np.sum((op[:, :3].astype(float) - med) ** 2, axis=1)))]
            out[y, x] = [best[0], best[1], best[2], 255]
    return out


def _outline_and_snap_64(arr):
    """Add uniform crisp 1px #232640 outline (4-conn + clean corners) and snap to Crimson Air palette."""
    m = arr[:, :, 3] > 0
    dil = m.copy()
    dil[1:, :] |= m[:-1, :]; dil[:-1, :] |= m[1:, :]
    dil[:, 1:] |= m[:, :-1]; dil[:, :-1] |= m[:, 1:]
    dil8 = dil.copy()
    dil8[1:, 1:] |= m[:-1, :-1]; dil8[1:, :-1] |= m[:-1, 1:]
    dil8[:-1, 1:] |= m[1:, :-1]; dil8[:-1, :-1] |= m[1:, 1:]
    out = np.zeros_like(arr)
    out[dil8] = [35, 38, 64, 255]
    out[m] = arr[m]
    return np.array(snap_to_palette(Image.fromarray(out, 'RGBA'), pal, False))


def _draw_ruby_head_hi(draw, tip_x, tip_y, dx, dy, length, half_w, notch_ratio=0.76, ss=8):
    """Draw a lush 3D faceted Crimson Air ruby arrowhead pointing along (-dx, -dy) from base to tip."""
    # Unit axis u = (dx, dy) from tip toward shaft; perpendicular p = (-dy, dx)
    px, py = -dy, dx
    def pt(along, perp):
        return ((tip_x + along * dx + perp * px) * ss, (tip_y + along * dy + perp * py) * ss)

    vn = length * notch_ratio
    # Full silhouette
    draw.polygon([pt(0, 0), pt(length, half_w), pt(vn, 0), pt(length, -half_w)], fill=A)
    # Left/bright ruby crystal facets
    draw.polygon([pt(0, 0), pt(length, -half_w), pt(length * 0.56, -half_w * 0.14)], fill=L)
    draw.polygon([pt(0, 0), pt(length * 0.68, -half_w * 0.68), pt(length * 0.52, -half_w * 0.16)], fill=H)
    draw.polygon([pt(0.5, 0), pt(length * 0.36, -half_w * 0.34), pt(length * 0.38, -half_w * 0.08)], fill=S)
    draw.polygon([pt(length, -half_w), pt(vn, 0), pt(length * 0.56, -half_w * 0.14)], fill=P)
    # Center facet ridge
    draw.polygon([pt(0, 0), pt(length * 0.56, -half_w * 0.14), pt(vn, 0), pt(length * 0.56, half_w * 0.20)], fill=A)
    # Right/deep ruby crystal facets
    draw.polygon([pt(0, 0), pt(length * 0.56, half_w * 0.20), pt(length, half_w)], fill=C)
    draw.polygon([pt(length * 0.56, half_w * 0.20), pt(length, half_w), pt(vn, 0)], fill=R)
    draw.polygon([pt(length * 0.72, half_w * 0.45), pt(length, half_w), pt(vn * 1.05, half_w * 0.22)], fill=M)


def _draw_gold_shaft_hi(draw, x0, y0, x1, y1, half_w, ss=8):
    """Draw a plump cream-pearl & champagne-gold beveled shaft matching 14-alternate-select."""
    vx, vy = x1 - x0, y1 - y0
    dist = math.hypot(vx, vy)
    dx, dy = vx / dist, vy / dist
    px, py = -dy, dx  # left/top perpendicular
    def pt(t, w):
        return ((x0 + t * dx + w * px) * ss, (y0 + t * dy + w * py) * ss)
    # Base warm cream-gold
    draw.polygon([pt(0, -half_w), pt(dist, -half_w), pt(dist, half_w), pt(0, half_w)], fill=Q)
    # Bright pearl-cream highlight edge
    draw.polygon([pt(0, -half_w), pt(dist, -half_w), pt(dist, -half_w * 0.15), pt(0, -half_w * 0.15)], fill=I)
    draw.polygon([pt(0, -half_w), pt(dist, -half_w), pt(dist, -half_w * 0.55), pt(0, -half_w * 0.55)], fill=W)
    # Rich champagne-gold & amber shadow edge
    draw.polygon([pt(0, half_w * 0.20), pt(dist, half_w * 0.20), pt(dist, half_w), pt(0, half_w)], fill=G)
    draw.polygon([pt(0, half_w * 0.62), pt(dist, half_w * 0.62), pt(dist, half_w), pt(0, half_w)], fill=O)


def _draw_center_star_hi(draw, cx, cy, r_out, r_in, ss=8):
    """Draw a bold 3D faceted crimson 5-point star centered at (cx, cy)."""
    outer, inner = [], []
    for k in range(5):
        ao = math.radians(-90 + k * 72)
        ai = math.radians(-90 + k * 72 + 36)
        outer.append(((cx + r_out * math.cos(ao)) * ss, (cy + r_out * math.sin(ao)) * ss))
        inner.append(((cx + r_in * math.cos(ai)) * ss, (cy + r_in * math.sin(ai)) * ss))
    fcols = [H, P, L, A, A, R, C, M, S, L]
    for k in range(5):
        draw.polygon([(cx * ss, cy * ss), inner[(k - 1) % 5], outer[k]], fill=fcols[2 * k])
        draw.polygon([(cx * ss, cy * ss), outer[k], inner[k]], fill=fcols[2 * k + 1])


def _build_resize_vertical_09():
    """Beefed-up 23x47 vertical resize: 5.5px plump cream-gold shaft + bold 21x13 ruby arrowheads."""
    SS = 8
    im = Image.new('RGBA', (64 * SS, 64 * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = 31.5
    # Plump vertical gold shaft (x ~ 29..34, y ~ 18..45)
    _draw_gold_shaft_hi(d, cx, 17.5, cx, 45.5, half_w=2.7, ss=SS)
    # Subtle gold cast shadows under both arrowhead notches
    d.rectangle(((cx - 2.7) * SS, 18 * SS, (cx + 2.7) * SS, 21.5 * SS), fill=T)
    d.rectangle(((cx - 2.7) * SS, 41.5 * SS, (cx + 2.7) * SS, 45 * SS), fill=T)
    # Bold top & bottom faceted ruby arrowheads (total inner span y=9..54 -> outlined 47px tall!)
    _draw_ruby_head_hi(d, cx, 9.5, 0.0, 1.0, length=13.0, half_w=9.8, notch_ratio=0.76, ss=SS)
    _draw_ruby_head_hi(d, cx, 53.5, 0.0, -1.0, length=13.0, half_w=9.8, notch_ratio=0.76, ss=SS)
    arr = _ds_hi_to_64(im, SS, thr=0.42)
    return _outline_and_snap_64(arr)


def _build_resize_diag_11():
    """Beefed-up 41x41 diagonal NW-SE resize: plump 5px diagonal gold shaft + bold faceted ruby arrowheads."""
    SS = 8
    im = Image.new('RGBA', (64 * SS, 64 * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s2 = math.sqrt(0.5)
    # Plump diagonal gold shaft from (20,20) to (43,43)
    _draw_gold_shaft_hi(d, 19.5, 19.5, 43.5, 43.5, half_w=2.55, ss=SS)
    # Bold NW & SE faceted ruby arrowheads (inner tips at (12.5,12.5) and (50.5,50.5) -> outlined 41x41!)
    _draw_ruby_head_hi(d, 12.5, 12.5, s2, s2, length=12.8, half_w=9.4, notch_ratio=0.75, ss=SS)
    _draw_ruby_head_hi(d, 50.5, 50.5, -s2, -s2, length=12.8, half_w=9.4, notch_ratio=0.75, ss=SS)
    arr = _ds_hi_to_64(im, SS, thr=0.42)
    return _outline_and_snap_64(arr)


def _build_move_13():
    """Beefed-up 47x47 4-way Move: plump 5.5px gold cross + 4 bold faceted ruby arrowheads + crisp 13x13 crimson star."""
    SS = 8
    body_im = Image.new('RGBA', (64 * SS, 64 * SS), (0, 0, 0, 0))
    bd = ImageDraw.Draw(body_im)
    c = 31.5
    # Plump cross shafts
    _draw_gold_shaft_hi(bd, c, 18.0, c, 45.0, half_w=2.6, ss=SS)
    _draw_gold_shaft_hi(bd, 18.0, c, 45.0, c, half_w=2.6, ss=SS)
    # 4 bold cardinal faceted ruby arrowheads (inner tips at 9.5 & 53.5 -> outlined 47x47!)
    _draw_ruby_head_hi(bd, c, 9.5, 0.0, 1.0, length=11.8, half_w=8.8, notch_ratio=0.76, ss=SS)
    _draw_ruby_head_hi(bd, c, 53.5, 0.0, -1.0, length=11.8, half_w=8.8, notch_ratio=0.76, ss=SS)
    _draw_ruby_head_hi(bd, 9.5, c, 1.0, 0.0, length=11.8, half_w=8.8, notch_ratio=0.76, ss=SS)
    _draw_ruby_head_hi(bd, 53.5, c, -1.0, 0.0, length=11.8, half_w=8.8, notch_ratio=0.76, ss=SS)
    body64 = _ds_hi_to_64(body_im, SS, thr=0.42)

    # Crisp 13x13 3D faceted crimson 5-point star centered at (31.5, 31.5) with dark ruby rim separation!
    star_im = Image.new('RGBA', (64 * SS, 64 * SS), (0, 0, 0, 0))
    sd = ImageDraw.Draw(star_im)
    _draw_center_star_hi(sd, c, c, r_out=6.8, r_in=3.0, ss=SS)
    star64 = _ds_hi_to_64(star_im, SS, thr=0.40)

    stm = star64[:, :, 3] > 0
    st_dil = stm.copy()
    st_dil[1:, :] |= stm[:-1, :]; st_dil[:-1, :] |= stm[1:, :]
    st_dil[:, 1:] |= stm[:, :-1]; st_dil[:, :-1] |= stm[:, 1:]
    st_ring = st_dil & (~stm)
    in_body = body64[:, :, 3] > 0
    body64[st_ring & in_body] = [116, 14, 40, 255]  # deep ruby rim against gold shafts
    body64[st_ring & (~in_body)] = [35, 38, 64, 255]
    body64[stm] = star64[stm]
    return _outline_and_snap_64(body64)


def build(i):
    src=Image.open(D/'source/sheet.png').convert('RGBA')
    rects=[(60,50,209,210),(332,31,520,210),(610,35,801,210),(917,50,1037,220),(1167,51,1347,225),
           (104,329,171,491),(336,318,505,495),(615,323,782,493),(946,318,1010,498),(1165,372,1346,446),
           (63,616,210,762),(344,616,495,762),(603,595,796,782),(911,598,1045,783),(1184,598,1336,781),
           (62,875,213,1069),(342,880,494,1059)]
    dims=[(42,45),(53,50),(54,49),(29,46),(46,45),(19,46),(40,43),(42,42),(17,47),(47,17),(36,36),(36,36),(47,47),(32,45),(33,43),(32,42),(35,41)]

    # Beefed-up bold ruby arrowheads & plump cream-gold shafts for 09-13 (100% symmetric!)
    if i == 9:
        return _split_layers(_build_resize_vertical_09()), (31, 31)
    if i == 10:
        arr = np.array(Image.fromarray(_build_resize_vertical_09(), 'RGBA').transpose(Image.Transpose.TRANSPOSE))
        return _split_layers(arr), (31, 31)
    if i == 11:
        return _split_layers(_build_resize_diag_11()), (31, 31)
    if i == 12:
        arr = np.array(Image.fromarray(_build_resize_diag_11(), 'RGBA').transpose(Image.Transpose.FLIP_LEFT_RIGHT))
        return _split_layers(arr), (31, 31)
    if i == 13:
        return _split_layers(_build_move_13()), (31, 31)

    # New user-provided ruby-crystal barbed arrow for 01 / 02 / 03!
    if i in (1, 2, 3):
        arr = _build_arrow_01()
        if i == 2:
            badge = _clean_top_right_badge(src, rects[1], (16, 22))
            comp = Image.fromarray(arr, 'RGBA')
            comp.alpha_composite(badge, (43, 5))
            arr = np.array(comp)
        elif i == 3:
            badge = _clean_top_right_badge(src, rects[2], (16, 22))
            comp = Image.fromarray(arr, 'RGBA')
            comp.alpha_composite(badge, (43, 5))
            arr = np.array(comp)
        mask = arr[:, :, 3] > 0
        yy, xx = np.where(mask)
        idx = (xx + yy).argmin()
        hs = (int(xx[idx]), int(yy[idx]))
        return _split_layers(arr), hs

    w,h=dims[i-1]
    x,y=(64-w)//2,(64-h)//2
    im=src.crop(rects[i-1]).resize((w,h),Image.Resampling.BOX)
    tile=blank()
    tile.alpha_composite(im,(x,y))
    arr=np.array(tile)
    mask=arr[:,:,3]>=185
    arr[~mask]=0
    arr[mask,3]=255
    arr=np.array(snap_to_palette(Image.fromarray(arr),pal,False))
    core=mask & np.logical_and.reduce([np.roll(mask,k,axis=t) for k in (-1,1) for t in (0,1)])
    arr[mask&~core]=[35,38,64,255]
    hs=(31,31)
    if i in (7,14,15,16):
        yy,xx=np.where(mask)
        cost={7:xx-yy,14:yy*10+abs(xx-31),15:yy*10+abs(xx-25),16:-yy*10+abs(xx-31)}[i]
        idx=cost.argmin()
        hs=int(xx[idx]),int(yy[idx])
    if i==5:
        arr[29:34,29:34]=0
        arr[31,31]=[35,38,64,255]
    return _split_layers(arr),hs

def pack(im,hs,target):
    entries=[]
    for n in STATIC_CUR_SIZES:
        size=im.width
        # Windows LoadImage scales the first directory hotspot with MulDiv.
        master=tuple(round((t+.5)*128/size-.5) for t in hs)
        hot=tuple((t*n+64)//128 for t in master)
        native=tuple(int((t+.5)*n/size) for t in hs)
        img=im.resize((n,n),Image.Resampling.NEAREST if n%size==0 else Image.Resampling.LANCZOS)
        single=img.copy()
        if im.getpixel(hs)[3] and single.getpixel(native)[3]<180:
            single.putpixel(native,im.getpixel(hs))
        sub=target.parent.parent/'fixed'/target.parent.name/str(n)
        sub.mkdir(exist_ok=True,parents=True)
        (sub/target.name).write_bytes(encode_cur_multi([(single,native)]))
        if im.getpixel(hs)[3] and img.getpixel(hot)[3]<180:
            img.putpixel(hot,im.getpixel(hs))
        entries.append((img,hot))
    data=encode_cur_multi(entries)
    assert verify_cur_blob(data)==[(im.width,im.height,*h) for im,h in entries]
    target.write_bytes(data)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--init',action='store_true',help='Create missing projects only')
    parser.add_argument('--refresh',type=str,default='',help='Comma-separated cursor indices (e.g. 1,2,3,10,12) to rebuild in Pixel Studio')
    parser.add_argument('--draft',action='store_true',help='Preview source without changing projects')
    args=parser.parse_args()
    refresh_set={int(x) for x in args.refresh.split(',') if x.strip()}
    # Per-cursor character hotspot anchor: keeps ALL 17 icons at full 1:1 64px native scale (zero crushed 07/16/01-03!)
    char_anchors={
        1:(14,14), 2:(14,14), 3:(14,14),
        7:(12,46), 16:(25,46),
    }
    out=D/('draft' if args.draft else 'export')
    for folder in ['png','layers','character','cur','character-cur','symbols164']:
        (out/folder).mkdir(exist_ok=True,parents=True)
    board=Image.new('RGBA',(900,720),'#eff1f8')
    full=Image.new('RGBA',(984,820),'#eff1f8')
    strip=Image.new('RGBA',(17*64,144),'#323449')
    manifest={}
    documents=[]
    import base64, subprocess, tempfile
    def raw(im):return base64.b64encode(im.tobytes()).decode()
    for i,(key,meta) in enumerate(roles.items(),1):
        name='CrimsonAir-'+key
        p=Project(name,64)
        if args.draft or (i in refresh_set) or (args.init and not p.path.exists()):
            if (i in refresh_set) and (not args.draft) and p.path.exists():
                import shutil; shutil.rmtree(p.path)
            layers,hs=build(i)
            p.data.update(hotspot=list(hs),palette=pal)
            for title,im in layers:p.add(title,src=encode(im))
            if not args.draft:p.save()
        if not args.draft:p=Project.open(name)
        hs=tuple(p.data['hotspot'])
        tile=p.render(64)
        assert set(np.unique(np.asarray(tile)[:,:,3]))<={0,255}
        if args.init or args.draft or (i in refresh_set):assert tile.getpixel(hs)[3],(key,hs)
        documents.append(dict(key=key,merged=raw(tile),layers=[dict(name=l['name'],hidden=not l['visible'],opacity=l['opacity'],raw=raw(decode(l['src'],64))) for l in p.data['layers'] if not l['ref']]))
        if i==1:tile.resize((512,512),Image.Resampling.NEAREST).save(out/'hero.png')
        tile.save(out/'png'/f'{key}.png')
        for k,layer in enumerate(p.data['layers']):
            decode(layer['src'],64).save(out/'layers'/f'{i:02}-{k:02}.png')
        pack(tile,hs,out/'cur'/CURSOR_SPECS[i-1][1])
        face=blank(164)
        face.alpha_composite(Image.open(REPO/'master-assets/eye-states'/f"{meta['eye_state']}-104x114.png").convert('RGBA'),(56,46))
        guard=np.asarray(edge(edge(edge(face))))[:,:,3]
        ax,ay=char_anchors.get(i,(25,25))
        for size in range(64,23,-1):
            thumb=tile.resize((size,size),Image.Resampling.NEAREST)
            offset=(ax-int((hs[0]+.5)*size/64), ay-int((hs[1]+.5)*size/64))
            thumb.putpixel((ax-offset[0], ay-offset[1]),tile.getpixel(hs))
            symbol=blank(164)
            symbol.alpha_composite(thumb,offset)
            if symbol.getbbox()[0]<2 or symbol.getbbox()[1]<2:continue
            if np.count_nonzero(np.asarray(symbol)[:,:,3])!=np.count_nonzero(np.asarray(thumb)[:,:,3]):continue
            if np.any(np.asarray(symbol)[:,:,3]&guard):continue
            break
        else:raise ValueError(key)
        symbol.save(out/'symbols164'/f'{key}.png')
        face.alpha_composite(symbol)
        face.save(out/'character'/f'{key}.png')
        pack(face,(ax,ay),out/'character-cur'/CURSOR_SPECS[i-1][1])
        manifest[key]=dict(project=name,hotspot=hs,character_hotspot=[ax,ay],eye=meta['eye_state'],scale=size,layers=[l['name'] for l in p.data['layers']])
        x,y=(i-1)%5*180,(i-1)//5*180
        board.alpha_composite(tile.resize((160,160),Image.Resampling.NEAREST),(x+10,y+4))
        ImageDraw.Draw(board).text((x+90,y+163),CURSOR_SPECS[i-1][1][:-4],font=ImageFont.truetype('arial.ttf',14),anchor='mm',fill=N)
        full.alpha_composite(face,((i-1)%6*164,(i-1)//6*164))
        for j,n in enumerate((64,48,32)):
            strip.alpha_composite(tile.resize((n,n),Image.Resampling.LANCZOS),((i-1)*64+(64-n)//2,[0,64,112][j]))
    board.save(out/'overview.png')
    full.crop((0,0,984,492)).save(out/'composed.png')
    strip.save(out/'sizes.png')
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    (out/'psd').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'pixels.json'
        f.write_text(json.dumps(documents),encoding='utf8')
        subprocess.run(['node',str(D/'psd.cjs'),str(f),str(out/'psd')],check=True)
    if args.draft:return
    with zipfile.ZipFile(D/'Miyin-CrimsonAir.zip','w',zipfile.ZIP_DEFLATED) as z:
        for root in [out,D/'source']:
            for f in root.rglob('*'):
                if f.is_file():z.write(f,f.relative_to(D))
        for f in [Path(__file__),D/"check_windows.py",D/"psd.cjs",D/'README.md']:z.write(f,f.name)
        for row in manifest.values():
            p=ROOT/(row['project']+'.pixel')
            for f in [p/'project.json']+[p/l['file'] for l in json.loads((p/'project.json').read_text(encoding='utf8'))['layers']]:
                z.write(f,'pixel-projects/'+f.relative_to(ROOT).as_posix())
if __name__=='__main__':main()



