"""Prove every schematic-lint check in both directions: it fires on a planted defect, and stays quiet
on the clean version of the same drawing. No KiCad needed; nets for wrong_block are set by hand.

Usage: python tests/test_schlint.py      (exit 0 = all pass)
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from karti_hw import schlint  # noqa: E402

LIB = """
  (lib_symbols
    (symbol "T:R" (symbol "R_0_1" (rectangle (start -1.016 -2.54) (end 1.016 2.54)))
      (symbol "R_1_1" (pin passive line (at 0 3.81 270) (length 1.27) (name "~") (number "1"))
                      (pin passive line (at 0 -3.81 90) (length 1.27) (name "~") (number "2"))))
    (symbol "T:C" (symbol "C_0_1" (polyline (pts (xy -2.032 -0.762) (xy 2.032 -0.762)))
                                  (polyline (pts (xy -2.032 0.762) (xy 2.032 0.762))))
      (symbol "C_1_1" (pin passive line (at 0 3.81 270) (length 2.794) (name "~") (number "1"))
                      (pin passive line (at 0 -3.81 90) (length 2.794) (name "~") (number "2"))))
    (symbol "T:D" (symbol "D_0_1" (polyline (pts (xy -1.27 1.27) (xy -1.27 -1.27) (xy 1.27 0) (xy -1.27 1.27))))
      (symbol "D_1_1" (pin passive line (at -3.81 0 0) (length 2.54) (name "A") (number "2"))
                      (pin passive line (at 3.81 0 180) (length 2.54) (name "K") (number "1"))))
    (symbol "T:REG" (symbol "REG_0_1" (rectangle (start -5.08 -2.54) (end 5.08 2.54)))
      (symbol "REG_1_1" (pin power_in line (at -7.62 0 0) (length 2.54) (name "VIN") (number "1"))
                        (pin power_out line (at 7.62 0 180) (length 2.54) (name "VOUT") (number "2"))))
    (symbol "T:BAT" (symbol "BAT_0_1" (rectangle (start -1.524 -0.508) (end 1.524 0.508)))
      (symbol "BAT_1_1" (pin passive line (at 0 2.54 270) (length 2.032) (name "+") (number "1"))
                        (pin passive line (at 0 -2.54 90) (length 2.032) (name "-") (number "2"))))
    (symbol "T:PMOS" (symbol "PMOS_0_1" (rectangle (start -1.27 -1.27) (end 1.27 1.27)))
      (symbol "PMOS_1_1" (pin input line (at -3.81 0 0) (length 2.54) (name "G") (number "1"))
                         (pin passive line (at 2.54 -3.81 90) (length 2.54) (name "S") (number "2"))
                         (pin passive line (at 2.54 3.81 270) (length 2.54) (name "D") (number "3"))))
    (symbol "T:PROBE" (symbol "PROBE_0_1" (rectangle (start -2.54 -2.54) (end 2.54 2.54)))
      (symbol "PROBE_1_1" (pin power_in line (at -5.08 0 0) (length 2.54) (name "VTref") (number "1"))))
    (symbol "T:CONN" (symbol "CONN_0_1" (rectangle (start -2.54 -2.54) (end 2.54 2.54)))
      (symbol "CONN_1_1" (pin passive line (at -5.08 0 0) (length 2.54) (name "VIN") (number "1"))))
    (symbol "T:GND" (power) (symbol "GND_0_1" (polyline (pts (xy 0 0) (xy 0 -1.27) (xy 1.27 -1.27) (xy 0 -2.54) (xy -1.27 -1.27) (xy 0 -1.27))))
      (symbol "GND_1_1" (pin power_in line (at 0 0 270) (length 0) (name "GND") (number "1"))))
  )
"""


def sym(lib, ref, value, x, y, angle=0, ref_at=None, ref_just="left", val=True):
    rx, ry = ref_at or (x + 2.54, y - 1.27)
    hide_v = "" if val else "(hide yes)"
    return f"""
  (symbol (lib_id "{lib}") (at {x} {y} {angle}) (unit 1)
    (property "Reference" "{ref}" (at {rx} {ry} 0) (effects (font (size 1.27 1.27)) (justify {ref_just})))
    (property "Value" "{value}" (at {x + 2.54} {y + 1.27} 0) {hide_v} (effects (font (size 1.27 1.27)) (justify left)))
    (property "Footprint" "" (at {x} {y} 0) (hide yes) (effects (font (size 1.27 1.27)))))"""


def wire(x0, y0, x1, y1):
    return f"\n  (wire (pts (xy {x0} {y0}) (xy {x1} {y1})))"


def sheet(body: str, paper: str = "A4") -> Path:
    d = Path(tempfile.mkdtemp())
    p = d / "t.kicad_sch"
    p.write_text(f"(kicad_sch (version 20250114) (generator test) (paper \"{paper}\")\n{LIB}\n{body}\n)\n")
    return p


def counts(body: str, **nets) -> dict:
    p = sheet(body)
    sheets = schlint.load_design(p)
    for sh in sheets:
        for s in sh.symbols:
            for pin in s.pins:
                pin.net = nets.get(f"{s.ref}.{pin.number}", "")
    rails = {"GND", "VDD"}
    out = {}
    sh = sheets[0]
    for x in sh.symbols:
        for pin in x.pins:
            pin.net_full = pin.net
    out["frame_coverage"] = len(schlint.check_frame_coverage(sh))
    out["signal_flow"] = len(schlint.check_signal_flow(sh, rails))
    out["rating_margin"] = len(schlint.check_rating_margin(sh, {}))
    for item in schlint.check_overlap(sh):
        out["overlap:" + item["class"]] = out.get("overlap:" + item["class"], 0) + 1
    for cls in schlint.OVERLAP_CLASSES:
        out.setdefault("overlap:" + cls, 0)
    out["polarity"] = len(schlint.check_polarity(sh, rails))
    out["wrong_block"] = len(schlint.check_wrong_block(sh, rails))
    out["rotation"] = len(schlint.check_rotation(sh))
    mv, mr = schlint.check_values(sh)
    out["missing_value"], out["missing_rating"] = len(mv), len(mr)
    return out


CASES = []


def case(name, check, bad, good, bad_nets=None, good_nets=None):
    CASES.append((name, check, bad, good, bad_nets or {}, good_nets or {}))


# Sage C6: capacitor turned 180, Reference justified left. KiCad draws it flipped, across the plates.
case("text across plates (180-degree cap)", "overlap:symbol/text",
     sym("T:C", "C6", "10u/10V", 50, 50, 180, ref_at=(53.3, 48.7)),
     sym("T:C", "C6", "10u/10V", 50, 50, 0, ref_at=(53.3, 48.7)))
# A diode drawn with the anode on the right
case("diode right-to-left", "polarity",
     sym("T:D", "D1", "B5819W", 50, 50, 180),
     sym("T:D", "D1", "B5819W", 50, 50, 0))
# Sage #PWR01: a wire runs on past the GND pin, through the symbol
case("wire through a GND symbol", "overlap:wire/symbol",
     sym("T:GND", "#PWR1", "GND", 50, 50) + wire(50, 45, 50, 53),
     sym("T:GND", "#PWR1", "GND", 50, 50) + wire(50, 45, 50, 50))
# Sage L-001: a GND symbol hanging across a block border
case("GND symbol across a block border", "overlap:border/content",
     sym("T:GND", "#PWR1", "GND", 50, 59) + "\n  (rectangle (start 30 30) (end 70 60))",
     sym("T:GND", "#PWR1", "GND", 50, 55) + "\n  (rectangle (start 30 30) (end 70 60))")
# Sage R8: the battery-sense resistor drawn inside USB-C INPUT
BLOCK = ('\n  (rectangle (start 20 20) (end 120 80))'
         '\n  (text "USB-C INPUT" (at 22 24 0) (effects (font (size 1.6 1.6)) (justify left bottom)))')
case("part in the wrong block", "wrong_block",
     BLOCK + sym("T:R", "R22", "5k1", 40, 50) + sym("T:R", "R23", "5k1", 60, 50) + sym("T:R", "R8", "1M", 90, 50),
     BLOCK + sym("T:R", "R22", "5k1", 40, 50) + sym("T:R", "R23", "5k1", 60, 50) + sym("T:R", "R8", "1M", 90, 50),
     bad_nets={"R22.1": "CC1", "R22.2": "GND", "R23.1": "CC1", "R23.2": "GND", "R8.1": "ADC_BATT", "R8.2": "GND"},
     good_nets={"R22.1": "CC1", "R22.2": "GND", "R23.1": "CC1", "R23.2": "GND", "R8.1": "CC1", "R8.2": "GND"})
# L-004: a resistor drawn vertical in a horizontal run
case("vertical part in a horizontal run", "rotation",
     sym("T:R", "R1", "10k", 50, 50) + wire(40, 46.19, 50, 46.19) + wire(50, 53.81, 60, 53.81),
     sym("T:R", "R1", "10k", 50, 50, 90) + wire(40, 50, 46.19, 50) + wire(53.81, 50, 60, 50))
# L-005: no voltage rating on a capacitor, and a value hidden from the drawing (Sage import C2)
case("capacitor without a voltage rating", "missing_rating",
     sym("T:C", "C3", "100n", 50, 50), sym("T:C", "C3", "100n/16V", 50, 50))
case("value hidden from the drawing", "missing_value",
     sym("T:C", "C2", "22u/25V", 50, 50, val=False), sym("T:C", "C2", "22u/25V", 50, 50))


# Sage D1/D2 (EPD PMIC) and LED1: a wire brought to the MIDDLE of the diode, then along its body to a pin
case("wire routed through a diode's body", "overlap:wire/symbol",
     sym("T:D", "D1", "B5819W", 50, 50, 90) + wire(40, 50, 50, 50) + wire(50, 50, 50, 46.19),
     sym("T:D", "D1", "B5819W", 50, 50, 90) + wire(40, 46.19, 50, 46.19))
case("two parts drawn on top of each other", "overlap:symbol/symbol",
     sym("T:R", "R1", "10k", 50, 50) + sym("T:R", "R2", "10k", 50.5, 51, ref_at=(70, 70)),
     sym("T:R", "R1", "10k", 50, 50) + sym("T:R", "R2", "10k", 60, 50, ref_at=(70, 70)))
case("the same wire drawn twice", "overlap:wire/wire",
     wire(40, 50, 60, 50) + wire(60, 50, 55, 50),
     wire(40, 50, 60, 50) + wire(60, 50, 60, 60))
case("a GND symbol dropped straight onto a pin", "overlap:pin/pin",
     sym("T:R", "R1", "10k", 50, 50) + sym("T:GND", "#PWR1", "GND", 50, 53.81),
     sym("T:R", "R1", "10k", 50, 50) + sym("T:GND", "#PWR1", "GND", 50, 56.35) + wire(50, 53.81, 50, 56.35))


def block(title, x0, y0, x1, y1):
    return (f"\n  (rectangle (start {x0} {y0}) (end {x1} {y1}))"
            f'\n  (text "{title}" (at {x0 + 2} {y0 + 4} 0) (effects (font (size 1.6 1.6)) (justify left bottom)))')


def label(name, x, y, angle=0):
    return f'\n  (label "{name}" (at {x} {y} {angle}) (effects (font (size 1.27 1.27)) (justify left bottom)))'


case("two blocks partly on top of each other", "overlap:border/border",
     block("A", 20, 20, 80, 80) + block("B", 70, 30, 130, 90),
     block("A", 20, 20, 80, 80) + block("B", 90, 30, 150, 90))
case("a part drawn off the paper", "overlap:content/frame",
     sym("T:R", "R1", "10k", 300, 50), sym("T:R", "R1", "10k", 280, 50))
# Sage D2: a designator printed over a net label (the TPS_PGOOD photo in the journal)
case("designator over a net label", "overlap:text/text",
     sym("T:R", "R1", "10k", 50, 50, ref_at=(52.54, 48.73)) + label("TPS_PGOOD", 52, 50.2),
     sym("T:R", "R1", "10k", 50, 50, ref_at=(52.54, 48.73)) + label("TPS_PGOOD", 52, 40))
# Ty: "net labels are overlapping traces"
case("wire through a net label", "overlap:wire/text",
     label("SDA", 40, 50) + wire(40, 50, 60, 50) + wire(42, 45, 42, 55),
     label("SDA", 40, 50) + wire(40, 50, 60, 50) + wire(30, 45, 30, 55))
# R3: blocks must cover 55-80 % of the frame (A4 = 297 x 210)
case("blocks cover too little of the frame", "frame_coverage",
     block("POWER", 20, 20, 80, 80) + sym("T:R", "R1", "10k", 50, 50),
     block("POWER", 15, 15, 150, 195) + block("MCU", 155, 15, 285, 195) + sym("T:R", "R1", "10k", 50, 50))
# R4: the regulator's load drawn to the LEFT of the regulator on the same row
case("block drawn before the block feeding it", "signal_flow",
     block("LOAD", 20, 20, 90, 80) + block("REGULATOR", 120, 20, 190, 80)
     + sym("T:REG", "U1", "LDO", 150, 50) + sym("T:REG", "U2", "LDO", 50, 50),
     block("REGULATOR", 20, 20, 90, 80) + block("LOAD", 120, 20, 190, 80)
     + sym("T:REG", "U1", "LDO", 50, 50) + sym("T:REG", "U2", "LDO", 150, 50),
     bad_nets={"U1.1": "VIN", "U1.2": "3V3", "U2.1": "3V3", "U2.2": "1V8"},
     good_nets={"U1.1": "VIN", "U1.2": "3V3", "U2.1": "3V3", "U2.2": "1V8"})
# House derating: >= 1.5x the voltage across a capacitor
case("capacitor rated too close to its rail", "rating_margin",
     sym("T:C", "C1", "10u/6.3V", 50, 50), sym("T:C", "C1", "10u/10V", 50, 50),
     bad_nets={"C1.1": "5V", "C1.2": "GND"}, good_nets={"C1.1": "5V", "C1.2": "GND"})


# ---- Puck, rev A: three false readings, each checked against `kicad-cli sch export pdf` --------------

def fields(lib, x, y, angle, fa, rows, just="right"):
    """A symbol whose visible fields are stacked 2.54 mm apart below (fx, fy), each stored at angle fa."""
    (fx, fy), texts = rows[0], rows[1]
    props = "".join(f'\n    (property "{k}" "{v}" (at {fx} {fy + 2.54 * i} {fa}) (effects (font (size 1.27 1.27)) (justify {just})))'
                    for i, (k, v) in enumerate(texts))
    return f'\n  (symbol (lib_id "{lib}") (at {x} {y} {angle}) (unit 1){props})'


Q1_FIELDS = ((48.26, 46.99), (("Reference", "Q1"), ("Value", "DMG2301L"), ("Rating", "20V P-ch")))
# Puck Q1: on a part at 90, fields stored at 90 are drawn upright and stacked (clean); stored at 0 they
# are drawn vertical, and the stacked columns run into each other (the real defect)
case("fields on a 90-degree part, stored at 0 (drawn vertical)", "overlap:text/text",
     fields("T:R", 45.72, 40.64, 90, 0, Q1_FIELDS),
     fields("T:R", 45.72, 40.64, 90, 90, Q1_FIELDS))
# Puck J1: an SWD header's VTref is a power_in pin sensing VDD, not where VDD enters. A connector whose pin
# is the rail's real way in (passive) still counts.
case("a probe's VTref pin is not the rail's entry", "signal_flow",
     block("SENSOR", 20, 20, 120, 80) + block("POWER IN", 20, 100, 120, 160)
     + sym("T:REG", "U1", "SHT45", 60, 50) + sym("T:CONN", "J1", "VIN", 60, 130),
     block("SENSOR", 20, 20, 120, 80) + block("SWD DEBUG", 20, 100, 120, 160)
     + sym("T:REG", "U1", "SHT45", 60, 50) + sym("T:PROBE", "J1", "SWD", 60, 130),
     bad_nets={"U1.1": "VDD", "U1.2": "3V3", "J1.1": "VDD"},
     good_nets={"U1.1": "VDD", "U1.2": "3V3", "J1.1": "VDD"})
# Puck BT1 + Q1: the cell's + pin drives, and a reverse-polarity P-FET carries it drain -> source
CELL_NETS = {"BT1.1": "BATP", "BT1.2": "GND", "Q1.1": "GND", "Q1.3": "BATP", "Q1.2": "VSYS",
             "U1.1": "VSYS", "U1.2": "3V3"}
case("coin cell drawn after the load it feeds", "signal_flow",
     block("LOAD", 20, 20, 90, 80) + block("COIN CELL", 120, 20, 190, 80)
     + sym("T:REG", "U1", "LDO", 50, 50) + sym("T:BAT", "BT1", "CR2032", 140, 50) + sym("T:PMOS", "Q1", "DMG2301L", 165, 50),
     block("COIN CELL", 20, 20, 90, 80) + block("LOAD", 120, 20, 190, 80)
     + sym("T:BAT", "BT1", "CR2032", 40, 50) + sym("T:PMOS", "Q1", "DMG2301L", 65, 50) + sym("T:REG", "U1", "LDO", 150, 50),
     bad_nets=CELL_NETS, good_nets=CELL_NETS)
# Puck DESIGN NOTES: a line whose top half crosses its own block's bottom border. KiCad's stroke font sits
# higher than +-size/2 about the anchor, and brackets reach higher still.
case("note line across its block's bottom border", "overlap:border/content",
     block("DESIGN NOTES", 20, 30, 120, 60)
     + '\n  (text "3. Lift JR1 (P-2 check)" (at 22 60.8 0) (effects (font (size 1.27 1.27)) (justify left)))',
     block("DESIGN NOTES", 20, 30, 120, 60)
     + '\n  (text "3. Lift JR1 (P-2 check)" (at 22 57 0) (effects (font (size 1.27 1.27)) (justify left)))')


def sheet_connections_case():
    """A net that leaves the sheet must be listed in its SHEET CONNECTIONS table."""
    def run(listed):
        a = sheet(block("POWER", 20, 20, 120, 80) + sym("T:R", "R1", "10k", 50, 50)
                  + block("SHEET CONNECTIONS", 150, 20, 250, 80)
                  + "".join(f'\n  (text "{n}   \u2192 mcu" (at 155 {30 + i * 5} 0) (effects (font (size 1.27 1.27)) (justify left)))'
                            for i, n in enumerate(listed)))
        b = sheet(sym("T:R", "R2", "10k", 50, 50))
        sa, sb = schlint.load_sheet(a, "power"), schlint.load_sheet(b, "mcu")
        for sh_, ref in ((sa, "R1"), (sb, "R2")):
            for x in sh_.symbols:
                for p_ in x.pins:
                    p_.net = p_.net_full = {"1": "CHG_PG", "2": "GND"}[p_.number]
        return len([i for i in schlint.check_sheet_connections([sa, sb]) if i["sheet"] == "power"])
    return run([]), run(["CHG_PG", "GND"])


# What KiCad 10 drew, read back from `kicad-cli sch export pdf` (tests/kicad_text_render.py re-measures it):
# (symbol angle, mirror, field angle, stored justify) -> (drawn angle, drawn justify)
KICAD_FIELD_LAYOUT = {
    (90, None, 90, "left"): (0, "right"), (90, None, 0, "left"): (90, "left"),
    (270, None, 0, "left"): (90, "right"), (270, None, 90, "left"): (0, "left"),
    (180, None, 0, "left"): (0, "right"), (0, "y", 0, "left"): (0, "right"),
    (0, "x", 90, "left"): (90, "right"), (90, "x", 0, "left"): (90, "right"),
    (90, "y", 90, "left"): (0, "left"), (180, "x", 90, "left"): (90, "left"),
    (90, None, 90, "top"): (0, "bottom"), (0, "x", 0, "top"): (0, "bottom"),
    (0, "y", 90, "top"): (90, "bottom"), (270, "y", 0, "top"): (90, "top"),
}


def field_layout_case():
    wrong = {k: schlint._field_layout(k[2], (k[3],), k[0], k[1]) for k in KICAD_FIELD_LAYOUT}
    wrong = {k: (a, j[0]) for k, (a, j) in wrong.items() if (a, j[0]) != KICAD_FIELD_LAYOUT[k]}
    return wrong


def flow_direction_case():
    """Reverse-polarity P-FET in its own block: the cell feeds it, it feeds the load, and nothing runs
    back from it into the cell's block (U2 there watches the cell voltage)."""
    p = sheet(block("CELL", 20, 20, 70, 80) + block("PROTECTION", 80, 20, 130, 80) + block("LOAD", 140, 20, 190, 80)
              + sym("T:BAT", "BT1", "CR2032", 30, 50) + sym("T:REG", "U2", "MON", 55, 40)
              + sym("T:PMOS", "Q1", "DMG2301L", 100, 50) + sym("T:REG", "U1", "LDO", 165, 50))
    sh = schlint.load_design(p)[0]
    nets = {**CELL_NETS, "U2.1": "BATP", "U2.2": "MON_OUT"}
    for x in sh.symbols:
        for pin in x.pins:
            pin.net = pin.net_full = nets.get(f"{x.ref}.{pin.number}", "")
    blocks, edges = schlint._flow_edges(sh, {"GND"})
    t = {i: title for i, (_, title) in enumerate(blocks)}
    return {(t[a], t[b]) for a, b in edges}


def text_vars_case():
    """Sage's title block: `${ENG_APP_DATE}` is drawn `--/--/--`. Measured raw, it runs into its neighbour."""
    body = ('\n  (text "${ENG_APP_DATE}" (at 20 50 0) (effects (font (size 1.27 1.27)) (justify left)))'
            '\n  (text "PROJECT" (at 30.5 50 0) (effects (font (size 1.27 1.27)) (justify left)))')
    p = sheet(body)
    raw = counts(body)["overlap:text/text"]
    p.with_suffix(".kicad_pro").write_text('{"text_variables": {"ENG_APP_DATE": "--/--/--"}}')
    sh = schlint.load_design(p)[0]
    return raw, sum(1 for i in schlint.check_overlap(sh) if i["class"] == "text/text")


def main():
    failed = 0
    for name, check, bad, good, bn, gn in CASES:
        b, g = counts(bad, **bn)[check], counts(good, **gn)[check]
        ok = b >= 1 and g == 0
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {check:17s} {name}: defect={b} clean={g}")
    b, g = sheet_connections_case()
    ok = b >= 1 and g == 0
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {'sheet_connections':17s} net leaves the sheet, not in the table: defect={b} clean={g}")
    # Rail names: VNEG is the EPD's -15 V rail, not a ground; manifest entries win over names
    rv = {n: schlint.rail_voltage(n, {"VPOS": 15}) for n in ("VNEG", "GND", "AGND", "3V3", "VPOS_IN", "-20V")}
    ok = rv == {"VNEG": None, "GND": 0.0, "AGND": 0.0, "3V3": 3.3, "VPOS_IN": 15.0, "-20V": -20.0}
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {'rail_voltage':17s} names and rails: map: {rv}")
    wrong = field_layout_case()
    failed += bool(wrong)
    print(f"{'PASS' if not wrong else 'FAIL'}  {'field layout':17s} drawn angle/justify match KiCad's render: "
          f"{len(KICAD_FIELD_LAYOUT) - len(wrong)}/{len(KICAD_FIELD_LAYOUT)} {wrong or ''}")
    e = flow_direction_case()
    ok = {("CELL", "PROTECTION"), ("PROTECTION", "LOAD")} <= e and ("PROTECTION", "CELL") not in e
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {'signal_flow':17s} P-FET carries drain -> source, and not back: {sorted(e)}")
    raw, expanded = text_vars_case()
    ok = raw >= 1 and expanded == 0
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {'text variables':17s} ${{VAR}} measured as drawn: raw={raw} expanded={expanded}")
    total = len(CASES) + 5
    print(f"\n{total - failed}/{total} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
