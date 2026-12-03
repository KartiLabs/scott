"""karti-hw: MCP tools that let the Karti design agent check and export KiCad designs.

Every tool takes `repo`, the path to a product repo (e.g. ~/Documents/personal-repos/sage). Tools read the
design and write only to <repo>/out/ (gitignored). Design edits happen as ordinary file changes on a branch.
"""
from __future__ import annotations

import csv
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import fusion, kicad
from .project import ProjectError, load

server = MCPServer(
    name="karti-hw",
    version="0.3.0",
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


@server.tool(annotations=READ_ONLY)
def lint_schematic(
    repo: str,
    checks: list[Literal["overlap", "polarity", "wrong_block", "rotation", "frame_coverage", "signal_flow",
                         "sheet_connections", "missing_value", "missing_rating", "rating_margin"]] | None = None,
    limit: int = 25,
) -> dict:
    """Measure the bench-readability defects ERC cannot see, across every sheet.

    Overlap, as ONE count with `overlap_by_class`, over every class: symbol/symbol, symbol/text,
    text/text, wire/symbol, wire/text, wire/wire, border/content, border/border, pin/pin, content/frame
    (power symbols included). Symbols: diodes that don't read left-to-right (cathode-up in a shunt),
    two-pin parts rotated against their run. Composition: parts in a block whose circuit they don't serve,
    blocks covering outside 55-80 % of the frame, a block drawn before the block that feeds it, nets that
    leave a sheet but are missing from its SHEET CONNECTIONS table. Values: C/L/R/F with no visible value,
    C/L/F with no visible rating, capacitors rated below 1.5x the voltage across them (rail voltages from
    net names, or `rails:` in karti.yml). Returns counts, up to `limit` items per check, and `not_measured`
    with reasons. Run before and after a schematic change; put the counts in the PR beside ERC.
    """
    from . import schlint

    p = load(repo)
    if not p.schematic:
        raise ProjectError("This repo has no schematic")
    r = schlint.lint(p.schematic, checks)
    r["items"] = {k: v[:limit] for k, v in r["items"].items()}
    return r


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


# ---------------- Fusion (via the KartiFusion add-in) ----------------

@server.tool(annotations=READ_ONLY)
def fusion_status() -> dict:
    """Check the Fusion connection: Fusion version, signed-in user, active document, and open documents."""
    return {**fusion.call("/ping"), "documents": fusion.call("/documents")}


@server.tool(annotations=READ_ONLY)
def fusion_parameters() -> dict:
    """List the user parameters (name, expression, unit, comment) of the active Fusion design."""
    return fusion.call("/parameters")


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False))
def fusion_set_parameters(values: dict[str, str]) -> dict:
    """Set user parameters in the active design, e.g. {"wall": "2 mm", "pcb_clearance": "0.5 mm"}.

    Fusion recomputes the model. Changes are not saved to the cloud until Ty (or fusion_run) saves the document.
    """
    return fusion.call("/set_parameters", {"values": values})


@server.tool(annotations=WRITES_OUT)
def fusion_export(
    repo: str,
    formats: list[Literal["step", "3mf", "stl", "f3d"]] | None = None,
    name: str = "",
    subdir: str = "mechanical/export",
) -> dict:
    """Export the active Fusion design into a product repo (default <repo>/mechanical/export/).

    STEP is the interchange/CNC/molding format, 3MF is the 3D-print format, F3D is the native archive.
    """
    p = load(repo, need_kicad=False)
    target = (p.root / subdir).resolve()
    if not target.is_relative_to(p.root):
        raise ProjectError("subdir must stay inside the repo")
    return fusion.call("/export", {"dir": str(target), "formats": formats or ["step", "3mf"], "name": name or p.manifest.get("codename", "")})


@server.tool(annotations=WRITES_OUT)
def fusion_screenshot(path: str, width: int = 1600, height: int = 1000, view: Literal["iso", "current"] = "iso") -> dict:
    """Save an image of the Fusion viewport to an absolute path (PNG), e.g. to review the model or for a PR."""
    return fusion.call("/screenshot", {"path": path, "width": width, "height": height, "view": view})


@server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False))
def fusion_run(code: str) -> dict:
    """Run Python inside Fusion with `adsk`, `app`, `ui`, `design`, `root` in scope; set `result` to return data.

    This is the general-purpose way to build or modify geometry (sketches, features, components, joints,
    drawings). Prefer parameter changes for routine edits. Keep scripts small and idempotent; print() output
    is returned. Fusion's undo history records every change.
    """
    return fusion.call("/run", {"code": code})


def main() -> None:
    server.run("stdio")
