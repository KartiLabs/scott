# scott: the Karti design agent

An AI hardware engineer that works alongside me, taking devices from idea through EVT, DVT and PVT to a
production plan. Built as a [Claude Code](https://claude.com/claude-code) plugin (`karti`): skills that
encode how Karti Labs works, plus tool servers that give the agent hands on KiCad (and later Fusion 360 and
parts data).

Named for my dad, Scott, a civil engineer.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design and roadmap.

## What's in v0.1

| Piece | What it does |
|---|---|
| `karti-hw` MCP server | `project_info`, `run_erc`, `run_drc`, `export_outputs`, `list_components` over kicad-cli |
| `karti-lifecycle` skill | The gate process, repo layout, and rules of engagement (branch → PR, Ty approves gates, public/private data) |
| `kicad-checks` skill | How to triage and fix ERC/DRC categories safely, with before/after proof |

## Install (each machine)

Needs KiCad 10 and Python 3.11+. In a Claude Code session:

```
/plugin marketplace add KartiLabs/scott
/plugin install karti@kartilabs
```

The first time the tools start, they create their own Python environment in `~/.cache/karti/hw-venv`
(takes about 10 seconds). Updates reinstall automatically.

## Develop

```bash
# end-to-end test over stdio, the same way Claude Code talks to the server
~/.cache/karti/hw-venv/bin/python tests/smoke_mcp.py ~/Documents/personal-repos/sage
```

MIT licensed.
