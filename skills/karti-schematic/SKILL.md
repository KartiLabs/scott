---
name: karti-schematic
description: How to draw and review a Karti Labs schematic that a person can troubleshoot at the bench — the house drawing standard (discretes beside the resource they serve, labels only where a wire makes no sense), verifying symbol pins and electrical types against the datasheet before drawing anything, reference annotation rules KiCad enforces, designing for bench rework with real test points and series jumpers, and the independent checks that catch what ERC cannot see. Use when drawing, generating, redrawing, importing or reviewing a schematic, before a Concept or EVT gate, and whenever a schematic is described as messy or hard to read.
---

# Schematic design and review

A schematic is not a netlist with pictures. For the person at the bench with a meter, **the schematic is
the design**: it is how they decide where to probe, what to lift, and what to blame. A schematic that is
electrically correct and unreadable has failed at its job.

Correct and unreadable is not correct enough.

## The standard

These are rules, not preferences. A sheet that breaks one needs a stated reason.

1. **A discrete is drawn beside the resource it serves, and wired straight to that pin.**
   A decoupling capacitor sits at its IC's power pin. A pull-up sits at the pin it pulls. A feedback
   divider sits at the regulator. Someone tracing a fault must see which part belongs to which device
   **without reading net names**.

2. **A net label is for when a wire does not make sense.** A long run across the sheet, several pins
   arriving at the same place, a cross-sheet signal, a feedback path that would otherwise cross the
   drawing. The exception, never the default.

3. **Power rails use power symbols.** Not labels, not long wires. Positive up, ground down, so the
   vertical axis reads as potential.

4. **Signal flows left to right.** Inputs left, outputs right. Right-to-left is reserved for real feedback.

5. **Group by function, with whitespace between blocks.** Each block should be readable on its own.

6. **Nothing overlaps.** No component over a wire, no wire through a symbol, no label over a label.
   Orthogonal segments only. Overlap is not only ugly — two pins at one coordinate are one node to KiCad,
   so a sloppy sheet silently merges nets.

7. **Net names describe function** (`SPI_MOSI`, `EPD_XSTL`), never the pins they happen to land on.

### The acceptance test

Hand a sheet to someone who has not seen the board and ask: **which capacitor belongs to which IC pin?**
If they have to read net names to answer, the sheet has failed. Apply it before opening a PR.

## Before drawing: verify every symbol against the datasheet

Most schematic defects that survive to the bench are symbol defects, not wiring defects. They are
invisible to ERC because ERC checks the symbol you gave it, not the part you meant.

Check, for every symbol you author, import or pick from a library:

- **Pin numbers against the datasheet's pin table.** Count them. A symbol with the wrong pin count is a
  symbol for a different part.
- **Pin numbering convention.** It is not universal and it is not obvious. KiCad's `Device:D_Schottky`
  numbers **pin 1 = cathode, pin 2 = anode** — the reverse of several vendor libraries, which puts the
  diode in backwards with no warning from any tool. Connectors are worse: some vendors number sequentially
  along each row, others alternate across rows, and a vendor-supplied footprint can disagree with the
  vendor's own drawing.
- **Electrical types**, because they decide what ERC can see:

  | Type | Use for | Getting it wrong causes |
  |---|---|---|
  | `power_out` | A regulator, PMIC or supply output that sources a rail | A rail with no recognised driver, so `power_pin_not_driven` on everything downstream |
  | `output` | A logic or switching output — a switch node driving an inductor, a push-pull pin | Typed on a supply rail, a `PWR_FLAG` added to fix it then collides with it |
  | `power_in` | A supply pin that consumes a rail | — |
  | `passive` | Discretes, test points, mechanical pins | — |
  | `bidirectional` | Buses, I²C | — |
  | `open_collector` | Interrupt and status pins with external pull-ups | — |

  Rule of thumb: **does current leave this pin to feed a rail?** Then `power_out`, even if the datasheet
  calls it an output. A buffered bias supply (an e-paper PMIC's VCOM, for example) is a rail, not a signal.
- **Pins the datasheet lists as N/C**, and the thermal pad. Read what the datasheet says to connect the pad
  to; it is often *not* ground, and "unconnected" and "not internally connected" are different claims.

Record each verification where a reviewer can find it. A note of *where in the datasheet you read it*
(table, page) is worth more than the conclusion alone, because the next person can check you.

**Read the datasheet before assigning severity to a finding.** Calling N/C pins "unhandled" and labelling
it stop-ship wastes the engineer's attention and spends your credibility. Confirm, then classify.

## References must be annotatable

KiCad parses a reference as **prefix + number**. A descriptive reference with no number — `TP_VBUS`,
`JP_BOOT` — makes KiCad treat the **entire schematic** as unannotated. The netlist still exports, so the
only symptom is a warning that is easy to ignore while it quietly undermines every reference-based tool.

- Use `TP1`, `TP2`, `R12`, `JR3`. Put the meaning in the **Value** field, which KiCad shows on the sheet
  and which the silkscreen can carry.
- **Number test points explicitly in the source**, not by auto-assignment. Inserting one test point must
  not silently renumber every test point after it on a board that is already fabricated.

## Design for the bench

At EVT the goal is not elegance, it is **the ability to fix things without a respin**. Budget generously
for test points and jumpers; they are nearly free at fab and they decide whether a bring-up problem costs
an afternoon or a board revision.

- A test point on every rail, every chip-select, every bus, every status and control line, and spare GND
  points near the areas you will probe.
- A series jumper (0R) on each rail so it can be lifted, metered and current-measured in place.
- Jumpers around anything whose value you may want to change: filtering, terminations, bias networks.

**A jumper must be genuinely in series.** This is the defect to watch for, because it is invisible:

> A 0R jumper with **both pins on the same net** draws identically to a real one, passes ERC, and
> reconciles in a netlist diff. It is not a jumper — lifting it interrupts nothing.

The same applies to a jumper drawn as a stub hanging off a live rail while every load stays on that rail.
To be real, the source must feed one net (`VSYS_RAW`), the jumper must pass it to a second net (`VSYS`),
and **the loads must sit on the second net**. Check it in the exported netlist, not on the drawing — see
below.

**A test point must sit on the net its label claims.** A test point that lies is worse than no test point:
it sends the person with the meter the wrong way.

## Verification: what ERC cannot see

ERC clean means *the rules that exist* passed. It is a hygiene metric, not evidence. On a real Karti board,
ERC was silent on: a scrambled connector footprint, a reversed Schottky, two thermistors in parallel
overriding a PMIC's thermal protection, a jumper shorted across itself, and five PMIC pins absent from the
symbol. None of these is exotic; all of them reach the bench.

Run checks that compare the design against **an independent statement of intent**:

1. **Netlist against the previous baseline** (after an import or a redraw). Compare by connectivity, and
   keep an explicit list of declared changes so the diff means "nothing changed that I did not intend".
2. **Netlist against the design tables, pin for pin.** The diff above cannot do this: a declared-change
   wildcard hides a part on the wrong net, and canonicalising symmetric passives hides a part wired
   backwards. So check separately that every polarised and multi-pin connection matches the source of
   truth exactly, every test point sits on its declared net, and every jumper's two ends are on
   **different** nets.
3. **Symbol pin maps against the datasheet**, as above.

Where a check is worth running twice, make it a tool in `tools/` and run it in CI. Report before/after
numbers in the PR.

**Prove a guard fires before you trust its silence.** Reintroduce the fault it was written for and watch
it fail. "No problems found" from a guard that has never been exercised is indistinguishable from a guard
that cannot fail.

## Generating schematics

Generating a schematic from reviewable source (data tables rendered by a tool in `tools/`) is a good
pattern: the tables are what a human reviews, and the generator makes the KiCad file. It keeps the design
diffable and stops hand edits drifting from intent.

It comes with obligations:

- **The generator must satisfy the drawing standard above, not just connectivity.** A generator that
  attaches every pin to a label produces a correct, unreadable sheet. If it cannot place discretes against
  their owner pin and draw orthogonal wires, either teach it to or draw the sheet by hand and use the
  generator only to bootstrap symbols and connectivity.
- **Measure readability, don't eyeball it.** Count the discretes the placer failed to put beside the
  resource they serve and drive that number down. "Looks better" is not a review.
- **Never load design tables from cached bytecode.** Python reuses a `.pyc` when the source's mtime and
  size match; an edit that keeps the size and lands in the same second satisfies both, so a checker can
  silently verify the previous revision — and the stale result looks clean. Compile the source text.
- **A limitation you predict and ship is a choice, not a constraint.** If you can see the output will fail
  review, it is not ready, and writing the limitation down does not make it ready.

## Reviewing a schematic (checklist)

- [ ] Acceptance test above, on each sheet
- [ ] Every symbol's pins and electrical types verified against the datasheet, with the source noted
- [ ] References annotatable (`TP1`, not `TP_VBUS`); meaning in the Value field
- [ ] Every rail has a test point; every rail has a series jumper that is genuinely in series
- [ ] Netlist reconciled against the baseline, with declared changes listed
- [ ] Netlist checked pin-for-pin against the design tables
- [ ] ERC errors zero, every remaining warning explained in the gate doc rather than suppressed
- [ ] Nothing overlaps; no part reachable only through a label that should have been a wire
