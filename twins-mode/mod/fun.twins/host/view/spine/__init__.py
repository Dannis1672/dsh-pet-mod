"""Locate Spine exports in a selected role directory."""

from pathlib import Path


def candidates(folder: Path, extensions: tuple[str, ...]) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(
        p
        for p in folder.iterdir()
        if p.is_file() and p.name.casefold().endswith(extensions) and p.name.casefold() != "manifest.json"
    )


def locate(folder: Path) -> Path | None:
    """Accept a flat export or a 'spine' subfolder."""
    for path in (folder / "spine", folder):
        if candidates(path, (".atlas", ".atlas.txt")) and candidates(
            path, (".skel", ".skel.bytes", ".json")
        ):
            return path
    return None
