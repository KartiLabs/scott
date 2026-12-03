# Karti design agent: architecture

**Goal:** an agent that works alongside Ty and carries a device from idea to a production plan:
requirements, electrical and mechanical design, DFM, test, build instructions and COGS. It follows the
Karti Labs lifecycle one gate at a time (Concept → EVT → DVT → PVT → Production) and works in lockstep with
Ty: the agent drafts, checks and records; Ty reviews and decides.

**Approach:** build on Claude Code rather than a custom agent framework. The agent is a Claude Code
**plugin** (`karti`) made of skills, tool servers and house rules. It runs the same way on every machine,
uses the strongest models as they ship, and Ty can watch and steer every step.

## Layers

```
┌──────────────────────────────────────────────────────────────┐
│  Process     skills/ — lifecycle gates, checklists, templates│
│              "how we work": branch → PR → CI → Ty approves   │
├──────────────────────────────────────────────────────────────┤
│  Knowledge   house rules, fab capabilities, kicad-lib parts  │
├──────────────────────────────────────────────────────────────┤
│  Tools       karti-hw MCP server                             │
│              KiCad: kicad-cli (checks, exports)              │
│                     IPC API (live board edits)       [next]  │
│                     schematic s-expr edits           [next]  │
│              Fusion 360: KartiFusion add-in bridge   [v0.1] │
│              Parts: DigiKey / Mouser / Nexar         [later] │
│              SolidWorks adapter (Windows)            [later] │
├──────────────────────────────────────────────────────────────┤
│  Record      each product repo (KartiLabs/<codename>)        │
│              git history + gate docs + CI artifacts          │
│  Private     Karti Ops: supplier BOMs, quotes, COGS  [later] │
└──────────────────────────────────────────────────────────────┘
```

## Fusion bridge

`fusion/KartiFusion` is a Fusion add-in (linked into Fusion's AddIns folder) that listens on
`127.0.0.1` with a per-user token (`~/.karti/fusion-bridge.json`, mode 600) and runs each request on Fusion's
main thread. Fusion must be open and signed in. Releases are exported into git; the cloud copy is the
working copy.

## Rules of engagement

1. **Everything goes through git.** The agent works on a branch, commits with clear messages, and opens a
   pull request. It never pushes to `main` and never merges.
2. **CI is the referee.** Every product repo runs ERC/DRC and builds outputs on each push. A change is only
   "done" when CI shows it improved (or didn't regress) the numbers.
3. **Gates belong to Ty.** The agent prepares gate reviews (`docs/gates/NN-*.md`) with evidence; Ty decides
   pass or fail. Ordering parts, boards or tooling is always Ty's action.
4. **Public vs private.** Product repos are public. Supplier names, prices, quotes and customer data never go
   in them. They belong in Karti Ops.
5. **One phase at a time.** No DVT work on a design that hasn't passed EVT.

## karti-hw tools (v0.1)

| Tool | What it does |
|---|---|
| `project_info` | Read a repo's `karti.yml`, resolve its KiCad files, report the KiCad version |
| `run_erc` | Run ERC; return counts by type plus the individual items (filterable) |
| `run_drc` | Run DRC with schematic parity; counts plus items (filterable) |
| `export_outputs` | Schematic PDF, BOM CSV, netlist, board renders into `<repo>/out/` |
| `list_components` | Every placed part: reference, value, footprint and fields |
| `lint_schematic` | Readability defects ERC cannot see: text on bodies, on text and under wires; power-symbol collisions; polarity; wrong block; rotation; frame coverage; signal flow; SHEET CONNECTIONS; missing values and ratings; capacitor voltage margin |
| `fusion_status` / `fusion_parameters` / `fusion_set_parameters` | Talk to Fusion through the KartiFusion add-in |
| `fusion_run` | Run Python inside Fusion to build or edit geometry |
| `fusion_export` / `fusion_screenshot` | STEP / 3MF / STL / F3D into `<repo>/mechanical/export/`; viewport images |

The tools only read the design and write to `<repo>/out/`. Edits to the design happen as normal file
changes in a branch, so every change is visible in the PR diff.

## Roadmap

1. **v0.1** (this): KiCad checks and exports as tools; lifecycle and ERC/DRC-triage skills. Proving ground:
   clear Sage's ERC errors and resync its board.
2. **v0.2:** schematic editing helpers (safe s-expression edits), KiCad IPC API for board work
   (placement, zones, routing assists), curated `KartiLabs/kicad-lib`.
3. **v0.3:** parts intelligence: availability, lifecycle, alternates, price breaks (needs distributor APIs).
4. **v0.4:** Fusion depth: enclosure from KiCad board STEP, drawings with title-block tolerances, automated
   DFx geometry checks, karti.co exploded-view pipeline.
5. **v0.5:** manufacturing pack: work instructions, test plans and fixtures, COGS roll-up into Karti Ops.

## Open decisions

- Default fab and assembly house(s); this sets the design rules.
- Distributor API accounts (DigiKey, Mouser and/or Nexar).
