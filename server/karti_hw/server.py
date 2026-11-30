"""karti-hw: MCP tools that let the Karti design agent check and export KiCad designs.

Every tool takes `repo`, the path to a product repo (e.g. ~/Documents/personal-repos/sage). Tools read the
design and write only to <repo>/out/ (gitignored). Design edits happen as ordinary file changes on a branch.
"""
from __future__ import annotations

import csv
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import kicad
from .project import ProjectError, load

server = MCPServer(
    name="karti-hw",
    version="0.1.0",
    instructions=(
        "Hardware tools for Karti Labs product repos. Start with project_info, then run_erc / run_drc for "
        "counts by type, and page through individual items with the type filter. Outputs land in <repo>/out/."
    ),
)

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITES_OUT = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)


@server.tool(annotations=READ_ONLY)
def project_info(repo: str) -> dict:
    """Describe a product repo: karti.yml manifest, resolved KiCad files, and the installed KiCad version."""
    p = load(repo)
    return {**p.describe(), "kicad_version": kicad.version()}


@server.tool(annotations=WRITES_OUT)
def run_erc(
    repo: str,
    severity: Literal["error", "warning", "exclusion", ""] = "",
    types: list[str] | None = None,
    limit: int = 25,
    offset: int = 0,
) -> dict:
    """Run the schematic electrical rules check.

    Returns totals by (severity, type) and a page of individual items. Filter with `severity` and `types`
    (e.g. ["power_pin_not_driven"]) and page with `offset`/`limit`. The full report is saved to out/erc.json.
    """
    p = load(repo)
    if not p.schematic:
        raise ProjectError("This repo has no schematic")
    items = kicad.erc(p.schematic, p.out_dir)
    matching = [i for i in items if (not severity or i.severity == severity) and (not types or i.type in types)]
    return {
        "total": len(items),
        "by_type": kicad.summarize(items),
        "matching": len(matching),
        "items": kicad.select(items, severity or None, types, limit, offset),
        "report": str(p.out_dir / "erc.json"),
    }


@server.tool(annotations=WRITES_OUT)
def run_drc(
    repo: str,
    section: Literal["violations", "unconnected_items", "schematic_parity"] = "violations",
    severity: Literal["error", "warning", "exclusion", ""] = "",
    types: list[str] | None = None,
    limit: int = 25,
    offset: int = 0,
    schematic_parity: bool = True,
) -> dict:
    """Run the board design rules check (with schematic parity by default).

    Returns totals for every section (violations, unconnected_items, schematic_parity) and a page of items
    from the chosen `section`. The full report is saved to out/drc.json.
    """
    p = load(repo)
    if not p.board:
        raise ProjectError("This repo has no board")
    sections = kicad.drc(p.board, p.out_dir, parity=schematic_parity)
    chosen = sections[section]
    return {
        "totals": {k: len(v) for k, v in sections.items()},
        "by_type": {k: kicad.summarize(v) for k, v in sections.items()},
        "section": section,
        "items": kicad.select(chosen, severity or None, types, limit, offset),
        "report": str(p.out_dir / "drc.json"),
    }


@server.tool(annotations=WRITES_OUT)
def export_outputs(
    repo: str,
    outputs: list[Literal["pdf", "bom", "netlist", "render-top", "render-bottom"]] | None = None,
) -> dict:
    """Build review outputs into <repo>/out/: schematic PDF, grouped BOM CSV, netlist, and board renders."""
    p = load(repo)
    want = outputs or ["pdf", "bom", "render-top"]
    out = p.out_dir
    out.mkdir(parents=True, exist_ok=True)
    done, failed = {}, {}
    jobs = {
        "pdf": lambda: kicad.export_pdf(p.schematic, out / "schematic.pdf"),
        "bom": lambda: kicad.export_bom(p.schematic, out / "bom.csv", BOM_FIELDS),
        "netlist": lambda: kicad.export_netlist(p.schematic, out / "netlist.net"),
        "render-top": lambda: kicad.render(p.board, out / "render-top.png", "top"),
        "render-bottom": lambda: kicad.render(p.board, out / "render-bottom.png", "bottom"),
    }
    for name in want:
        try:
            done[name] = str(jobs[name]())
        except Exception as e:  # keep going; report per output
            failed[name] = str(e)
    return {"written": done, "failed": failed}


BOM_FIELDS = "Reference,Value,Footprint,${QUANTITY},MANUFACTURER_NAME,MANUFACTURER_PART_NUMBER,Datasheet"


@server.tool(annotations=WRITES_OUT)
def list_components(repo: str, reference_prefix: str = "", limit: int = 300) -> dict:
    """List placed parts (one row per reference): value, footprint, manufacturer and MPN fields.

    Filter by reference prefix (e.g. "U", "C", "J"). Built from an ungrouped BOM export in out/.
    """
    p = load(repo)
    path = kicad.export_bom(p.schematic, p.out_dir / "components.csv", BOM_FIELDS, group=False)
    with open(path, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("Reference", "").startswith(reference_prefix)]
    return {"count": len(rows), "components": rows[:limit]}


def main() -> None:
    server.run("stdio")
