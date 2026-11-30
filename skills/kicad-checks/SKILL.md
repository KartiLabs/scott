---
name: kicad-checks
description: Run and triage KiCad ERC/DRC for a Karti Labs product with the karti-hw tools — reading the counts, deciding what is real vs cosmetic, fixing the common categories safely in KiCad 10 files, and proving the result with before/after numbers. Use when asked to check, clean up, or fix a schematic or board, when CI reports ERC/DRC problems, or before preparing a gate review.
---

# KiCad checks and triage

## Tools (karti-hw MCP server)

- `project_info(repo)`: resolve files from `karti.yml`, KiCad version
- `run_erc(repo, severity?, types?, limit, offset)`: totals by type plus a page of items with locations
- `run_drc(repo, section?, severity?, types?, ...)`: sections: `violations`, `unconnected_items`, `schematic_parity`
- `export_outputs(repo, outputs)`: pdf, bom, netlist, render-top, render-bottom → `<repo>/out/`
- `list_components(repo, reference_prefix?)`: placed parts with value, footprint, MPN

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
| `endpoint_off_grid` | Import used a different grid | Cosmetic; fix opportunistically while editing that area; document in gate doc |
| `lib_symbol_issues` | Symbols are embedded, not from a library | Expected until parts move to `KartiLabs/kicad-lib`; document, don't suppress |
| `net_conflict` (parity) | Board nets differ from schematic | Board must be updated from the schematic (Tools → Update PCB from Schematic in the GUI). Ask Ty to run it, or do it only with an approved approach. Don't hand-edit nets in the board file |
| `footprint_symbol_field_mismatch` | Fields differ between schematic and board | Resolved by Update PCB from Schematic |
| `unconnected_items` | Unrouted connections | Layout work, not a check fix |
| `malformed_courtyard` | Vendor footprint courtyard not a closed shape | Fix in the footprint library, then update footprints on the board |
| `solder_mask_bridge` | Mask web too thin between pads | Check fab capability; often expected for fine-pitch ICs (allow per footprint) |

## Editing KiCad 10 files safely

- Files are s-expressions. Keep parentheses balanced; preserve UUIDs; never renumber references by hand.
- After any file edit, re-run ERC/DRC. If kicad-cli fails to load the file, revert that edit.
- Schematic symbols carry `(instances (project "<name>" ...))`: don't rename the project.
- Large mechanical edits (placement, routing, zone fills) belong in the GUI or the KiCad IPC API, not in text.
