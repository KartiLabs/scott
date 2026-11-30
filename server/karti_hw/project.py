"""Locate a Karti Labs product repo's KiCad files from its karti.yml (or by searching hardware/)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml
from mcp.server.mcpserver.exceptions import ToolError


class ProjectError(ToolError):
    pass


@dataclass
class Project:
    root: Path
    manifest: dict
    schematic: Path | None
    board: Path | None
    kicad_project: Path | None

    @property
    def out_dir(self) -> Path:
        return self.root / "out"

    def describe(self) -> dict:
        rel = lambda p: str(p.relative_to(self.root)) if p else None
        return {
            "root": str(self.root),
            "name": self.manifest.get("name"),
            "codename": self.manifest.get("codename"),
            "phase": self.manifest.get("phase"),
            "kicad_project": rel(self.kicad_project),
            "schematic": rel(self.schematic),
            "board": rel(self.board),
            "out_dir": rel(self.out_dir),
            "manifest": self.manifest,
        }


def load(repo: str, need_kicad: bool = True) -> Project:
    root = Path(repo).expanduser().resolve()
    if not root.is_dir():
        raise ProjectError(f"Not a directory: {root}")
    manifest_path = root / "karti.yml"
    manifest = yaml.safe_load(manifest_path.read_text()) if manifest_path.exists() else {}
    hw = (manifest or {}).get("hardware") or {}

    def pick(key: str, pattern: str) -> Path | None:
        if hw.get(key):
            p = (root / hw[key]).resolve()
            if not p.is_relative_to(root):
                raise ProjectError(f"karti.yml {key} points outside the repo: {hw[key]}")
            if not p.exists():
                raise ProjectError(f"karti.yml {key} not found: {hw[key]}")
            return p
        found = sorted((root / "hardware").glob(pattern)) if (root / "hardware").is_dir() else []
        return found[0] if found else None

    proj = Project(
        root=root,
        manifest=manifest or {},
        schematic=pick("schematic", "*.kicad_sch"),
        board=pick("board", "*.kicad_pcb"),
        kicad_project=pick("project", "*.kicad_pro"),
    )
    if need_kicad and not proj.schematic and not proj.board:
        raise ProjectError(f"No KiCad schematic or board found in {root} (looked at karti.yml and hardware/)")
    return proj
