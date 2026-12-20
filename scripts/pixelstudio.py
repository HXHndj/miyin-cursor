"""Standalone local .pixel project format SDK. Bottom layer first; all coordinates in logical pixels."""
from pathlib import Path
import base64, hashlib, io, json, re, secrets, zipfile
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1] / "pixel-projects"


def png(im):
    f = io.BytesIO()
    im.save(f, "PNG")
    return f.getvalue()


def encode(im):
    return "data:image/png;base64," + base64.b64encode(png(im)).decode()


def decode(src, size):
    data = base64.b64decode(src.split(",", 1)[1], validate=True)
    with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
        if im.size != (size, size):
            raise ValueError("图层尺寸不匹配")
        return im.convert("RGBA")


class Brush:
    def __init__(self, layer, size):
        self.layer = layer
        self.im = decode(layer["src"], size)
        self.draw = ImageDraw.Draw(self.im)

    def __enter__(self):
        return self

    def __exit__(self, t, *args):
        if not t:
            self.layer["src"] = encode(self.im)

    def pixel(self, x, y, c):
        self.draw.point((x, y), c)

    def line(self, points, c, width=1):
        self.draw.line(points, c, width)

    def polygon(self, points, c):
        self.draw.polygon(points, c)

    def stamp(self, rows, palette, x=0, y=0):
        for j, row in enumerate(rows):
            for i, key in enumerate(row):
                if palette[key]:
                    self.pixel(x + i, y + j, palette[key])


class Project:
    def __init__(self, name, size=128, root=ROOT):
        if not re.fullmatch(r"[\w-]{1,48}", name) or size not in (64, 128, 256):
            raise ValueError("工程名仅限文字、数字、下划线或短横线，网格须为 64、128 或 256")
        self.path = Path(root) / (name + ".pixel")
        self.data = dict(name=name, size=size, layers=[], palette=[], revision="")

    @classmethod
    def open(cls, name, root=ROOT):
        p = cls(name, root=root)
        raw = (p.path / "project.json").read_bytes()
        p.data = json.loads(raw)
        h = hashlib.sha256(raw)
        for l in p.data["layers"]:
            f = l.pop("file")
            if not re.fullmatch(r"layers/[a-f0-9]+\.png", f):
                raise ValueError("图层路径错误")
            b = (p.path / f).read_bytes()
            h.update(b)
            l["src"] = "data:image/png;base64," + base64.b64encode(b).decode()
        p.data["revision"] = h.hexdigest()
        return p

    def add(self, name, **kwargs):
        layer = dict(
            id=secrets.token_hex(6),
            name=name,
            locked=False,
            visible=True,
            opacity=1,
            ref=False,
            group="",
            src=encode(Image.new("RGBA", (self.data["size"],) * 2)),
        )
        layer.update(kwargs)
        self.data["layers"].append(layer)
        return layer

    def edit(self, name):
        l = next(l for l in self.data["layers"] if l["id"] == name or l["name"] == name)
        if l["locked"]:
            raise PermissionError("图层已锁定")
        return Brush(l, self.data["size"])

    def render(self, width=2048):
        n = self.data["size"]
        out = Image.new("RGBA", (n, n))
        for l in self.data["layers"]:
            if not l["visible"] or l["ref"]:
                continue
            im = decode(l["src"], n)
            im.putalpha(im.getchannel("A").point(lambda v: round(v * l["opacity"])))
            out.alpha_composite(im)
        return out.resize((width, width), Image.Resampling.NEAREST)

    def save(self):
        d = self.data
        layers = d["layers"]
        if not 1 <= len(layers) <= 256 or len({l["id"] for l in layers}) != len(layers):
            raise ValueError("图层为空、重复或超过 256 层")
        self.path.mkdir(parents=True, exist_ok=True)
        (self.path / "layers").mkdir(exist_ok=True)
        target = self.path / "project.json"
        lock = self.path / ".saving"
        lock.touch(exist_ok=False)
        try:
            old = Project.open(d["name"], self.path.parent).data if target.exists() else None
            if (old["revision"] if old else "") != d["revision"]:
                raise ValueError("磁盘版本已变化，请先另存或重新打开")
            if old:
                for a in old["layers"]:
                    if not a["locked"] and not a.get("protect"):
                        continue
                    b = next((b for b in layers if b["id"] == a["id"]), None)
                    if not b:
                        raise ValueError("请先解除保护并保存")
                    if b["src"] != a["src"]:
                        before, after = [decode(item["src"], d["size"]) for item in (a, b)]
                        if not a["locked"]:
                            x, y, w, h = json.loads(a["protect"])
                            before, after = [im.crop((x, y, x + w, y + h)) for im in (before, after)]
                        if before.tobytes() != after.tobytes():
                            raise ValueError("受保护的像素发生修改，请先解除保护并保存")
            meta = dict(name=d["name"], size=d["size"], palette=d["palette"], layers=[], hotspot=d.get("hotspot"))
            for layer in layers:
                l = layer.copy()
                if not 0 <= l["opacity"] <= 1:
                    raise ValueError("透明度错误")
                b = png(decode(l.pop("src"), d["size"]))
                l["file"] = "layers/" + hashlib.sha256(l["id"].encode() + b).hexdigest() + ".png"
                f = self.path / l["file"]
                if not f.exists() or f.read_bytes() != b:
                    f.write_bytes(b)
                meta["layers"].append(l)
            if old:
                hist = self.path / "history"
                hist.mkdir(exist_ok=True)
                with zipfile.ZipFile(hist / (old["revision"] + ".zip"), "w") as z:
                    z.write(target, "project.json")
                    for f in {a["file"] for a in json.loads(target.read_bytes())["layers"]}:
                        z.write(self.path / f, f)
                for f in sorted(hist.glob("*.zip"), key=lambda f: f.stat().st_mtime)[:-20]:
                    f.unlink()
            tmp = target.with_suffix(".tmp")
            tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf8")
            tmp.replace(target)
            self.data = Project.open(d["name"], self.path.parent).data
        finally:
            lock.unlink()
