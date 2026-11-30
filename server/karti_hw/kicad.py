"""Thin, testable wrappers around kicad-cli."""
from __future__ import annotations

import collections
import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

MAC_APP_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"


class KicadError(ToolError):
    pass


def find_cli() -> str:
    """kicad-cli from $KICAD_CLI, PATH, or the default macOS app bundle."""
    for candidate in (os.environ.get("KICAD_CLI"), shutil.which("kicad-cli"), MAC_APP_CLI):
        if candidate and Path(candidate).exists():
            return candidate
    raise KicadError("kicad-cli not found. Install KiCad 10 or set KICAD_CLI.")


def run(args: list[str], timeout: int = 600) -> str:
    cli = find_cli()
    proc = subprocess.run([cli, *args], capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise KicadError(f"kicad-cli {' '.join(args[:3])} failed ({proc.returncode}): {proc.stderr.strip() or proc.stdout.strip()}")
    return proc.stdout


def version() -> str:
    return run(["version"]).strip()


@dataclass
class Item:
    severity: str
    type: str
    description: str
    where: list[str]

    def as_dict(self) -> dict:
        return {"severity": self.severity, "type": self.type, "description": self.description, "where": self.where}


def _items(raw: list[dict], sheet: str | None = None) -> list[Item]:
    out = []
    for v in raw:
        where = []
        for it in v.get("items", []):
            desc = it.get("description", "")
            pos = it.get("pos") or {}
            loc = f"{desc}" + (f" @ ({pos.get('x', 0):.2f}, {pos.get('y', 0):.2f})" if pos else "")
            where.append(f"{sheet}: {loc}" if sheet and sheet != "/" else loc)
        out.append(Item(v.get("severity", ""), v.get("type", ""), v.get("description", ""), where))
    return out


def erc(schematic: Path, out_dir: Path) -> list[Item]:
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "erc.json"
    run(["sch", "erc", "--format", "json", "--severity-all", "-o", str(report), str(schematic)])
    data = json.loads(report.read_text())
    items: list[Item] = []
    for sheet in data.get("sheets", []):
        items += _items(sheet.get("violations", []), sheet.get("path"))
    return items


def drc(board: Path, out_dir: Path, parity: bool = True) -> dict[str, list[Item]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "drc.json"
    args = ["pcb", "drc", "--format", "json", "--severity-all", "-o", str(report)]
    if parity:
        args.append("--schematic-parity")
    run([*args, str(board)])
    data = json.loads(report.read_text())
    return {k: _items(data.get(k, [])) for k in ("violations", "unconnected_items", "schematic_parity")}


def summarize(items: list[Item]) -> list[dict]:
    c = collections.Counter((i.severity, i.type) for i in items)
    return [{"severity": s, "type": t, "count": n} for (s, t), n in c.most_common()]


def select(items: list[Item], severity: str | None, types: list[str] | None, limit: int, offset: int = 0) -> list[dict]:
    chosen = [i for i in items if (not severity or i.severity == severity) and (not types or i.type in types)]
    return [i.as_dict() for i in chosen[offset:offset + limit]]


def export_pdf(schematic: Path, out: Path) -> Path:
    run(["sch", "export", "pdf", "-o", str(out), str(schematic)])
    return out


def export_bom(schematic: Path, out: Path, fields: str, group: bool = True) -> Path:
    args = ["sch", "export", "bom", "-o", str(out), "--fields", fields]
    if group:
        args += ["--group-by", "Value,Footprint"]
    run([*args, str(schematic)])
    return out


def export_netlist(schematic: Path, out: Path) -> Path:
    run(["sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(schematic)])
    return out


def render(board: Path, out: Path, side: str = "top", width: int = 1600, height: int = 1000) -> Path:
    run(["pcb", "render", "--side", side, "--width", str(width), "--height", str(height), "--quality", "basic", "-o", str(out), str(board)])
    return out
