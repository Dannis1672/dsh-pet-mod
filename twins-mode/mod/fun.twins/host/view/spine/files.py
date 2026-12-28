"""Read loose, local 3.8 exports. Paths inside a model never escape its folder."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from PySide6.QtGui import QImage, QImageReader

from . import binary, candidates


def resolve_file(root: Path, name: str) -> Path:
    win = PureWindowsPath(name)
    if not name or win.drive or win.root or ".." in win.parts or ":" in name:
        raise ValueError(f"模型引用的文件路径无效：{name}")
    path = root.joinpath(*win.parts).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"模型目录内找不到文件：{name}")
    return path


def bounded(path, limit):
    if path.stat().st_size > limit:
        raise ValueError(f"{path.name} 超出大小限制")
    return path.read_bytes()


def read_manifest(root):
    if not (root / "manifest.json").is_file():
        return {}
    data = bounded(resolve_file(root, "manifest.json"), 256_000)
    obj = json.loads(data.decode("utf-8-sig"))
    if not isinstance(obj, dict):
        raise TypeError("manifest.json 应为 JSON 对象")
    return obj


def choose(root, name, extensions):
    if name:
        if not isinstance(name, str) or not name.casefold().endswith(extensions):
            raise ValueError(f"模型文件名无效，需使用 {extensions[0]}")
        return resolve_file(root, name)
    files = candidates(root, extensions)
    if len(files) != 1:
        raise ValueError(f"目录内需要一份 {extensions[0]} 文件。存在多个文件时请用 manifest.json 指定。")
    return resolve_file(root, files[0].name)


def read_skeleton(path):
    raw = bounded(path, 32 * 1024 * 1024)
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    if raw.lstrip().startswith(b"{"):
        doc = json.loads(raw.decode("utf8"))
    else:
        doc = binary.decode(raw)
    version = str(doc.get("skeleton", {}).get("spine", ""))
    if version.split(".")[:2] != ["3", "8"]:
        raise ValueError(f"本版读取 Spine 3.8，请核对导出版本（{version or '未标明'}）")
    for k, t, limit in (("bones", list, 4096), ("slots", list, 8192), ("animations", dict, 2048)):
        if not isinstance(doc.get(k), t) or not 0 < len(doc[k]) <= limit:
            raise ValueError(f"骨骼字段缺失、为空或过大：{k}")
    return doc


@dataclass(frozen=True)
class Region:
    image: QImage
    width: int
    height: int
    original_w: int
    original_h: int
    offset_x: int
    offset_y: int
    rotation: int

    def tex(self, u, v):
        """Map a UV relative to the original, untrimmed picture into atlas pixels."""
        u = self.original_w * u - self.offset_x
        v = self.height - (self.original_h * (1 - v) - self.offset_y)
        if self.rotation == 90:
            u, v = v, self.width - u
        elif self.rotation == 180:
            u, v = self.width - u, self.height - v
        elif self.rotation == 270:
            u, v = self.height - v, u
        sw, sh = (self.height, self.width) if self.rotation % 180 else (self.width, self.height)
        return u * self.image.width() / sw, v * self.image.height() / sh

    def corners(self):
        left = self.offset_x / self.original_w
        right = left + self.width / self.original_w
        bottom = 1 - self.offset_y / self.original_h
        top = bottom - self.height / self.original_h
        return ((left, top), (right, top), (right, bottom), (left, bottom))


def _groups(text):
    # Page attributes and region attributes may both be unindented.
    for section in text.replace("\r", "").split("\n\n"):
        objects = []
        for line in section.splitlines():
            line = line.strip()
            if not line:
                continue
            if ":" not in line:
                objects.append((line, {}))
            else:
                if not objects:
                    raise ValueError("图集格式无效，请检查页面名称")
                key, value = line.split(":", 1)
                objects[-1][1][key.strip()] = value.strip()
        if objects:
            yield objects[0], objects[1:]


def _ints(s):
    return tuple(int(part) for part in s.split(","))


def read_atlas(root, path, files, pma_default=None):
    regions = {}
    total_pixels = 0
    text = bounded(path, 4_000_000).decode("utf-8-sig")
    for (name, meta), shapes in _groups(text):
        page = resolve_file(root, name)
        if page.suffix.lower() != ".png":
            raise ValueError("图集仅支持本地 PNG 贴图")
        files.add(page)
        reader = QImageReader(str(page), b"png")
        size = reader.size()
        total_pixels += size.width() * size.height()
        if not size.isValid() or max(size.width(), size.height()) > 8192 or total_pixels > 48_000_000:
            raise ValueError(f"无法读取 PNG 或贴图过大：{name}")
        img = reader.read()
        if img.isNull():
            raise ValueError(f"{name} 读取失败：{reader.errorString()}")
        pw, ph = _ints(meta.get("size", "0,0"))
        pw = pw or img.width()
        ph = ph or img.height()
        if min(pw, ph) < 1 or max(pw, ph) > 32768:
            raise ValueError("图集页面尺寸异常")
        # Atlas units can differ from actual texture dimensions.
        pma = pma_default if pma_default is not None else meta.get("pma", "false") == "true"
        fmt = QImage.Format.Format_ARGB32_Premultiplied
        if pma:
            img = img.convertToFormat(QImage.Format.Format_ARGB32)
            img.reinterpretAsFormat(fmt)
        else:
            img = img.convertToFormat(fmt)
        for key, spec in shapes:
            if "bounds" in spec:
                x, y, w, h = _ints(spec["bounds"])
            else:
                x, y = _ints(spec["xy"])
                w, h = _ints(spec["size"])
            if "offsets" in spec:
                ox, oy, ow, oh = _ints(spec["offsets"])
            else:
                ox, oy = _ints(spec.get("offset", "0,0"))
                ow, oh = _ints(spec.get("orig", f"{w},{h}"))
            raw = spec.get("rotate", "false").lower()
            angle = (90 if raw == "true" else 0 if raw == "false" else int(raw)) % 360
            rw, rh = (h, w) if angle % 180 else (w, h)
            if (
                angle % 90
                or min(x, y) < 0
                or min(w, h, ow, oh) <= 0
                or x + rw > pw
                or y + rh > ph
                or max(ow, oh) > 32768
            ):
                raise ValueError(f"图集区域越界或旋转角异常：{key}")
            sx, sy = img.width() / pw, img.height() / ph
            px, py = round(x * sx), round(y * sy)
            width, height = max(1, round((x + rw) * sx) - px), max(1, round((y + rh) * sy) - py)
            total_pixels += width * height
            if total_pixels > 80_000_000:
                raise ValueError("图集分区总尺寸过大")
            chip = img.copy(px, py, width, height)
            regions[key] = Region(chip, w, h, ow, oh, ox, oy, angle)
    if not regions:
        raise ValueError("图集内没有贴图区域")
    return regions


class Export:
    def __init__(self, directory: Path):
        self.root = directory.resolve()
        self.manifest = read_manifest(self.root)
        self.settings = self.manifest.get("spine", {})
        if not isinstance(self.settings, dict):
            raise TypeError("manifest.json 的 spine 必须是对象")
        skeleton = choose(self.root, self.settings.get("skeleton"), (".skel", ".skel.bytes", ".json"))
        atlas = choose(self.root, self.settings.get("atlas"), (".atlas", ".atlas.txt"))
        self.files = {atlas, skeleton}
        if (self.root / "manifest.json").exists():
            self.files.add(resolve_file(self.root, "manifest.json"))
        self.data = read_skeleton(skeleton)
        self.regions = read_atlas(self.root, atlas, self.files, self.settings.get("pma"))
