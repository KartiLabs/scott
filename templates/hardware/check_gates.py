"""The checks that must pass before a schematic change is reviewable. Exits non-zero.

TEMPLATE - copy to <repo>/tools/check_gates.py. It assumes the reviewable-source pattern:
design tables under hardware/design/, a generator at tools/gen_schematic.py with
deterministic UUIDs, and the verify_netlist.py / check_sheet.py independent checks.

These are the ones that have actually caught defects on this project, and none of them is
ERC's error count. Every short produced here so far - a 0R jumper across itself, a collapsed
thermistor divider, n_TS into n_TS_PANEL, n_BOOT into GND, GND into ADC_BATT - was either
invisible to ERC or reported by it as a WARNING, under a summary line reading zero errors.

Usage:  python3 -I tools/check_gates.py out/erc.json out/sage.net
"""
import json
import subprocess
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ERC severities KiCad calls warnings that are really errors for us. A merged net is a short,
# whatever the report grades it.
FATAL_WARNINGS = {'multiple_net_names'}


def main():
    erc_path, net_path = sys.argv[1], sys.argv[2]
    fails = []

    # 1. The committed sheets must match the design tables. UUIDs are deterministic, so a
    #    regeneration with no source change is a byte-for-byte no-op; anything else means the
    #    .kicad_sch was hand-edited or the tables moved without the drawing being rebuilt.
    #    Hash the files, do not read git status: a sheet that was ALREADY modified shows the
    #    same status line before and after, so the drift would go unnoticed.
    def sheet_hashes():
        import hashlib
        hw = os.path.join(ROOT, 'hardware')
        return {f: hashlib.sha256(open(os.path.join(hw, f), 'rb').read()).hexdigest()
                for f in sorted(os.listdir(hw)) if f.endswith('.kicad_sch')}

    before = sheet_hashes()
    gen = subprocess.run([sys.executable, '-I', 'tools/gen_schematic.py'],
                         cwd=ROOT, capture_output=True, text=True)
    if gen.returncode != 0:
        # Without this the gate is blind in the worst way: a generator that CRASHES leaves
        # the sheets untouched, which looks exactly like "no drift". That is how a
        # hard-coded macOS library path passed this check on the laptop and in CI.
        fails.append('tools/gen_schematic.py failed to run:\n'
                     + (gen.stderr or gen.stdout).strip()[-800:])
    changed = [f for f, h in sheet_hashes().items() if before.get(f) != h]
    if changed:
        fails.append('these sheets do not match the design tables - regenerating changed '
                     'them, so they were hand-edited or the tables moved without a rebuild: '
                     + ', '.join(changed))

    # 1b. And prove the output does not depend on WHEN it was generated. A title-block date
    #     taken from the clock made every regeneration a diff, and the drift check above
    #     only noticed once the day rolled over - it passed on the laptop and failed in CI
    #     four hours later. Generate again in a timezone a day ahead and compare.
    mid = sheet_hashes()
    env = dict(os.environ, TZ='Pacific/Kiritimati')       # UTC+14
    subprocess.run([sys.executable, '-I', 'tools/gen_schematic.py'],
                   cwd=ROOT, capture_output=True, text=True, env=env)
    moved = [f for f, h in sheet_hashes().items() if mid.get(f) != h]
    if moved:
        fails.append('the generated sheets change with the CLOCK, so they can never match '
                     'what is committed: ' + ', '.join(moved)
                     + '. A drawing date is a revision date, not the time of the run.')

    # 2. ERC, with merged nets treated as errors rather than warnings.
    erc = json.load(open(os.path.join(ROOT, erc_path)))
    bad = [v for s in erc.get('sheets', []) for v in s.get('violations', [])
           if v['severity'] == 'error' or v['type'] in FATAL_WARNINGS]
    for v in bad:
        fails.append(f"ERC {v['severity']} {v['type']}: {v.get('description', '')[:120]}")

    # 3. The netlist against the design tables, pin for pin. This is the check that has found
    #    what ERC did not.
    r = subprocess.run([sys.executable, '-I', 'tools/verify_netlist.py', net_path],
                       cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0 or 'netlist matches the design tables' not in r.stdout:
        fails.append('netlist does not match the design tables:\n' + r.stdout.strip())

    # 4. Each design table's own self-consistency.
    design = os.path.join(ROOT, 'hardware/design')
    for f in sorted(os.listdir(design)):
        if not f.startswith('sheet'):
            continue
        r = subprocess.run([sys.executable, '-I', 'tools/check_sheet.py',
                            f'hardware/design/{f}'], cwd=ROOT, capture_output=True, text=True)
        if 'problems: 0' not in r.stdout:
            fails.append(f'{f}: ' + r.stdout.strip().splitlines()[-1])

    # 5. The drawing-quality numbers the generator reports. These are the ones worth zero;
    #    "parts not adjacent to their pin" deliberately is not among them.
    r = subprocess.run([sys.executable, '-I', 'tools/gen_schematic.py'],
                       cwd=ROOT, capture_output=True, text=True)
    for line in r.stdout.splitlines():
        if 'runs off the' in line or 'hiding a short' in line:
            fails.append(line.strip().lstrip('! '))
        if "block boxes that overlap" in line:
            n = int(line.split(':')[1].split()[0])
            if n:
                fails.append(f'{n} block boxes overlap another block box')

    if fails:
        print('FAILED\n')
        for f in fails:
            print(f'  - {f}')
        return 1
    print('all schematic gates passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
