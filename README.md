# scott: the Karti design agent

An AI hardware engineer that works alongside me, taking devices from idea through EVT, DVT and PVT to a
production plan. Built as a [Claude Code](https://claude.com/claude-code) plugin (`karti`): skills that
encode how Karti Labs works, plus tool servers that give the agent hands on KiCad (and later Fusion 360 and
parts data).

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design and roadmap, and
**[docs/PLAYBOOK.md](docs/PLAYBOOK.md) for how to work with the agent day to day.**

## What's included

| Piece | What it does |
|---|---|
| `karti-hw` MCP server | KiCad: `project_info`, `run_erc`, `run_drc`, `lint_schematic`, `export_outputs`, `list_components` · Fusion: `fusion_status`, `fusion_parameters`, `fusion_set_parameters`, `fusion_run`, `fusion_export`, `fusion_screenshot` |
| `KartiFusion` Fusion add-in | Local, token-protected bridge the Fusion tools talk to (`fusion/KartiFusion`) |
| `karti-lifecycle` skill | The gate process, repo layout, and rules of engagement (branch → PR, Ty approves gates, public/private data) |
| `karti-mechanical` skill | Fusion workflow, required export set per process, tolerance policy, DFM/DFA checks |
| `karti-pcb-dfm` skill | House PCB rules (JLC/PCBWay standard tier), stackup, panel, test points, BOM sourcing, pre-order checklist |
| `karti-industrial-design` skill | Form language, CMF, interaction, open-to-extend rules, markings, packaging |
| `karti-dfa-review` skill | Scored assembly review (min-part test, timing, design efficiency, simplifications) |
| `karti-compliance` skill | FCC/ISED/CE/UKCA, modular radio approval, batteries (IEC 62133-2, UN 38.3), labels, compliance file |
| `templates/` | `hardware/karti.kicad_dru` house DRC rules · `mechanical/tolerances.yml` tolerance policy |
| `karti-ideation` skill | Standard product interview → brief, Concept package (PRD, environment spec, block diagram, power budget, parts, COGS) and idea-to-concept / first-design write-ups |
| `karti-journal` skill | Keeps each project's story on karti.co: entries, renders for the evolution view, phase/version |
| `kicad-checks` skill | How to triage and fix ERC/DRC categories safely, with before/after proof |
| `karti-schematic` skill | Drawing standard for a schematic a human can troubleshoot, symbol/pin verification, bench-rework test points and jumpers, and the checks ERC cannot do |

## Install (each machine)

Needs KiCad 10 and Python 3.11+. In a Claude Code session:

```
/plugin marketplace add KartiLabs/scott
/plugin install karti@kartilabs
```

Fusion add-in: link it into Fusion, then in Fusion open Utilities → Add-Ins → Scripts and Add-Ins, select
**KartiFusion**, click **Run**, and tick **Run on Startup**.

```bash
ln -sfn "$PWD/fusion/KartiFusion" "$HOME/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/KartiFusion"
```

The first time the tools start, they create their own Python environment in `~/.cache/karti/hw-venv`
(takes about 10 seconds). Updates reinstall automatically.

## Develop

```bash
# end-to-end test over stdio, the same way Claude Code talks to the server
~/.cache/karti/hw-venv/bin/python tests/smoke_mcp.py ~/Documents/personal-repos/sage
# schematic lint: every check proved in both directions (no KiCad needed)
~/.cache/karti/hw-venv/bin/python tests/test_schlint.py
# Fusion: needs Fusion open with KartiFusion running; works in a new scratch document
~/.cache/karti/hw-venv/bin/python tests/smoke_fusion.py /tmp/fusion-test
```

MIT licensed.
