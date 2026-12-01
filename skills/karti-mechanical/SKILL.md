---
name: karti-mechanical
description: Karti Labs mechanical design rules and the Fusion 360 tools: how to build and edit enclosures and parts through the KartiFusion bridge, which manufacturing files every part must ship with (3D-print AND injection-mold / CNC / sheet-metal ready), the tolerance policy (process defaults from JLC/PCBWay, tighten only with a written reason), and the DFM/DFA checks required before EVT and DVT. Use for any enclosure, bracket, housing, mechanical drawing, PCB-to-enclosure fit, tolerance, or manufacturability question in a KartiLabs product.
---

# Karti Labs mechanical design

Mechanical work is held to the same bar as the PCB: versioned, checked, and manufacturable. The goal is
cool open-source hardware that people still want to **buy**, so every part is designed for the cheapest
process that meets the requirement.

## Fusion tools (karti-hw → KartiFusion add-in)

- `fusion_status`: is Fusion open, signed in, which documents are open. **Call this first.**
- `fusion_parameters` / `fusion_set_parameters`: read and change user parameters (preferred way to edit)
- `fusion_run(code)`: Python inside Fusion (`adsk`, `app`, `design`, `root`); set `result` to return data
- `fusion_export(repo, formats)`: writes into `<repo>/mechanical/export/`
- `fusion_screenshot(path)`: viewport image for reviews and PRs

Working rules:
- **Drive designs with named user parameters** (`wall`, `pcb_clearance`, `boss_od`...). Comment each one.
  Routine changes should be parameter changes, not new features.
- Keep `fusion_run` scripts small, one logical change each, and report what changed. Never close or overwrite
  a document Ty has open with unsaved work; create new documents for experiments.
- Fusion files live in Autodesk's cloud; **git is the source of truth for releases**: export at every
  milestone and commit the exports with the change.
- Internal units are **cm** in the API. Convert carefully.

## Every part ships with every manufacturing output

| Part | Always in `mechanical/export/` |
|---|---|
| Plastic | `.3mf` (print-ready) **and** `.step` molding-ready version (draft, uniform walls, parting line noted) + drawing PDF |
| CNC metal/plastic | `.step` + drawing PDF (general tolerance, threads, finish, material) |
| Sheet metal | `.step` + flat pattern `.dxf` + drawing PDF |
| Assembly | assembly `.step` (feeds the website's exploded view), BOM of mechanical parts |

Print-only and mold-ready variants may differ (e.g. holes +0.2 to +0.3 mm for printing). Keep both as
configurations/parameters of the same design, not two unrelated models.

## Tolerances: loose by default

Use `<repo>/mechanical/tolerances.yml` (template: `templates/mechanical/tolerances.yml` in the scott repo).
- Design to the **process defaults**: CNC ISO 2768-mK; JLC3DP SLA ±0.2 mm, MJF/FDM ±0.3 mm (within 100 mm);
  molding per ISO 20457 confirmed with the molder.
- **Any tighter tolerance must be added to `exceptions` with the feature, the value, why, and the cost
  impact.** If you can't state why, it isn't tight.
- Every drawing's title block: "Unless otherwise specified: ISO 2768-mK" (or the process default).
- Prefer design solutions over tolerances: clearance holes and slots, float, compliant features, datum
  features that are machined in the same setup.

## DFx checks (required at EVT and DVT gates; report in the PR and in `docs/dfm/`)

**Molding:** draft ≥ 1° (more on textured/deep faces) · nominal wall ~2 mm, variation ≤ ±25 % · ribs 50–60 %
of wall · bosses cored, wall ~60 % · inside radii ≥ 0.5 × wall · no undercuts without a stated side-action
or snap-fit strategy · gate/ejector/parting line considered.
**CNC:** inside corner radii ≥ cutter radius (aim ≥ 1/3 pocket depth) · pocket depth ≤ 4 × width · minimize
setups · standard thread sizes and lengths · avoid thin walls < 0.8 mm (metal) / 1.5 mm (plastic).
**Printing:** wall ≥ 1.2 mm (SLA/MJF), avoid unsupported overhangs for FDM, escape holes for hollow resin parts.
**Assembly (DFA):** fewer parts and fasteners (one fastener type per product if possible) · assembly from one
direction · self-locating features · poka-yoke (parts can't go in wrong) · cable/connector access · service access.
**PCB fit:** board outline, mounting holes, connector cutouts, keep-outs and component heights checked
against the KiCad board (export the board STEP with `kicad-cli pcb export step`) on every change.

## Checking fit: do not trust interference analysis alone

On Sage, eight 9.5 mm magnet-boss tubes ran from the back plate straight **through** the e-paper panel and
the PCB — a two-sided extrude that started at the sketch plane instead of the parting line.
**Fusion's interference analysis reported zero overlaps the whole time**, across repeated runs. The defect
was also visible as rings in two rounds of renders and was twice written off as a transparency artefact.

- **Check bounding-box separation per body**, as an independent test: nothing in the back-plate group may
  reach forward of the parting line, nothing in the front group behind it. Assert it in a script and run it
  on every change, rather than reading an interference dialog.
- **Verify a two-sided extrude's start plane**, not just its distance.
- **When a render looks wrong, check the geometry before deciding it is a rendering artefact.** Two
  dismissals cost a day here.
- A tool returning "no interference" is evidence that *that check* passed, not that the assembly is right.
  Every checker has a blind spot and the blind spot is invisible from inside the tool.

## Website

Commit the assembly STEP to `mechanical/export/`. The karti.co exploded-view pipeline (CI converts the STEP
into an interactive viewer on the product page) is on the roadmap. Until it lands, attach a
`fusion_screenshot` to PRs. Keep components named meaningfully (`top_shell`, `pcb`, `battery`): those names
appear in the viewer.
