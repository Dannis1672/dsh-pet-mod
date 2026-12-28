"""Small global preferences and machine-local model selection are intentionally separate."""

from __future__ import annotations

import json
import math
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

OWNER = "fun.twins"
KEY = "fun_twins_options"
DEMO = "@demo"


def bounded(value, low, high, default):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return default
    return max(low, min(high, value))


@dataclass(frozen=True)
class Options:
    automatic: bool = True
    roam: bool = True
    active_games: bool = True
    launch: bool = False
    replace_pet: bool = False
    on_top: bool = True
    gravity: bool = True
    interval: int = 20
    sizes: tuple = (0.72, 0.72)
    speeds: tuple = (1.0, 1.0)
    locks: tuple = (False, False)

    @classmethod
    def read(cls, raw):
        if not isinstance(raw, dict):
            return cls()
        result = asdict(cls())
        for key, default in result.items():
            value = raw.get(key)
            if isinstance(default, bool) and type(value) is bool:
                result[key] = value
            elif key == "interval":
                result[key] = round(bounded(value, 15, 300, default))
            elif isinstance(default, tuple) and isinstance(value, (tuple, list)) and len(value) == 2:
                if key == "locks":
                    result[key] = tuple(v is True for v in value)
                else:
                    limits = (0.4, 1.6) if key == "sizes" else (0.6, 2.0)
                    result[key] = tuple(round(bounded(v, *limits, d), 2) for v, d in zip(value, default))
        return cls(**result)

    def dump(self):
        return {k: list(v) if isinstance(v, tuple) else v for k, v in asdict(self).items()}


def read_local(storage):
    if storage is None:
        return {}
    path = Path(storage.data_dir(OWNER)) / "twins-local.json"
    try:
        if path.is_file() and path.stat().st_size < 32768:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and raw.get("schema_version") == 1:
                return raw
    except (ValueError, OSError, RecursionError):
        pass
    return {}


def clear_local(storage):
    """Forget only this extension's record. A model path is never a deletion target."""
    path = Path(storage.data_dir(OWNER)) / "twins-local.json"
    path.unlink(missing_ok=True)


def write_local(storage, source, positions):
    path = Path(storage.data_dir(OWNER)) / "twins-local.json"
    payload = {"schema_version": 1, "source": source, "positions": positions}
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(payload, stream, ensure_ascii=False, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
