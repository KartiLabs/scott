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
  rating_margin      C rated below 1.5x the voltage across it (2x is better for ceramics)
  text_on_text       two pieces of text printed over each other                        (rule 6)
  wire_through_text  a wire drawn through a label, designator, value or note           (rule 6)
  frame_coverage     titled blocks cover less than 55 % or more than 80 % of the frame (composition)
  signal_flow        a block drawn to the left of, or a row above, the block feeding it (rule 4)
  sheet_connections  a net that leaves the sheet but is missing from SHEET CONNECTIONS (composition)

Whatever was not checked on a run is listed in `not_measured` with the reason (no netlist, no
voltage for a capacitor). A check that is not run is not a pass.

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

CHECKS = ("text_on_body", "text_on_text", "wire_through_text", "power_collisions", "polarity",
          "wrong_block", "rotation", "frame_coverage", "signal_flow", "sheet_connections",
          "missing_value", "missing_rating", "rating_margin")
NEEDS_NETS = {"wrong_block", "signal_flow", "sheet_connections", "rating_margin"}

NOT_MEASURED = {
    "glyph_exact_text": "text extents are estimated from character count, not rendered glyphs",
    "symbol_overlap": "symbol body against symbol body (karti-schematic overlap class symbol/symbol)",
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


PAPER = {"A5": (210, 148), "A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "A1": (841, 594),
         "A0": (1189, 841), "A": (279.4, 215.9), "B": (431.8, 279.4), "C": (558.8, 431.8),
         "D": (863.6, 558.8), "E": (1117.6, 863.6), "USLetter": (279.4, 215.9), "USLegal": (355.6, 215.9),
         "USLedger": (431.8, 279.4)}


def label_box(kind, txt, x, y, angle, size, justify) -> Box:
    """Where KiCad actually puts a label's glyphs. A local label sits ABOVE the wire it names (offset by a
    fraction of its size), so it never covers its own wire. Sizing it from the anchor instead reported 260
    wire-through-text hits on Sage that did not exist (karti-schematic). Global and hierarchical labels
    are centred on the wire inside a flag one text-height wide."""
    w, h = max(len(txt), 1) * size * CHAR_W, size
    a = round(angle) % 360
    if kind == "label":
        off = 0.2 * size
        if a == 0:
            return Box(x, y - off - h, x + w, y - off)
        if a == 180:
            return Box(x - w, y - off - h, x, y - off)
        if a == 90:
            return Box(x - off - h, y - w, x - off, y)
        return Box(x - off - h, y, x - off, y + w)
    flag = h                    # the pennant drawn around the text
    total = w + flag
    right = "right" not in justify     # text runs away from the anchor
    if a in (0, 180):
        if (a == 0) == right:
            return Box(x, y - 0.75 * h, x + total, y + 0.75 * h)
        return Box(x - total, y - 0.75 * h, x, y + 0.75 * h)
    if a == 90:
        return Box(x - 0.75 * h, y - total, x + 0.75 * h, y)
    return Box(x - 0.75 * h, y, x + 0.75 * h, y + total)


def union_area(boxes: list[Box], step: float = 1.0) -> float:
    """Area covered by any of the boxes (nested blocks count once). Rasterised at `step` mm."""
    if not boxes:
        return 0.0
    x0, y0 = min(b.x0 for b in boxes), min(b.y0 for b in boxes)
    nx = int((max(b.x1 for b in boxes) - x0) / step) + 1
    ny = int((max(b.y1 for b in boxes) - y0) / step) + 1
    grid = bytearray(nx * ny)
    for b in boxes:
        for j in range(int((b.y0 - y0) / step), int((b.y1 - y0) / step)):
            row = j * nx
            for i in range(int((b.x0 - x0) / step), int((b.x1 - x0) / step)):
                grid[row + i] = 1
    return sum(grid) * step * step


# ---------------------------------------------------------------- sheet model

@dataclass
class Pin:
    number: str
    name: str
    x: float
    y: float
    net: str = ""
    etype: str = ""        # KiCad electrical type: input, output, power_in, power_out, passive, ...
    net_full: str = ""     # KiCad's full net name, sheet path included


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
    label_anchors: list[tuple[float, float]] = field(default_factory=list)
    paper: tuple[float, float] = (0.0, 0.0)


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
                    pins.append(Pin(nu[1] if nu else "", nm[1] if nm else "", round(x, 3), round(y, 3),
                                    etype=p[1] if len(p) > 1 and isinstance(p[1], str) else ""))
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
            x, y = _f(at, 1), _f(at, 2)
            sh.labels.append((lab[1], label_box(kind, lab[1], x, y, _f(at, 3), size, just)))
            sh.label_anchors.append((x, y))
    paper = child(tree, "paper")
    if paper:
        if paper[1] == "User" and len(paper) >= 4:
            w, h = _f(paper, 2), _f(paper, 3)
        else:
            w, h = PAPER.get(str(paper[1]), (0.0, 0.0))
        if "portrait" in paper:
            w, h = h, w
        sh.paper = (w, h)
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
        full = child(net, "name")[1]
        for node in children(net, "node"):
            pin_net[(child(node, "ref")[1], child(node, "pin")[1])] = full
    for sh in sheets:
        for s in sh.symbols:
            for p in s.pins:
                p.net_full = pin_net.get((s.ref, p.number), "")
                p.net = p.net_full.rsplit("/", 1)[-1]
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


# ---- whole-sheet readability: text, wires, coverage, flow, cross-sheet table -------------------

def _all_texts(sh: Sheet):
    """Every piece of visible text on the sheet, with who owns it: (owner, description, box)."""
    out = []
    for s in sh.symbols:
        for fld, txt, tb in s.texts:
            if s.power and fld == "Reference":
                continue
            out.append((s.ref, f"{s.ref} {fld} '{txt}'", tb))
    for i, (txt, tb) in enumerate(sh.labels):
        out.append((f"label{i}", f"label '{txt}'", tb))
    for i, (txt, tb, *_ ) in enumerate(sh.texts):
        out.append((f"note{i}", f"text '{txt[:28]}'", tb))
    return out


def _buckets(items, key, cell=10.0):
    grid = {}
    for idx, it in enumerate(items):
        b = key(it)
        for gx in range(int(b.x0 // cell), int(b.x1 // cell) + 1):
            for gy in range(int(b.y0 // cell), int(b.y1 // cell) + 1):
                grid.setdefault((gx, gy), []).append(idx)
    return grid


def check_text_on_text(sh: Sheet):
    """Two pieces of text printed over each other. A designator over its own value counts too."""
    texts = _all_texts(sh)
    shrunk = [t[2].inset(0.1) for t in texts]
    seen, out = set(), []
    for cell in _buckets(texts, lambda t: t[2]).values():
        for i in range(len(cell)):
            for j in range(i + 1, len(cell)):
                a, b = cell[i], cell[j]
                if (a, b) in seen:
                    continue
                seen.add((a, b))
                ta, tb = texts[a], texts[b]
                if ta[2] == tb[2] and ta[1] == tb[1]:
                    continue                    # the same text twice is a different defect (duplicate)
                if shrunk[a].valid and shrunk[b].valid and shrunk[a].hits(shrunk[b]):
                    out.append(_item("text_on_text", sh, ta[0], f"{ta[1]} overlaps {tb[1]}", ta[2].x0, ta[2].y0))
    return out


def check_wire_through_text(sh: Sheet):
    """A wire drawn through text: net labels, designators, values, notes. A label's own wire is exempt;
    KiCad draws the glyphs above it."""
    texts = _all_texts(sh)
    anchors = {(round(x, 2), round(y, 2)) for x, y in sh.label_anchors}
    out = []
    grid = _buckets(texts, lambda t: t[2])
    for (x0, y0), (x1, y1) in sh.wires:
        ends = {(round(x0, 2), round(y0, 2)), (round(x1, 2), round(y1, 2))}
        cand = set()
        for gx in range(int(min(x0, x1) // 10), int(max(x0, x1) // 10) + 1):
            for gy in range(int(min(y0, y1) // 10), int(max(y0, y1) // 10) + 1):
                cand.update(grid.get((gx, gy), ()))
        for i in cand:
            owner, desc, box = texts[i]
            inner = box.inset(0.15)
            if owner.startswith("label") and ends & anchors:
                continue
            if inner.valid and seg_hits_box((x0, y0), (x1, y1), inner):
                out.append(_item("wire_through_text", sh, owner, f"a wire runs through {desc}", box.x0, box.y0))
    # one item per text, however many wires cross it
    uniq = {}
    for it in out:
        uniq.setdefault((it["ref"], it["detail"]), it)
    return list(uniq.values())


COVER_LO, COVER_HI = 0.55, 0.80


def check_frame_coverage(sh: Sheet):
    """Share of the paper covered by titled blocks: 55-80 %. Below, the eye travels further than the
    circuit does; above, blocks stop reading as separate (karti-schematic)."""
    if not any(not s.power for s in sh.symbols) or not all(sh.paper):
        return []
    rects = [r for r, _ in blocks_of(sh)]
    cover = union_area(rects) / (sh.paper[0] * sh.paper[1])
    if COVER_LO <= cover <= COVER_HI:
        return []
    why = "no titled blocks at all" if not rects else ("too sparse" if cover < COVER_LO else "too packed")
    return [_item("frame_coverage", sh, "-", f"blocks cover {cover:.0%} of the frame ({why}; target 55-80 %)")]


DRIVES = {"output", "power_out", "tri_state", "open_collector", "open_emitter"}
CONSUMES = {"input", "power_in"}


TRANSPARENT_REF = re.compile(r"^(JR|JP|FB|L|NT)\d", re.I)       # jumpers, ferrites, inductors, net ties
TRANSPARENT_VAL = re.compile(r"^(0|0R|0R0|0 ?ohm|0\u03a9|jumper|short)$", re.I)
CONNECTOR_REF = re.compile(r"^(J|P|CN|USB|BT)\d", re.I)


def _flow_edges(sh: Sheet, rails: set[str], external: frozenset = frozenset()):
    """Block-to-block feed edges, (driver block, consumer block) -> nets.

    Direction comes from pin types (output, power_out, open collector -> input, power_in), and is carried
    through series parts, because on a real power sheet the rail reaches the regulator through a jumper,
    a Schottky and a load switch, all of them passive pins:
      jumpers, 0R links, ferrites, inductors   pass the net through unchanged
      diodes                                   anode -> cathode
      FETs (pins S, D)                         source -> drain, unless the source is ground
    A series part inside a titled block becomes the driver downstream of itself, so a load switch is
    seen to feed the regulator after it. A rail with no driver anywhere enters through its connector; a
    rail that arrives from another sheet does not (on Sage that made a UART header "feed" the ESP32).
    """
    blocks = blocks_of(sh)

    def block_of(sym):
        inside = [(i, r.area) for i, (r, t) in enumerate(blocks) if r.contains(sym.x, sym.y)]
        if not inside:
            return None
        i = min(inside, key=lambda t: t[1])[0]
        return None if STRIP_TITLES.search(blocks[i][1]) else i

    # merge nets joined by transparent parts
    parent = {}

    def find(n):
        parent.setdefault(n, n)
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    def ok(net):
        return bool(net) and not GROUND.match(net) and not net.startswith("unconnected-")

    syms = [x for x in sh.symbols if not x.power]
    for x in syms:
        if len(x.pins) == 2 and (TRANSPARENT_REF.match(x.ref) or TRANSPARENT_VAL.match(x.value.strip())):
            a, b = x.pins
            if ok(a.net) and ok(b.net):
                parent[find(a.net)] = find(b.net)

    drivers: dict[str, set] = {}
    for x in syms:
        b = block_of(x)
        for p in x.pins:
            if ok(p.net) and p.etype in DRIVES and b is not None:
                drivers.setdefault(find(p.net), set()).add(b)
    from_elsewhere = {find(n) for n in external if n in parent} | {n for n in external}
    for x in syms:
        if CONNECTOR_REF.match(x.ref) and not x.ref.upper().startswith("TP"):
            b = block_of(x)
            for p in x.pins:
                if (b is not None and ok(p.net) and p.net in rails and find(p.net) not in drivers
                        and find(p.net) not in from_elsewhere):
                    drivers.setdefault(find(p.net), set()).add(b)

    series = []
    for x in syms:
        names = {p.name.upper(): p for p in x.pins}
        if "A" in names and "K" in names and len(x.pins) == 2:
            series.append((x, names["A"].net, names["K"].net))
        elif {"S", "D"} <= set(names) and ok(names["S"].net) and ok(names["D"].net):
            series.append((x, names["S"].net, names["D"].net))

    edges: dict[tuple, set] = {}
    for _ in range(12):
        changed = False
        for x, f, t in series:
            if not (ok(f) and ok(t)):
                continue
            src = drivers.get(find(f), set())
            if not src:
                continue
            b = block_of(x)
            if b is None:
                new = src - drivers.get(find(t), set())
            else:
                for d in src:
                    if d != b:
                        edges.setdefault((d, b), set()).add(f)
                new = {b} - drivers.get(find(t), set())
            if new:
                drivers.setdefault(find(t), set()).update(new)
                changed = True
        if not changed:
            break
    for x in syms:
        c = block_of(x)
        if c is None:
            continue
        for p in x.pins:
            if ok(p.net) and p.etype in CONSUMES:
                for d in drivers.get(find(p.net), ()):
                    if d != c:
                        edges.setdefault((d, c), set()).add(p.net)
    return blocks, edges


def check_signal_flow(sh: Sheet, rails: set[str], external: frozenset = frozenset()):
    """A block that feeds another is drawn before it: to its left on the same row, or on an earlier row.
    A pair of blocks that feed each other is a loop and is never counted."""
    blocks, edges = _flow_edges(sh, rails, external)
    out = []
    for (d, c), nets in sorted(edges.items()):
        if (c, d) in edges:
            continue
        rd, rc = blocks[d][0], blocks[c][0]
        overlap = min(rd.y1, rc.y1) - max(rd.y0, rc.y0)
        same_row = overlap > 0.5 * min(rd.y1 - rd.y0, rc.y1 - rc.y0)
        if same_row and rc.x0 + rc.x1 < rd.x0 + rd.x1:
            where = "to its left on the same row"
        elif not same_row and rc.y1 <= rd.y0:
            where = "on an earlier row"
        else:
            continue
        out.append(_item("signal_flow", sh, blocks[c][1] or "?",
                         f"'{blocks[d][1] or '?'}' feeds '{blocks[c][1] or '?'}' ({', '.join(sorted(nets)[:3])}), "
                         f"but '{blocks[c][1] or '?'}' is drawn {where}", rc.x0, rc.y0))
    return out


XSHEET_TITLE = re.compile(r"SHEET\s*CONNECTIONS|CROSS.?SHEET|OFF.?SHEET", re.I)


def check_sheet_connections(sheets: list[Sheet]):
    """Every net that leaves a sheet is listed in that sheet's SHEET CONNECTIONS table."""
    if len([sh for sh in sheets if any(not s.power for s in sh.symbols)]) < 2:
        return []
    where = {}
    for sh in sheets:
        for s in sh.symbols:
            for p in s.pins:
                if p.net_full and not p.net.startswith("unconnected-"):
                    where.setdefault(p.net_full, set()).add(sh.name)
    out = []
    for sh in sheets:
        crossing = sorted({full.rsplit("/", 1)[-1] for full, names in where.items() if sh.name in names and len(names) > 1})
        if not crossing:
            continue
        table = [r for r, t in blocks_of(sh) if XSHEET_TITLE.search(t)]
        if not table:
            out.append(_item("sheet_connections", sh, "-", f"no SHEET CONNECTIONS table, {len(crossing)} nets leave this sheet: "
                             + ", ".join(crossing[:8]) + ("..." if len(crossing) > 8 else "")))
            continue
        listed = set()
        for txt, tb, x, y in sh.texts:
            if any(r.contains(x, y) for r in table):
                listed.update(re.split(r"[\s→>,]+", txt.strip())[:1])
        for net in crossing:
            if net not in listed:
                out.append(_item("sheet_connections", sh, net, f"'{net}' leaves this sheet but is not in its SHEET CONNECTIONS table"))
    return out


# ---- capacitor voltage margin ------------------------------------------------------------------

DERATE = 1.5             # house rule: a capacitor's rating is at least 1.5x the voltage across it
KNOWN_RAILS = {"VBUS": 5.0, "VBAT": 4.2, "VBATT": 4.2, "VSYS": 5.0, "VCC": None, "VDD": None}
RAIL_NAME = re.compile(r"(?:^|[_\-+])(-?)(\d+)V(\d*)(?=$|[_\-])", re.I)
VOLT_RATING = re.compile(r"(\d+(?:\.\d+)?)\s*(k?)V\b", re.I)


def rail_voltage(net: str, table: dict[str, float]) -> float | None:
    """Volts on a net, from karti.yml `rails:` first, then the name (3V3, 1V8, +12V, -20V), then common names."""
    if not net:
        return None
    if GROUND.match(net):
        return 0.0
    for key, v in table.items():
        if net == key or net.startswith(key + "_"):
            return float(v)
    m = RAIL_NAME.search("_" + net.lstrip("+"))
    if m:
        v = float(m.group(2) + ("." + m.group(3) if m.group(3) else ""))
        return -v if m.group(1) or net.startswith("-") else v
    for key, v in KNOWN_RAILS.items():
        if v is not None and (net == key or net.startswith(key + "_")):
            return v
    return None


def check_rating_margin(sh: Sheet, table: dict[str, float]):
    """A capacitor rated below 1.5x the voltage across it. Class-II ceramics (X5R/X7R) lose much of their
    capacitance under DC bias, so 2x is the better target; 1.5x is the floor this check enforces."""
    out = []
    for s in sh.symbols:
        if s.power or not re.match(r"^C\d", s.ref) or len(s.pins) != 2:
            continue
        shown = " ".join(t for k, t, _ in s.texts if k != "Reference")
        m = VOLT_RATING.search(shown)
        if not m:
            continue                      # missing_rating reports it
        rating = float(m.group(1)) * (1000 if m.group(2) else 1)
        va, vb = (rail_voltage(p.net, table) for p in s.pins)
        if va is None or vb is None:
            continue
        across = abs(va - vb)
        if across and rating < DERATE * across:
            out.append(_item("rating_margin", sh, s.ref,
                             f"rated {rating:g} V across {across:g} V ({s.pins[0].net} / {s.pins[1].net}): "
                             f"needs >= {DERATE * across:g} V, ideally {2 * across:g} V for a ceramic", s.x, s.y))
    return out


def voltage_unknown(sheets: list[Sheet], table) -> list[str]:
    """Capacitors whose working voltage could not be worked out, so their margin was not checked."""
    out = []
    for sh in sheets:
        for s in sh.symbols:
            if not s.power and re.match(r"^C\d", s.ref) and len(s.pins) == 2:
                if any(rail_voltage(p.net, table) is None for p in s.pins):
                    out.append(s.ref)
    return out


# ---------------------------------------------------------------- entry points

def _rails_from_manifest(root: Path) -> dict[str, float]:
    """`rails:` from the nearest karti.yml above the schematic, e.g. {VPOS: 15, VNEG: -15, VGG: 22}."""
    for d in [root.parent, *root.parents]:
        f = d / "karti.yml"
        if f.exists():
            try:
                import yaml
                m = yaml.safe_load(f.read_text()) or {}
                return {str(k): float(v) for k, v in (m.get("rails") or {}).items()}
            except Exception:
                return {}
    return {}


def lint(root: str | Path, checks: list[str] | None = None, nets: bool = True,
         rail_volts: dict[str, float] | None = None) -> dict:
    root = Path(root)
    sheets = load_design(root)
    want = set(checks or CHECKS)
    have_nets = attach_nets(root, sheets) if nets and want & NEEDS_NETS else False
    rails = {s.value for sh in sheets for s in sh.symbols if s.power and s.value and s.value != "PWR_FLAG"}
    volts = _rails_from_manifest(root) if rail_volts is None else rail_volts
    items: dict[str, list] = {c: [] for c in CHECKS if c in want}
    # nets on each sheet that also appear on another one: they arrive from elsewhere
    on = {}
    for sh in sheets:
        for x in sh.symbols:
            for p in x.pins:
                if p.net_full:
                    on.setdefault(p.net_full, set()).add(sh.name)
    external = {sh.name: frozenset(f.rsplit("/", 1)[-1] for f, n in on.items() if sh.name in n and len(n) > 1)
                for sh in sheets}
    per_sheet = {
        "text_on_body": check_text_on_body,
        "text_on_text": check_text_on_text,
        "wire_through_text": check_wire_through_text,
        "power_collisions": check_power_collisions,
        "polarity": lambda sh: check_polarity(sh, rails),
        "wrong_block": lambda sh: check_wrong_block(sh, rails),
        "rotation": check_rotation,
        "frame_coverage": check_frame_coverage,
        "signal_flow": lambda sh: check_signal_flow(sh, rails, external.get(sh.name, frozenset())),
        "rating_margin": lambda sh: check_rating_margin(sh, volts),
    }
    for sh in sheets:
        for name, fn in per_sheet.items():
            if name in want and (have_nets or name not in NEEDS_NETS):
                items[name] += fn(sh)
        if want & {"missing_value", "missing_rating"}:
            mv, mr = check_values(sh)
            if "missing_value" in want:
                items["missing_value"] += mv
            if "missing_rating" in want:
                items["missing_rating"] += mr
    if "sheet_connections" in want and have_nets:
        items["sheet_connections"] += check_sheet_connections(sheets)
    not_measured = dict(NOT_MEASURED)
    if not have_nets:
        for c in sorted(want & NEEDS_NETS):
            not_measured[c] = "needs the netlist from kicad-cli, which was not available"
    elif "rating_margin" in want:
        unknown = voltage_unknown(sheets, volts)
        if unknown:
            not_measured["rating_margin_unknown_voltage"] = (
                f"{len(unknown)} capacitors sit on nets with no known voltage (add them under `rails:` in "
                f"karti.yml): " + ", ".join(unknown[:12]) + ("..." if len(unknown) > 12 else ""))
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
