---
name: karti-journal
description: Keep each Karti Labs project's public story up to date on karti.co — when and how to add a journal entry (gate, build, finding, release), produce current renders (KiCad 3D, Fusion screenshots) that become frames in the project's evolution view, record metrics and findings, update the project's phase/version, and leave Ty's personal note to Ty. Use after any gate review, board or enclosure revision, prototype build, notable finding, or platform release, and whenever asked to update the website or the project page.
---

# Project journal (karti.co)

The site tells each product's story as a **trail**: dated entries, each with what changed, what we found and
a render of the design at that moment. The renders play back as an animation of how the design evolved.
This is the most personal part of Karti Labs. Keep it honest and specific.

## Where things live (repo `KartiLabs/karti.co`, local `~/Documents/personal-repos/karti.co`)

- Project card and page: `src/content/projects/<codename>.md` (`phase:` for products, `status:`/`version:` for platform)
- Journal entries: `src/content/journal/<codename>/<YYYY-MM-DD>-<slug>.md`
- Renders for an entry: next to it, `src/content/journal/<codename>/<YYYY-MM-DD>-<view>.png`

## When to add an entry

| Kind | When |
|---|---|
| `gate` | A gate review is held (pass or not) |
| `build` | Boards or parts ordered/received, prototype assembled, major revision (rev A → rev B) |
| `finding` | Something learned that changed the design: a test result, a failure, a surprise |
| `release` | Platform version shipped (agent, fleet, ops) or firmware release |
| `note` | Ty wants to write something. Only Ty starts these |

## Entry format

```markdown
---
project: sage
date: 2026-12-14
title: Short, human title (what happened, not a ticket name)
kind: finding            # gate | build | finding | release | note
phase: evt               # products: current phase
version: "0.4"           # platform releases
renders:
  - src: ./2026-12-14-iso.png
    alt: What the image shows, specifically
metrics:                 # 2–4 numbers that tell the story; same names across entries so change is visible
  ERC errors: 0
  Unrouted connections: 41
findings:
  - One plain sentence per finding. Lead with the result.
---

(Ty's note goes here.)
```

## Renders: every entry for a product gets at least one

- Board: `kicad-cli pcb render --side bottom --rotate '-40,0,-30' --perspective --zoom 0.85 --quality high
  --background transparent --width 1600 --height 1100 -o <file> <board.kicad_pcb>` (repeat with `--side top`).
  Keep the **same camera** across entries so the evolution animation lines up frame to frame.
- Enclosure / assembly: `fusion_screenshot` (iso), and an exploded view when one exists.
- Transparent PNG, 1600×1100, under ~400 KB. Name `<date>-<view>.png`.

## Voice: the note is Ty's

- The body (below the frontmatter) is **Ty's personal note**. Never write it in Ty's voice without his
  approval. Draft facts in `findings` and `metrics`, then either leave the body empty or propose a draft note
  **in the PR description** for Ty to edit and approve.
- No marketing language. Specific beats grand.
- Privacy: no photos of Ty's daughter; no other family photos unless Ty approves each one; nothing about his
  father's story. No supplier prices, quotes or customer names.

## Updating phase and version

When Ty passes a gate, change `phase:` in `src/content/projects/<codename>.md` in the same PR as the gate entry.
Platform releases bump `version:`. Never mark a gate passed on your own.

## Publish

Branch → PR in `karti.co` → Ty merges → `npm run deploy` (or ask Ty). Check the project page and the evolution
scrubber after deploy.
