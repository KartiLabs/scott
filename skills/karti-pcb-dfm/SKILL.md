---
name: karti-pcb-dfm
description: PCB design-for-manufacture and design-for-assembly for Karti Labs boards built at JLCPCB or PCBWay — house fab rules (and the KiCad .kicad_dru that enforces them), stackup and impedance, panelization and fiducials, assembly-friendly placement, test points and programming access, and BOM sourcing against JLC assembly stock (basic vs extended parts). Use when laying out or reviewing a board, before ordering boards or assembly, when choosing parts, or when preparing the PCB section of an EVT/DVT gate review.
---

# PCB DFM / DFA

Design to the **cheapest standard tier** of both fabs. A board that only one fab can build, or that needs an
advanced tier, is an exception that must be written down with its reason and cost.

## House rules (enforced by KiCad)

Install `templates/hardware/karti.kicad_dru` (scott repo) next to the project as `<project>.kicad_dru`.
KiCad and `run_drc` pick it up automatically.

| Item | Karti default | Fab floor (don't design here without a reason) |
|---|---|---|
| Track / space | ≥ 0.15 mm preferred, 0.127 mm minimum | JLC ~0.09 mm (4–6L), PCBWay 0.1 mm |
| Via | 0.3 mm drill / 0.6 mm pad | 0.2 mm drill at both, often extra cost |
| Annular ring | ≥ 0.15 mm | ~0.13 mm |
| Hole to hole | ≥ 0.5 mm | PCBWay 0.45 (PTH) / 0.30 (via) |
| Copper to board edge | ≥ 0.5 mm | ~0.3–0.45 mm (V-cut needs more) |
| Silkscreen text | ≥ 1.0 mm tall, ≥ 0.15 mm stroke | JLC 6 mil stroke |
| Thickness / finish | 1.6 mm FR-4, HASL lead-free; ENIG when fine-pitch / QFN / BGA / edge contacts need it | |

Numbers were read from vendor and community pages on 2026-11-30. **Re-check the live JLCPCB and PCBWay
capability pages at each gate** and note the date in `docs/dfm/pcb.md`.

## Layout checklist

**Stackup & signal integrity**
- 4-layer (SIG / GND / PWR / SIG) is the default once there's a radio, a switching regulator or fast edges.
  2-layer only with an unbroken ground pour and a reason.
- Use the fab's published stackup when impedance matters (RF feed, USB), and compute widths from it.
- RF modules: follow the module datasheet keep-out exactly (no copper or traces under the antenna, board edge
  placement). Don't route anything under it.
- Switchers: tight hot loop, input cap at the pins, inductor close, feedback away from the switch node.

**Placement for assembly**
- All SMD on **one side** when possible (one setup fee, one stencil). Heavy and through-hole parts on the top side.
- Polarized parts in a consistent orientation; pin-1 marks visible after placement.
- ≥ 0.5 mm courtyard-to-courtyard for 0402/0603 passives; more around QFNs for rework.
- No parts within 3 mm of a V-score or 5 mm of a rail edge unless the panel has rails.
- Thermal relief on pads connected to planes (except where heat transfer is the point).
- Avoid via-in-pad unless the fab is filling/capping it (cost). Never leave open vias in fine-pitch pads.

**Placement checks DRC will not do for you**

DRC checks copper rules. It does **not** check that a part is on the board. On Sage it reported zero
problems while an IC had 14 pads hanging over the battery cut-out and two parts sat past a corner chamfer —
both unassemblable, both caught by eye on a render, neither by any tool.

- **Validate every pad against the real outline polygon**, chamfers, cut-outs and slots included. A
  rectangular approximation of the board is how parts end up past a chamfer.
- **Validate pre-placed and fixed parts too.** It is tempting to check only what an auto-placer moved;
  fixed parts are exactly the ones nobody re-checks.
- **Obstacle boxes must honour rotation**, and be aware that KiCad stores pad angles **absolutely**, not
  relative to the footprint — rotating a part in a script without rotating its pads produced 71 shorts
  before anyone noticed.
- **A board cut-out must be on `Edge.Cuts`.** On `Cmts.User` it looks right in the editor, passes DRC, and
  is fabricated solid.
- **Look at a render or plot before calling a layout done.** Both placement defects above were obvious in
  one picture and invisible in every numeric check.

**Parts the user has to touch**

A footprint models copper, courtyard and height. It models **nothing** about how a part is used. For
every part a person touches, check these against the *drawing*, never against the land pattern:

- **Actuation axis.** `SW_SPST_TL3342.kicad_mod`'s F.Fab is symmetric in both axes. The part is
  top-actuated; nothing in the file says so, and nothing in KiCad ever will. Three Sage controls were
  placed facing into the enclosure and every check passed.
- **Reach.** A side-mounted part must protrude past the board edge far enough to meet the wall, and not
  so far that it stands proud of the outer surface. Both limits, both checked. `check_fit.py` prints
  `J3: bottom edge, face +1.07 mm past the outline, 0.93 mm behind the enclosure face` — that is what a
  checked edge-mount looks like.
- **Pads in, body out.** The pads stay inside the outline; the body hangs off it. A connector drawing
  that carries a **"PCB Edge"** datum on its recommended layout is telling you exactly this.
- **Switch position vs contact.** Which end of a slider closes which contact is not in the symbol, the
  footprint, or usually the datasheet drawing. If you cannot establish it, **do not print it on the
  silkscreen.** A ship switch labelled backwards ships every unit dead. Mark it as a one-meter check at
  bring-up and leave the silk off.

**Unplated holes are not pads, and most checkers only look at pads**

Compare every **NPTH** in a land pattern against every pad, in both your own checks and the fab rules.
Two of Sage's parts put a part's own locating peg or mounting hole 0.175–0.194 mm from that part's own
ground pads — the manufacturer's pattern in both cases, so unfixable by moving anything, and worth one
question to the fab rather than two. House hole-clearance rules are usually written for *plated* holes;
say which you mean. The USB-C instance sat in the board for two revisions because the footprint checker
compared pads to pads; the switch instance was caught in the hour the part was chosen, by the same
checker after one afternoon's work.

**Panel & fiducials**
- Ask JLC/PCBWay to panelize for small boards, or panelize in KiCad with rails and mouse bites.
- 3 global fiducials (1 mm copper, 2 mm mask opening) on the panel or board; local fiducials near fine-pitch parts.
- Tooling holes on rails.

**Test & bring-up**
- Test point on every rail, every reset/boot/enable line, and every bus (I²C, SPI, UART): ≥ 1.0 mm pads,
  ≥ 2.54 mm pitch where a pogo fixture will land, all on one side.
- Programming/debug header or pogo pads (ESP32: UART TX/RX, EN, IO0, 3V3, GND) reachable with the
  enclosure partly assembled.
- Current-measurement option on the main rail (0 Ω or jumper) for battery-life testing.
- **Give every test point and jumper a FOOTPRINT in the schematic.** Obvious until it bites: a
  test point with an empty footprint field cannot be placed, and a board generator stops on the
  first one. On Sage that is why the layout still carried the imported placement and why its
  schematic-parity count was 154 — not a layout problem at all, 61 missing footprint fields.
  `TestPoint:TestPoint_Pad_D1.5mm` meets the >= 1.0 mm rule below; a rail jumper is an 0603.
- **At EVT, over-provision test points and jumpers deliberately.** They are nearly free at fab and they
  decide whether a bring-up surprise costs an afternoon or a board spin. Assume you will need to change
  filtering, terminations and bias networks on the bench.
- **Over-provision against a written rule, not by instinct.** "Add test points everywhere" produced six
  on Sage that were duplicates of a net already probed, or sat on a static level reachable at the part's
  own pad — and Ty, who had asked for the test points, was the one who noticed. Write the rule at the
  head of the table so the next one added has a test to pass: *a test point earns its place if the net
  is not already probed and the pad is not reachable at the part.* A rule in the source gets applied;
  a preference in a conversation gets forgotten and then over-applied.
- **An open-collector or open-drain output needs a pull-up to be a signal at all.** Sage's charger PG
  output ran to a single test point with no pull-up — a probe pad that can only ever float or sit low.
  When you add a test point to a status output, check what pulls it the other way.
- **Confirm in the netlist that each jumper is genuinely in series** — a 0R with both ends on the same net
  draws identically, passes every check, and interrupts nothing when lifted. Same for a test point that
  sits on a different net from the one its label claims. See `karti-schematic`.
- Board ID: name, revision (`rev A` → `rev B`), date code space, and QR/serial space on silkscreen.

## BOM and sourcing

- Prefer **JLC basic or preferred-extended parts** for passives and common ICs: no feeder fee on economic
  assembly. Each other extended part type adds a per-type fee (about $1.50–3 at last check). Every one of
  them must earn its place.
- Every IC: ≥ 2 sources or a pin-compatible alternate recorded in `docs/architecture/parts.md`; lifecycle
  "active"; stock > 10× the planned build.
- Standardize values: one 0.1 µF, one 1 µF, one 10 µF, a short list of resistors. Fewer line items means a
  cheaper, more reliable assembly.
- 0402 is the floor for hand rework; prefer 0603 where space allows on prototypes.
- Public BOM lists manufacturer + MPN only. Distributor part numbers and prices go to Karti Ops.

## Before ordering (paste into the PR)

1. `run_drc` with house rules: 0 errors, every warning explained.
2. `run_erc`: 0 errors.
3. Schematic parity clean (no `net_conflict`).
4. Gerbers + drill + pick-and-place + BOM exported from CI artifacts and opened in a Gerber viewer.
5. Board STEP checked against the enclosure (`karti-mechanical`).
6. Order **and** stencil decisions noted; Ty places the order.

Sources: https://jlcpcb.com/capabilities/pcb-capabilities · https://www.pcbway.com/capabilities.html ·
https://jlcpcb.com/help/article/pcb-assembly-price
