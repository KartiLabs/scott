---
name: karti-dfa-review
description: Scored design-for-assembly review for a Karti Labs product (Boothroyd-Dewhurst style) — minimum-part-count analysis, per-part handling and insertion scoring, fastener and orientation rules, estimated assembly time, design-efficiency score, and a ranked list of simplifications. Use at Concept (rough), EVT and DVT gates, whenever an assembly or enclosure changes, or when asked how to make a product cheaper or faster to build.
---

# DFA review

Every part costs money twice: once to make and once to put in. The cheapest part is the one that isn't
there. Run this review on the full product (PCB assembly as one part, plus every mechanical item, fastener,
label, cable, battery, magnet, light pipe, gasket).

## Step 1: list the assembly

Build `docs/dfm/dfa.md` with one row per **item instance** in assembly order:

| # | Part | Qty | Function | Min-part? | Handling | Insertion | Est. s |
|---|---|---|---|---|---|---|---|

## Step 2: is it theoretically necessary? (min-part test)

A part must stay separate only if at least one is true:
1. It **moves** relative to the parts already assembled (a button, a hinge).
2. It must be a **different material** or isolated from them (gasket, insulator, conductor, magnet, battery).
3. It must be **separate for assembly or service** (otherwise the product can't be built or repaired, e.g.
   the battery door).

Everything else is a candidate to combine or eliminate. Fasteners, brackets, spacers and separate light
pipes usually fail the test.

## Step 3: score handling and insertion (relative seconds)

| | Easy (1–1.5 s) | Medium (2–4 s) | Hard (5–10+ s) |
|---|---|---|---|
| Handling | symmetric, no orientation, one hand | needs orientation, small (< 2 mm) or slippery | tangles, nests, needs tools/tweezers, fragile |
| Insertion | drops in, self-locating, no holding | needs alignment, held while fastened | screwing (≈ 5–8 s each), adhesive, cable routing, hidden/obstructed |

Snap fits ≈ 1.5–2 s; screw ≈ 6 s plus handling; connector mate ≈ 3–5 s; cable routing ≈ 8–15 s.

## Step 4: compute

- `N_min` = count of rows that pass the min-part test
- `T` = total estimated seconds
- **Design efficiency** `E = 3 × N_min / T` (3 s is the ideal time per part)

| E | Read |
|---|---|
| < 10 % | Over-built. Simplify before tooling |
| 10–25 % | Typical first design |
| 25–40 % | Good |
| > 40 % | Excellent for consumer electronics |

Targets: **EVT ≥ 20 %**, **DVT ≥ 30 %** (or a written reason). Record E and T in the gate doc each time.

## Step 5: simplify (rank by seconds saved × quantity)

Common wins:
- Replace screws with snaps or one captive screw; **one fastener type and length** per product.
- Combine bezel + light pipe + button into one 2-shot or living-hinge part where tooling allows.
- Board-to-board connectors instead of cables; no cable routing in final assembly.
- **Top-down assembly**: every part goes in from one direction, product never flipped.
- Self-locating features: chamfers, ribs, keyed bosses; asymmetric parts made obviously asymmetric
  (poka-yoke) or fully symmetric.
- PCB drops onto locating pins/bosses and is retained by the lid (no PCB screws if vibration allows).
- Labels moulded or laser-marked instead of applied.

## Output

`docs/dfm/dfa.md` with the table, `N_min`, `T`, `E`, the top 5 simplifications with estimated savings, and the
decision on each (accepted / rejected + why). Link it in the gate doc.
