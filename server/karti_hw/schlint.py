"""Schematic lint: the readability defects ERC cannot see, measured from the .kicad_sch files.

Each check exists because a reviewer found the defect by eye and no tool counted it. The source is
the calibration lessons in KartiLabs/scott-training (calibration/lessons.md).

  text_on_body       a visible designator or value drawn across a symbol body          (karti-schematic rule 6)
  polarity           a diode or LED whose direction does not read left-to-right,
                     top-to-bottom in a series path, or cathode-up in a shunt to ground (L-002)
  power_collisions   a power or PWR_FLAG symbol drawn into a wire, a block border,
                     another symbol, or text                                           (L-001)
  wrong_block        a part inside a titled block that shares no signal net with
                     anything else in that block                                       (L-003)
  rotation           a two-pin part drawn vertical in a horizontal run, or the reverse (L-004)
  missing_value      C, L, R, F with no value, or a hidden one                         (L-005)
  missing_rating     C without a voltage rating; L or F without a current rating       (L-005)

What it does NOT measure is listed in NOT_MEASURED and returned on every run. A check that is not
run is not a pass.

Geometry is approximate where KiCad's own renderer would be exact: text extents are estimated
(KiCad's schematic font runs ~0.94 x size per character) and bodies are the bounding box of the
library graphics. Approximations are biased toward reporting, not hiding.

CLI:  python -m karti_hw.schlint path/to/root.kicad_sch [--json] [--limit N]
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import kicad
from .sexpr import child, children, head, parse

CHECKS = ("text_on_body", "polarity", "power_collisions", "wrong_block", "rotation",
          "missing_value", "missing_rating")

NOT_MEASURED = {
    "text_on_text": "text against text (labels, values, notes) - partly covered by text_on_body only",
    "label_on_wire": "net labels printed along a wire they do not terminate",
    "frame_coverage": "share of the frame covered by blocks (55-80 % target)",
    "signal_flow": "block order against signal order",
    "sheet_connections": "cross-sheet nets missing from the SHEET CONNECTIONS table",
}

CHAR_W = 0.94            # mm per character per mm of font size (KiCad schematic font, measured on Sage)
BODY_INSET = 0.25        # a pin reaches the body edge; don't count text that only touches the outline
STRIP_TITLES = re.compile(r"TEST\s*POINT|PWR_FLAG|FLAG|CONNECTION|NOTE|JUMPER|STRIP|LEGEND|REVISION", re.I)
GROUND = re.compile(r"^(A|D|P|S|E)?GND|^VSS|^0V$|^VN(EG)?\b|^GND", re.I)
TWO_PIN = re.compile(r"^(R|C|L|D|F|FB|LED)\d")
VOLT = re.compile(r"\d\s*V\b|\dV\d|\d\s*kV\b", re.I)
AMP = re.compile(r"\d\s*m?A\b", re.I)
RATING_FIELD = re.compile(r"volt|rating|current|^I_?(max|sat|rated)", re.I)


# ---------------------------------------------------------------- geometry

@dataclass
class Box:
    x0: float
    y0: float
    x1: float
    y1: float

    @staticmethod
    def of(points):
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        return Box(min(xs), min(ys), max(xs), max(ys))

    def inset(self, d):
        return Box(self.x0 + d, self.y0 + d, self.x1 - d, self.y1 - d)

    def hits(self, o: "Box") -> bool:
        return self.x0 < o.x1 and o.x0 < self.x1 and self.y0 < o.y1 and o.y0 < self.y1

    def contains(self, x, y) -> bool:
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1

    @property
    def area(self):
        return max(0.0, self.x1 - self.x0) * max(0.0, self.y1 - self.y0)

    @property
    def valid(self):
        return self.x1 > self.x0 and self.y1 > self.y0


def seg_hits_box(a, b, box: Box) -> bool:
    """Axis-aligned or not: does segment a-b pass through the box interior?"""
    (x0, y0), (x1, y1) = a, b
    t0, t1, dx, dy = 0.0, 1.0, x1 - x0, y1 - y0
    for p, q in ((-dx, x0 - box.x0), (dx, box.x1 - x0), (-dy, y0 - box.y0), (dy, box.y1 - y0)):
        if abs(p) < 1e-9:
            if q <= 0:
                return False
        else:
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 >= t1:
                return False
    return True


def xform(px, py, X, Y, A, mirror):
    """Library coordinates (Y up) to sheet coordinates (Y down).

    Convention measured on real sheets: rotate by -A, then mirror. 189 of 217 pins on Sage's imported
    sheet land on a wire end this way; the other conventions land fewer.
    """
    x, y = px, -py
    a = math.radians(-A)
    rx, ry = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
    if mirror == "x":
        ry = -ry
    elif mirror == "y":
        rx = -rx
    return X + rx, Y + ry


def _f(node, i, default=0.0):
    try:
        return float(node[i])
    except (IndexError, TypeError, ValueError):
        return default


def text_box(txt: str, x, y, angle, size, justify=()) -> Box:
    w, h = max(len(txt), 1) * size * CHAR_W, size
    vertical = round(angle) % 180 == 90
    if vertical:
        w, h = h, w
    if "left" in justify:
        bx0 = x if not vertical else x - w / 2
    elif "right" in justify:
        bx0 = x - w if not vertical else x - w / 2
    else:
        bx0 = x - w / 2
    if "bottom" in justify and not vertical:
        by0 = y - h
    elif "top" in justify and not vertical:
        by0 = y
    else:
        by0 = y - h / 2
    return Box(bx0, by0, bx0 + w, by0 + h)


# ---------------------------------------------------------------- sheet model

@dataclass
class Pin:
    number: str
    name: str
    x: float
    y: float
    net: str = ""


@dataclass
class Sym:
    ref: str
    value: str
    lib_id: str
    x: float
    y: float
    angle: float
    mirror: str | None
    power: bool
    body: Box | None
    pins: list[Pin]
    texts: list[tuple[str, str, Box]]          # (field, text, box) for every visible field
    fields: dict[str, str]
    value_hidden: bool
    sheet: str = ""


@dataclass
class Sheet:
    name: str
    path: Path
    symbols: list[Sym] = field(default_factory=list)
    wires: list[tuple[tuple, tuple]] = field(default_factory=list)
    rects: list[Box] = field(default_factory=list)
    texts: list[tuple[str, Box, float, float]] = field(default_factory=list)   # free text: (text, box, x, y)
    labels: list[tuple[str, Box]] = field(default_factory=list)


def _lib_parts(libsym, unit: int):
    """The library sub-symbols that are drawn for this unit (shared unit 0 plus the unit itself)."""
    out = [libsym]
    for sub in children(libsym, "symbol"):
        m = re.search(r"_(\d+)_(\d+)$", sub[1])
        if not m or int(m.group(1)) in (0, unit):
            out.append(sub)
    return out


def _graphic_points(node):
    pts = []
    for g in node[1:]:
        h = head(g)
        if h == "rectangle":
            pts += [(_f(child(g, "start"), 1), _f(child(g, "start"), 2)), (_f(child(g, "end"), 1), _f(child(g, "end"), 2))]
        elif h in ("polyline", "bezier"):
            pts += [(_f(xy, 1), _f(xy, 2)) for xy in children(child(g, "pts") or [], "xy")]
        elif h == "circle":
            c, r = child(g, "center"), _f(child(g, "radius"), 1)
            pts += [(_f(c, 1) - r, _f(c, 2) - r), (_f(c, 1) + r, _f(c, 2) + r)]
        elif h == "arc":
            pts += [(_f(child(g, k), 1), _f(child(g, k), 2)) for k in ("start", "mid", "end") if child(g, k)]
    return pts


def _effects(node):
    own_hide = any(head(c) == "hide" and (len(c) < 2 or c[1] == "yes") for c in node[1:] if isinstance(c, list))
    eff = child(node, "effects") or []
    font = child(eff, "font") or []
    size = _f(child(font, "size"), 1, 1.27)
    just = tuple(child(eff, "justify")[1:]) if child(eff, "justify") else ()
    hidden = ("hide" in eff) or any(head(c) == "hide" and (len(c) < 2 or c[1] == "yes") for c in eff[1:] if isinstance(c, list))
    return size, just, hidden or own_hide


def _field_justify(just, angle, mirror):
    """KiCad keeps field text upright: on a symbol turned 180 degrees (or mirrored about Y) a field's
    left/right justification is drawn flipped. Missing this put Sage's capacitor designators across
    their own plates while every estimate said they were clear."""
    flip_h = (round(angle) % 360 == 180) != (mirror == "y")
    flip_v = (round(angle) % 360 == 180) != (mirror == "x")
    swap = {"left": "right", "right": "left"} if flip_h else {}
    swap.update({"top": "bottom", "bottom": "top"} if flip_v else {})
    return tuple(swap.get(j, j) for j in just)


def load_sheet(path: Path, name: str) -> Sheet:
    tree = parse(path.read_text())
    sh = Sheet(name=name, path=path)
    libs = {c[1]: c for c in children(child(tree, "lib_symbols") or ["lib_symbols"], "symbol")}

    for s in children(tree, "symbol"):
        lid = child(s, "lib_id")
        if not lid:
            continue
        lib = libs.get(lid[1])
        at = child(s, "at")
        X, Y, A = _f(at, 1), _f(at, 2), _f(at, 3)
        mir = child(s, "mirror")
        mirror = mir[1] if mir else None
        unit = int(_f(child(s, "unit"), 1, 1))
        power = bool(lib and child(lib, "power") is not None) or lid[1].startswith("power:")
        pins, pts = [], []
        if lib:
            for part in _lib_parts(lib, unit):
                for p in children(part, "pin"):
                    pat = child(p, "at")
                    x, y = xform(_f(pat, 1), _f(pat, 2), X, Y, A, mirror)
                    nm, nu = child(p, "name"), child(p, "number")
                    pins.append(Pin(nu[1] if nu else "", nm[1] if nm else "", round(x, 3), round(y, 3)))
                pts += [xform(px, py, X, Y, A, mirror) for px, py in _graphic_points(part)]
        body = Box.of(pts) if pts else None
        fields, texts, value_hidden = {}, [], False
        for prop in children(s, "property"):
            key, val = prop[1], prop[2] if len(prop) > 2 else ""
            fields[key] = val
            size, just, hidden = _effects(prop)
            if key == "Value":
                value_hidden = hidden
            if key not in ("Footprint", "Datasheet", "Description") and not hidden and val and val != "~":
                pat = child(prop, "at")
                texts.append((key, val, text_box(val, _f(pat, 1), _f(pat, 2), _f(pat, 3), size,
                                                 _field_justify(just, A, mirror))))
        sh.symbols.append(Sym(fields.get("Reference", "?"), fields.get("Value", ""), lid[1], X, Y, A, mirror,
                              power, body, pins, texts, fields, value_hidden, name))

    for w in children(tree, "wire"):
        xy = children(child(w, "pts") or [], "xy")
        if len(xy) == 2:
            sh.wires.append(((_f(xy[0], 1), _f(xy[0], 2)), (_f(xy[1], 1), _f(xy[1], 2))))
    for r in children(tree, "rectangle"):
        b = Box.of([(_f(child(r, "start"), 1), _f(child(r, "start"), 2)), (_f(child(r, "end"), 1), _f(child(r, "end"), 2))])
        if b.valid:
            sh.rects.append(b)
    for t in children(tree, "text"):
        at = child(t, "at")
        size, just, hidden = _effects(t)
        if not hidden:
            sh.texts.append((t[1], text_box(t[1], _f(at, 1), _f(at, 2), _f(at, 3), size, just), _f(at, 1), _f(at, 2)))
    for kind in ("label", "global_label", "hierarchical_label"):
        for lab in children(tree, kind):
            at = child(lab, "at")
            size, just, _ = _effects(lab)
            sh.labels.append((lab[1], text_box(lab[1], _f(at, 1), _f(at, 2), _f(at, 3), size, just)))
    return sh


def load_design(root: Path) -> list[Sheet]:
    """The root sheet and every sub-sheet it references (recursively), each once."""
    seen, out = set(), []

    def visit(path: Path, name: str):
        key = path.resolve()
        if key in seen or not path.exists():
            return
        seen.add(key)
        out.append(load_sheet(path, name))
        for sub in children(parse(path.read_text()), "sheet"):
            props = {p[1]: p[2] for p in children(sub, "property") if len(p) > 2}
            f = props.get("Sheetfile") or props.get("Sheet file")
            if f:
                visit(path.parent / f, props.get("Sheetname") or props.get("Sheet name") or Path(f).stem)

    visit(root, root.stem)
    return out


def attach_nets(root: Path, sheets: list[Sheet]) -> bool:
    """Fill Pin.net from KiCad's own netlist, so connectivity is KiCad's, not a re-derivation."""
    try:
        cli = kicad.find_cli()
    except Exception:
        return False
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "n.net"
        proc = subprocess.run([cli, "sch", "export", "netlist", "--format", "kicadsexpr", "-o", str(out), str(root)],
                              capture_output=True, text=True, timeout=300)
        if proc.returncode != 0 or not out.exists():
            return False
        tree = parse(out.read_text())
    pin_net = {}
    for net in children(child(tree, "nets") or ["nets"], "net"):
        name = child(net, "name")[1].rsplit("/", 1)[-1]
        for node in children(net, "node"):
            pin_net[(child(node, "ref")[1], child(node, "pin")[1])] = name
    for sh in sheets:
        for s in sh.symbols:
            for p in s.pins:
                p.net = pin_net.get((s.ref, p.number), "")
    return True


# ---------------------------------------------------------------- checks

def _item(check, sh, ref, detail, x=None, y=None):
    d = {"check": check, "sheet": sh.name, "ref": ref, "detail": detail}
    if x is not None:
        d["at"] = [round(x, 2), round(y, 2)]
    return d


def check_text_on_body(sh: Sheet):
    out = []
    # No inset: on a capacitor the body IS two plate lines 1.5 mm apart, so the outline is the graphic,
    # and text crossing it is exactly the defect.
    bodies = [(s, s.body) for s in sh.symbols if s.body and not s.power and s.body.valid]
    for s in sh.symbols:
        if s.power:
            continue
        for fld, txt, tb in s.texts:
            for o, ob in bodies:
                if tb.hits(ob):
                    whose = "its own" if o is s else f"{o.ref}'s"
                    out.append(_item("text_on_body", sh, s.ref, f"{fld} '{txt}' printed across {whose} body", tb.x0, tb.y0))
    return out


def _is_rail(net: str, rails: set[str]) -> bool:
    return bool(net) and (net in rails or bool(GROUND.match(net)))


def _signal(net: str, rails: set[str]) -> bool:
    return bool(net) and not net.startswith("unconnected-") and not _is_rail(net, rails)


def check_polarity(sh: Sheet, rails: set[str]):
    out = []
    for s in sh.symbols:
        if s.power:
            continue
        names = {p.name.upper(): p for p in s.pins}
        if "A" not in names or "K" not in names or len(s.pins) > 3:
            continue
        a, k = names["A"], names["K"]
        dx, dy = k.x - a.x, k.y - a.y
        horizontal = abs(dx) >= abs(dy)
        if horizontal:
            if dx < 0:
                out.append(_item("polarity", sh, s.ref, "drawn right-to-left: anode on the right", s.x, s.y))
            continue
        shunt = _is_rail(a.net, rails) and bool(GROUND.match(a.net or "")) or (k.net in rails and not GROUND.match(k.net or ""))
        if shunt and dy > 0:
            out.append(_item("polarity", sh, s.ref, f"shunt diode drawn cathode-down (A={a.net or '?'}, K={k.net or '?'}): cathode goes up, toward the rail", s.x, s.y))
        elif not shunt and dy < 0:
            out.append(_item("polarity", sh, s.ref, f"series diode drawn bottom-to-top (A={a.net or '?'}, K={k.net or '?'})", s.x, s.y))
    return out


def check_power_collisions(sh: Sheet):
    out = []
    borders = sh.rects
    others = [s for s in sh.symbols if s.body and not s.power]
    for p in sh.symbols:
        if not p.power or not p.body:
            continue
        own_pin = {(round(q.x, 2), round(q.y, 2)) for q in p.pins}
        box = p.body
        for _, txt, tb in p.texts:
            box = Box(min(box.x0, tb.x0), min(box.y0, tb.y0), max(box.x1, tb.x1), max(box.y1, tb.y1))
        inner = box.inset(0.2)
        if not inner.valid:
            continue
        hits = []
        for a, b in sh.wires:
            if (round(a[0], 2), round(a[1], 2)) in own_pin or (round(b[0], 2), round(b[1], 2)) in own_pin:
                continue
            if seg_hits_box(a, b, inner):
                hits.append("a wire")
                break
        for r in borders:
            edges = (((r.x0, r.y0), (r.x1, r.y0)), ((r.x1, r.y0), (r.x1, r.y1)),
                     ((r.x1, r.y1), (r.x0, r.y1)), ((r.x0, r.y1), (r.x0, r.y0)))
            if any(seg_hits_box(a, b, inner) for a, b in edges):
                hits.append("a block border")
                break
        for o in others:
            if o.body.inset(BODY_INSET).valid and inner.hits(o.body.inset(BODY_INSET)):
                hits.append(f"{o.ref}'s body")
                break
        for txt, tb, *_ in sh.texts:
            if inner.hits(tb):
                hits.append(f"note text '{txt[:24]}'")
                break
        if hits:
            out.append(_item("power_collisions", sh, p.ref, f"{p.value} symbol drawn into " + ", ".join(hits), p.x, p.y))
    return out


def blocks_of(sh: Sheet):
    """Titled blocks: rectangles big enough to hold a circuit, titled by the text just above or at their top edge."""
    blocks = []
    for r in sh.rects:
        if r.area < 150 or (r.y1 - r.y0) < 8 or (r.x1 - r.x0) < 8:   # title bars and pin-sized boxes
            continue
        title, best = "", 1e9
        for txt, tb, x, y in sh.texts:
            if r.x0 - 1 <= x <= r.x1 and r.y0 - 8 <= y <= r.y0 + 7:
                d = abs(y - r.y0) + abs(x - r.x0) * 0.1
                if d < best:
                    title, best = txt, d
        blocks.append((r, title.strip()))
    return blocks


def check_wrong_block(sh: Sheet, rails: set[str]):
    out = []
    blocks = blocks_of(sh)
    if not blocks:
        return out
    members: dict[int, list[Sym]] = {}
    for s in sh.symbols:
        if s.power:
            continue
        inside = [(i, r.area) for i, (r, _) in enumerate(blocks) if r.contains(s.x, s.y)]
        if inside:
            members.setdefault(min(inside, key=lambda t: t[1])[0], []).append(s)
    for i, parts in members.items():
        rect, title = blocks[i]
        if STRIP_TITLES.search(title) or len(parts) < 2:
            continue
        owner = max(parts, key=lambda o: len(o.pins))
        for s in parts:
            if s is owner or s.ref.upper().startswith(("TP", "MH", "H", "FID", "LOGO", "#")):
                continue
            mine = {p.net for p in s.pins if _signal(p.net, rails)}
            if not mine:
                continue
            theirs = {p.net for o in parts if o is not s for p in o.pins if _signal(p.net, rails)}
            if not mine & theirs:
                out.append(_item("wrong_block", sh, s.ref,
                                 f"in block '{title or '?'}' but shares no signal net with it (its nets: {', '.join(sorted(mine))})",
                                 s.x, s.y))
    return out


def check_rotation(sh: Sheet):
    out = []
    for s in sh.symbols:
        if s.power or len(s.pins) != 2 or not TWO_PIN.match(s.ref):
            continue
        a, b = s.pins
        vertical = abs(a.x - b.x) < abs(a.y - b.y)
        dirs = []
        for p in (a, b):
            leaving = []
            for (x0, y0), (x1, y1) in sh.wires:
                for (ex, ey), (ox, oy) in (((x0, y0), (x1, y1)), ((x1, y1), (x0, y0))):
                    if abs(ex - p.x) < 0.01 and abs(ey - p.y) < 0.01:
                        leaving.append("h" if abs(oy - ey) < 0.01 else "v" if abs(ox - ex) < 0.01 else "d")
            dirs.append(leaving)
        if not all(dirs):
            continue
        flat = {d for ds in dirs for d in ds}
        if vertical and flat == {"h"}:
            out.append(_item("rotation", sh, s.ref, "drawn vertical, but both pins leave horizontally: rotate it into the run", s.x, s.y))
        elif not vertical and flat == {"v"}:
            out.append(_item("rotation", sh, s.ref, "drawn horizontal, but both pins leave vertically: rotate it into the run", s.x, s.y))
    return out


def check_values(sh: Sheet):
    """Judged on what is VISIBLE on the drawing. A rating kept in a hidden field is no help at the bench:
    Sage's imported C2 carried CAPACITANCE and VOLTAGE RATING fields, both hidden, and read as no value."""
    missing_v, missing_r = [], []
    for s in sh.symbols:
        if s.power or not re.match(r"^(C|L|R|F)\d", s.ref):
            continue
        shown = {k: t for k, t, _ in s.texts if k != "Reference"}
        if not shown:
            missing_v.append(_item("missing_value", sh, s.ref, "no value visible on the drawing", s.x, s.y))
            continue
        kind = s.ref[0]
        if kind == "R":
            continue
        rated = any((RATING_FIELD.search(k) or VOLT.search(t) or AMP.search(t)) for k, t in shown.items())
        if kind == "C" and not any(RATING_FIELD.search(k) or VOLT.search(t) for k, t in shown.items()):
            missing_r.append(_item("missing_rating", sh, s.ref, f"'{s.value}' shows no voltage rating", s.x, s.y))
        elif kind in "LF" and not rated:
            missing_r.append(_item("missing_rating", sh, s.ref, f"'{s.value}' shows no current rating", s.x, s.y))
    return missing_v, missing_r


# ---------------------------------------------------------------- entry points

def lint(root: str | Path, checks: list[str] | None = None, nets: bool = True) -> dict:
    root = Path(root)
    sheets = load_design(root)
    have_nets = attach_nets(root, sheets) if nets else False
    rails = {s.value for sh in sheets for s in sh.symbols if s.power and s.value and s.value != "PWR_FLAG"}
    want = set(checks or CHECKS)
    items: dict[str, list] = {c: [] for c in CHECKS if c in want}
    for sh in sheets:
        if "text_on_body" in want:
            items["text_on_body"] += check_text_on_body(sh)
        if "polarity" in want:
            items["polarity"] += check_polarity(sh, rails)
        if "power_collisions" in want:
            items["power_collisions"] += check_power_collisions(sh)
        if "wrong_block" in want and have_nets:
            items["wrong_block"] += check_wrong_block(sh, rails)
        if "rotation" in want:
            items["rotation"] += check_rotation(sh)
        if want & {"missing_value", "missing_rating"}:
            mv, mr = check_values(sh)
            if "missing_value" in want:
                items["missing_value"] += mv
            if "missing_rating" in want:
                items["missing_rating"] += mr
    not_measured = dict(NOT_MEASURED)
    if "wrong_block" in want and not have_nets:
        not_measured["wrong_block"] = "needs kicad-cli to export the netlist; it was not available"
    return {
        "sheets": [sh.name for sh in sheets],
        "symbols": sum(1 for sh in sheets for s in sh.symbols if not s.power),
        "counts": {k: len(v) for k, v in items.items()},
        "items": items,
        "not_measured": not_measured,
    }


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in argv
    limit = 8
    if "--limit" in argv:
        limit = int(argv[argv.index("--limit") + 1])
    paths = [a for a in argv if a.endswith(".kicad_sch")]
    if not paths:
        print(__doc__.split("CLI:")[1].strip())
        return 2
    r = lint(paths[0])
    if as_json:
        print(json.dumps(r, indent=2))
        return 0
    print(f"{paths[0]}: {len(r['sheets'])} sheets, {r['symbols']} parts")
    for k, n in r["counts"].items():
        print(f"  {k:18s} {n}")
        for it in r["items"][k][:limit]:
            print(f"      {it['sheet']}: {it['ref']}  {it['detail']}")
    print("  not measured:", ", ".join(r["not_measured"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
