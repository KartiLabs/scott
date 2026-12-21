"""Check schlint's text boxes against what KiCad actually draws. Needs kicad-cli and pdftotext (poppler).

Builds one sheet with a field on a symbol at every rotation (0/90/180/270) x mirror (none/x/y) x field
angle (0/90) x justify (left/right, then top/bottom), plus free text at 0 and 90 in every justify, plots it
with `kicad-cli sch export pdf`, reads each string's box back with `pdftotext -bbox`, and compares the
drawn orientation and position with schlint.text_box. Run it after a KiCad upgrade.

Usage: python tests/kicad_text_render.py      (exit 0 = every box matches)
"""
import itertools
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from karti_hw import kicad, schlint  # noqa: E402

LIB = """(lib_symbols
 (symbol "T:R" (pin_numbers (hide yes)) (pin_names (offset 0) (hide yes)) (exclude_from_sim no) (in_bom yes) (on_board yes)
  (property "Reference" "R" (at 0 0 0) (effects (font (size 1.27 1.27))))
  (property "Value" "R" (at 0 0 0) (effects (font (size 1.27 1.27))))
  (symbol "R_0_1" (rectangle (start -1.016 -2.54) (end 1.016 2.54) (stroke (width 0.254) (type default)) (fill (type none))))
  (symbol "R_1_1" (pin passive line (at 0 3.81 270) (length 1.27) (name "~" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))
                  (pin passive line (at 0 -3.81 90) (length 1.27) (name "~" (effects (font (size 1.27 1.27)))) (number "2" (effects (font (size 1.27 1.27))))))))"""


def build() -> str:
    body, i = [], 0
    for justs in (("left", "right"), ("left top", "left bottom")):
        for rot, mir, fa, j in itertools.product((0, 90, 180, 270), (None, "x", "y"), (0, 90), justs):
            x, y = 20 + (i % 8) * 34, 20 + (i // 8) * 14
            tag = f"Z{rot:03d}{mir or 'n'}{fa:02d}" + "".join(w[0].upper() for w in j.split())
            m = f"(mirror {mir})" if mir else ""
            body.append(f'''(symbol (lib_id "T:R") (at {x} {y} {rot}) {m} (unit 1) (uuid "00000000-0000-0000-0000-{i:012d}")
 (property "Reference" "R{i + 1}" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (property "Value" "R" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))
 (property "Tag" "{tag}" (at {x + 3} {y} {fa}) (effects (font (size 1.27 1.27)) (justify {j})))
 (pin "1" (uuid "10000000-0000-0000-0000-{i:012d}")) (pin "2" (uuid "20000000-0000-0000-0000-{i:012d}")))''')
            i += 1
    for k, (fa, j) in enumerate(itertools.product((0, 90), ("left", "right", "left top", "left bottom", "right top", "right bottom"))):
        x, y = 300 + (k % 4) * 30, 20 + (k // 4) * 40
        tag = f"T{fa:02d}" + "".join(w[0].upper() for w in j.split())
        body.append(f'(text "{tag}" (exclude_from_sim no) (at {x} {y} {fa}) (effects (font (size 1.27 1.27)) (justify {j})) '
                    f'(uuid "30000000-0000-0000-0000-{k:012d}"))')
    return ('(kicad_sch (version 20250114) (generator "eeschema") (generator_version "10.0") '
            '(uuid "aaaaaaaa-0000-0000-0000-000000000000") (paper "A3")\n' + LIB + "\n" + "\n".join(body)
            + '\n(sheet_instances (path "/" (page "1"))))\n')


def main():
    if not shutil.which("pdftotext"):
        print("SKIP: pdftotext (poppler) not found")
        return 0
    cli = kicad.find_cli()
    with tempfile.TemporaryDirectory() as d:
        sch, pdf = Path(d) / "text.kicad_sch", Path(d) / "text.pdf"
        sch.write_text(build())
        subprocess.run([cli, "sch", "export", "pdf", "-o", str(pdf), str(sch)], capture_output=True, check=True)
        html = subprocess.run(["pdftotext", "-bbox", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
        sh = schlint.load_sheet(sch, "text")
    k = 420 / float(re.search(r'page width="([\d.]+)"', html).group(1))       # A3, points -> mm
    got = {m[4]: [float(v) * k for v in m[:4]]
           for m in re.findall(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([ZT]\w+)<', html)}
    boxes = [(t, b) for s in sh.symbols for f, t, b in s.texts if f == "Tag"] + [(t, b) for t, b, *_ in sh.texts]
    bad = 0
    for t, b in boxes:
        g = got.get(t)
        if not g:
            bad += 1
            print("MISSING", t)
            continue
        gv, pv = (g[3] - g[1]) > (g[2] - g[0]), (b.y1 - b.y0) > (b.x1 - b.x0)
        gc, pc = ((g[0] + g[2]) / 2, (g[1] + g[3]) / 2), ((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2)
        # pdftotext boxes are font-metric boxes, a little taller than the stroke glyphs: loose across the line
        along = abs(gc[1] - pc[1]) if gv else abs(gc[0] - pc[0])
        across = abs(gc[0] - pc[0]) if gv else abs(gc[1] - pc[1])
        if gv != pv or along > 0.8 or across > 0.9:
            bad += 1
            print(f"FAIL  {t}: KiCad {'V' if gv else 'H'} {[round(v, 1) for v in g]}  "
                  f"schlint {'V' if pv else 'H'} {[round(v, 1) for v in (b.x0, b.y0, b.x1, b.y1)]}")
    print(f"{len(boxes) - bad}/{len(boxes)} text boxes match KiCad's render")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
