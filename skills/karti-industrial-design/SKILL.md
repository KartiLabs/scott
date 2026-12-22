---
name: karti-industrial-design
description: The Karti Labs industrial design language — form, color/material/finish (CMF), interaction (buttons, LEDs, sound), labeling, packaging, and the "open to extend" rules that let people build on our products. Use when designing or reviewing an enclosure's look and feel, choosing materials and finishes, placing buttons/LEDs/ports, writing product markings, or deciding how a product can be extended or repaired.
---

# Karti industrial design

Karti products should feel like they belong outside: calm, sturdy, honest about how they're made, and
pleasant to hold. They are open source, so they are also **designed to be opened, repaired and extended**.
Beauty never overrides manufacturability (see `karti-mechanical`). Good design here is cheap to make well.

## Form language

- **Ridgeline:** take shapes from the brand mark (a ridge drawn like a PCB trace, 45° facets, soft round
  ends). Use one strong gesture per product, not decoration everywhere.
- **Soft, not blobby:** generous outside radii (≥ 1.5 mm on handheld edges), crisp parting lines placed on
  purpose (on an edge or a step, never across a flat visible face).
- **Honest construction:** visible fasteners are allowed if they're standard and aligned; hide only what
  would look accidental.
- **Proportion:** pick the main dimensions from the PCB plus clearance plus wall, then round to a clean number.
  Don't invent volume.
- **Stable and grippy:** mounting and feet considered from the start (magnets, keyholes, tripod ¼-20, DIN
  rail, screw tabs).

## Color, material, finish (CMF)

| Role | Default | Notes |
|---|---|---|
| Main body | PC/ABS or ASA (outdoor/UV); prints in PETG/ASA, MJF PA12 | ASA for anything that lives outside |
| Colorways | Forest `#2F4A3A`, Mist `#F2EEE6`, Night `#1A2029` | Molded-in color; no paint |
| Accent | Ember `#C2602C` on one small part (button, LED ring, logo) | One accent per product |
| Texture | Light matte (MT-11010 / VDI 24–27 class) on visible faces | Needs more draft: ≥ 1.5–2° |
| Logo | Molded-in or laser-etched mark, never a sticker on the front | Debossed 0.2–0.3 mm |

Prototype prints should match the production colorway closely enough to judge the design.

## Interaction

- **Buttons:** one primary, clearly findable by touch; ≥ 0.8 mm travel; tactile; label by shape or icon.
  Long-press for anything destructive (reset).
- **LEDs:** one status LED by default. Calm white or Forest/Ember. Slow breathe = working, solid = ok,
  fast blink = needs attention. Document the states in `docs/ux/states.md`. Light pipes, no bare LEDs
  glaring through holes.
- **Sound:** off by default; if present, short and quiet.
- **Ports:** USB-C for power/data, oriented so the cable doesn't fight the mounting; strain relief considered.
- **Out of the box:** works with no app for the basic function; the app adds, never gates.

## Open to extend (part of the brand)

- Standard metric fasteners (M2.5 / M3 Torx or hex), one size per product when possible. No glue on
  anything a user might repair.
- Publish mounting patterns and a simple "accessory interface" (rail, M3 grid, or magnet pattern) in
  `mechanical/` with a drawing.
- Expose expansion as a documented header or pogo pads (I²C/Qwiic or UART + power) when it fits the product.
- Battery replaceable with a standard tool where safety and sealing allow.
- Put the repo URL (short form) on the inside of the enclosure.

## Markings and packaging

- Underside label area sized for: product name, model, input rating, FCC ID / IC (if applicable), CE/UKCA,
  WEEE bin, recycling codes, "Designed by Karti Labs", serial/QR. See `karti-compliance`.
- Plastic part ID moulded inside (`>PC+ABS<`, etc.).
- Packaging: minimal, recyclable paper, no plastic windows; the box shows the device, not adjectives.

## Appearance at the gates

Function passing a gate does not pass the appearance. Ty signs off both, so the agent brings both.

| Gate | What the agent brings | What Ty signs off |
|---|---|---|
| 01 Concept | An **ID concept sheet**: silhouette with at least one alternative, front/back/section views, mounting in use, CMF table, interaction states, and a line per visible feature naming the requirement or simulation that put it there | Silhouette, colourway, how it mounts and how it is used |
| 02 EVT | An **appearance model** printed in the chosen colourway, photographed at the house angles, graded on the `ID` rubric with confidence | The model in hand |
| 03 DVT | Production-intent parts: texture, colour match against the swatch, markings | Production appearance |

- Draw the concept from the parts and the simulations, not before them. A visible feature that no
  requirement explains is decoration. Say so, or remove it.
- Ty's sign-off is recorded in the gate doc in Ty's own words, with the date.
- Grade `ID` before Ty sees the work, as for every rubric dimension.

## Review checklist (attach to the enclosure PR)

1. Silhouette and proportions screenshot (`fusion_screenshot`), front + iso.
2. CMF table filled for every visible part.
3. Interaction table: every button, LED state, port, sound.
4. Parting line, gate and ejector locations shown not on visible faces.
5. Extendability: fasteners, accessory interface, repair path described.
6. Manufacturing review passed (`karti-mechanical` DFx + `karti-dfa-review`).
