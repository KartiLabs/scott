---
name: kicad-checks
description: Run and triage KiCad ERC/DRC for a Karti Labs product with the karti-hw tools — reading the counts, deciding what is real vs cosmetic, fixing the common categories safely in KiCad 10 files, and proving the result with before/after numbers. Use when asked to check, clean up, or fix a schematic or board, when CI reports ERC/DRC problems, or before preparing a gate review.
---

# KiCad checks and triage

> **ERC and DRC are hygiene metrics, not evidence.** A clean run says the rules that exist passed. On a
> real Karti board both were silent on a scrambled connector footprint, a reversed Schottky, two
> thermistors in parallel defeating a PMIC's thermal protection, a 0R jumper shorted across itself, and
> parts placed over a battery cut-out. Clearing ERC is the start of a review, never the end of one. For
> the independent checks that catch these, and for the drawing standard a sheet must meet, see
> **`karti-schematic`**.

## Tools (karti-hw MCP server)

- `project_info(repo)`: resolve files from `karti.yml`, KiCad version
- `run_erc(repo, severity?, types?, limit, offset)`: totals by type plus a page of items with locations
- `run_drc(repo, section?, severity?, types?, ...)`: sections: `violations`, `unconnected_items`, `schematic_parity`
- `export_outputs(repo, outputs)`: pdf, bom, netlist, render-top, render-bottom → `<repo>/out/`
- `list_components(repo, reference_prefix?)`: placed parts with value, footprint, MPN
- `lint_schematic(repo, checks?, limit)`: the readability defects ERC cannot see. Overlap in every class
  (symbols, text, wires, borders, pins, frame) as one count; polarity; parts in the wrong block; rotation; frame coverage; signal
  flow; SHEET CONNECTIONS; missing values and ratings; capacitor voltage margin. Report its counts beside
  ERC. See `karti-schematic` → *Rules from calibration round 1*

Reports are also saved to `<repo>/out/erc.json` / `drc.json` for scripting.

## Workflow

1. **Baseline.** Run ERC and DRC; note totals by type. Compare with the baseline in `docs/gates/`.
2. **Triage by type, highest risk first:** errors that change the circuit → parity (board ≠ schematic) →
   manufacturability (courtyards, mask bridges, clearance) → cosmetic (silk, off-grid).
3. **Inspect before fixing.** Page through items of one type (`types=[...]`, `limit`, `offset`). Read the
   relevant part of the `.kicad_sch` / `.kicad_pcb` around the reported location and the part's datasheet when
   the fix depends on the circuit.
4. **Fix one category per commit**, smallest correct change.
5. **Re-run and compare.** Report before → after per type in the PR. Never trade a fixed warning for a new error.

## Common categories

| Type | Usually means | Typical fix |
|---|---|---|
| `power_pin_not_driven` | A net with power inputs has no power output: often hidden power pins on imported symbols, or rails fed through connectors/regulators that ERC can't see | Add a `PWR_FLAG` on the rail where it's really driven (connector, regulator output, battery). Don't flag a rail that genuinely has no source; that's a real bug |
| `unresolved_variable` | Text like `${SOMETHING}` with no value (common after Altium import) | Define it in project text variables, or replace with plain text if it was an Altium parameter |
| `pin_not_connected` | An input or unspecified pin left floating | Connect it per the datasheet, or place a no-connect flag **only if the datasheet allows it floating** |
| `unconnected_wire_endpoint` | Dangling wire stubs | Delete stub or connect it; check it wasn't meant to join a net |
| `endpoint_off_grid` | Import used a different grid, **or** a generator used a step that isn't a grid multiple | Cosmetic in a hand-drawn import. In generated output it is a bug and reaches zero: snap the symbol *origin* (library pins are on-grid relative to it, so the pins and their wires follow). On one board a single `fx += 30.0` step produced all 63 remaining off-grid endpoints |
| `lib_symbol_issues` | Symbols are embedded and disagree with the library they came from | Not inherently permanent. Regenerating the library and the sheets from one source cleared 234 of these in a single pass. Document only what you cannot regenerate |
| `pin_to_pin` (Output ↔ Power output) | A `PWR_FLAG` was added to a rail that already has a driver, **or** a supply pin is typed `output` instead of `power_out` | Fix the pin type at the symbol; don't flag a rail that is genuinely driven. See the electrical-type table in `karti-schematic` |
| annotation warning on netlist export | A reference KiCad can't parse as prefix + number — e.g. `TP_VBUS` — makes the **whole schematic** count as unannotated | Rename to `TP1`, `TP2`…, put the meaning in the Value field. Easy to ignore and it undermines every reference-based tool |
| `multiple_net_names` | **Two nets have been merged into one.** KiCad reports this as a WARNING: "Both A and B are attached to the same items; A will be used in the netlist". It is a short. Every short this project has produced came through as a warning of this type or as `pin_to_pin` | Find the geometry that joined them - a wire endpoint on a foreign wire, a label and a power symbol at one coordinate, a part dropped on a rail. Never silence it |
| `net_conflict` (parity) | Board nets differ from schematic | Board must be updated from the schematic (Tools → Update PCB from Schematic in the GUI). Ask Ty to run it, or do it only with an approved approach. Don't hand-edit nets in the board file |
| `footprint_symbol_field_mismatch` | Fields differ between schematic and board | Resolved by Update PCB from Schematic |
| `unconnected_items` | Unrouted connections | Layout work, not a check fix |
| `malformed_courtyard` | Vendor footprint courtyard not a closed shape | Fix in the footprint library, then update footprints on the board |
| `solder_mask_bridge` | Mask web too thin between pads | Check fab capability; often expected for fine-pitch ICs (allow per footprint) |

## Before you call it clean

- **"0 errors" is not clean. Read the warnings.** KiCad grades a merged net as a *warning*
  (`multiple_net_names`, and sometimes `pin_to_pin`), so a schematic with two nets shorted together
  reports zero errors. Every short produced on this project - a 0R jumper across itself, a thermistor
  divider collapsed, `n_TS` into `n_TS_PANEL`, `n_BOOT` into `GND`, `GND` into `ADC_BATT` - showed up
  either as a warning or as nothing at all. Treat `multiple_net_names` as an error, and run the
  independent netlist check (`karti-schematic`) on every change rather than trusting the summary count.
- **Don't accept a warning class as permanent because an import produced it.** Off-grid endpoints,
  embedded-symbol issues and annotation warnings all reached zero on Sage once the sheets were generated
  from one source. "Document, don't suppress" applies to what you genuinely cannot fix, and shrinks as
  tooling improves — re-test the assumption rather than inheriting it.
- **A warning you leave must be explained in the gate doc**, with the reason, not just counted.
- **Run the independent checks too** (`karti-schematic`): netlist against the baseline, netlist against the
  design tables pin-for-pin, symbol pins against the datasheet. ERC does not look at any of these.
- **A generator that cannot do its job must say so.** The silkscreen placer on Sage moved a label off
  copper where it could, and where it could not it printed the label on the pad and returned normally.
  The only witness was a `silk_over_copper` warning in a report nobody reads line by line, and three
  labels sat on pads for two revisions. Any fallback path — "could not place", "no route found", "using
  the default" — must **name what it gave up on**, and ideally suggest the fix. Silence from a tool is
  not the same as success, and the cost of printing a line is nothing against the cost of not knowing.
- **Report the bad successes too, not only the failures.** The same placer, once it reported what it
  could not place, was still silent about what it moved **8.5 mm**: five labels had drifted far enough
  to name the part next door, including `SHIP` away from the only switch it describes. A search that
  "walks outward and takes the first clear spot" always succeeds and is often wrong. Put a threshold on
  the fallback and report anything past it. The defect that mattered — a battery `+`/`−` pair marking
  no pad at all on a three-pad connector — only became visible once the *successes* were printed.
- **A checker that knows only pads does not know where the parts are.** A silkscreen label can be clear
  of every pad and still sit inside the part's own body, which the 3D render shows and no clearance rule
  does. If you are testing whether something may occupy a spot, test it against **courtyards**, not pads.
- **Never approximate the board outline as a rectangle.** It has chamfers, cut-outs and slots, and the
  rectangle is always the larger shape, so the approximation only ever says *yes* when the answer is no.
  Sage hit this twice: parts past a corner chamfer, and then — in a different tool, months of work
  later — a silk placer offering a position 0.5 mm outside that same chamfer. Use the outline polygon.
- **Do not key an exception list on an identifier the tool can move.** A list of pads that needed hand
  routing was keyed on reference designators; one regeneration moved the wedged pad from R7 to R4 and
  the list silently stopped describing the board while still looking authoritative. Key on something
  stable, or replace the list with a **budget** — "at most four pads may fail this, and the build stops
  at five" — which stays true as the design moves.
- **A count of zero has to prove it could have counted something.** A readability checker on Sage
  reported *zero duplicate block titles* on a sheet that plainly carries two boxes titled `IC2 NOTE`.
  The regex that found text used a `[^(]*` gap to reach the coordinates, and that gap cannot cross
  `(exclude_from_sim no)` — so it matched **nothing at all**, and "nothing matched" and "nothing is
  wrong" print identically. Then the same check, repaired, still read zero, because titles are
  justified `left bottom` and sit on the **bottom** edge of their tab box while the code looked at the
  top. Two different silent zeros in one afternoon.
  So: any tool that parses a design file should compare its own yield against a naive count of the
  token in the raw text — `len(TEXT.findall(src))` against `src.count('(text "')` — and fail loudly
  when it is reading fewer items than the file contains. Every count it prints is otherwise a floor,
  not a measurement. Cheap to write, and it catches the whole class rather than the instance.
- **Measure HEAD yourself for the "before" number.** Quoting a number from earlier in the conversation is
  how a PR ends up with a before/after that nobody can reproduce.

## Accepting a violation turns it into a permanent hiding place

The moment a known error is *accepted* rather than *pending*, it stops being something everyone
remembers and becomes background. Eight permanent errors are eight places for a ninth to hide. So
acceptance has to come with enforcement, in the same change:

- **Before accepting anything, check what is actually gating that report.** On Sage nothing was:
  CI ran `kicad-cli pcb drc`, printed a table into the job summary and carried on, and the gate
  script only ever took the ERC JSON and the netlist. DRC had never failed a build. That was
  invisible for as long as the errors were temporary and few.
- **Write the acceptance as data the build reads, not as prose in a document.** A paragraph in a
  DFM doc cannot fail a pull request.
- **Match errors on type, part AND count.** A fifth violation of an accepted kind on an accepted
  part is still a new violation, and matching on type alone would swallow it.
- **Match warnings on type, not count.** Counts that track the part count or the via count drift
  on every commit, so exact numbers cry wolf and get switched off. The *set of kinds* is the thing
  worth freezing.
- **Fail on a STALE acceptance** — an entry that no longer matches anything. The board moved and
  the reason written there now describes something that is not on it. This is the same decay that
  turns a hand-maintained exception list into fiction, and it is silent in the direction that
  looks like success.
- **Give every entry a date, a person and a revisit point.** "Accepted for EVT, revisit at DVT" is
  checkable; "known issue" is not.
- **Say what the number does not cover.** A DRC count on a board with no poured copper is a floor,
  not a result: clearance violations cannot appear where there is no copper. Print that next to
  the count so nobody inherits the number as a clean bill of health.

And prove the guard fires before trusting it, on every path it claims to cover — a new kind, one
too many of an accepted kind, and an acceptance that has gone stale.

## Editing KiCad 10 files safely

- Files are s-expressions. Keep parentheses balanced; preserve UUIDs; never renumber references by hand.
- After any file edit, re-run ERC/DRC. If kicad-cli fails to load the file, revert that edit.
- Schematic symbols carry `(instances (project "<name>" ...))`: don't rename the project.
- Large mechanical edits (placement, routing, zone fills) belong in the GUI or the KiCad IPC API, not in text.
