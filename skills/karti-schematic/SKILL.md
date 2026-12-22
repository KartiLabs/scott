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

1. **A discrete is drawn inside the block of the resource it serves.** A pull-up sits at the pin it
   pulls; a feedback divider sits at its regulator; a snubber sits at its switch. Someone tracing a
   fault must see which part belongs to which device **without reading net names**.
   *Beside the block, not jammed against the pin.* On a large IC the bulk decoupling goes in its own
   block as a capacitor comb (see **Sheet composition**) — crowding thirty capacitors around a 48-pin
   symbol is how a sheet becomes unreadable, and an auto-placer told to put every part against its own
   pin will do exactly that.

2. **A net label is for when a wire does not make sense.** A long run across the sheet, several pins
   arriving at the same place, a cross-sheet signal, a feedback path that would otherwise cross the
   drawing. The exception, never the default.

3. **Power rails use power symbols.** Not labels, not long wires. Positive up, ground down, so the
   vertical axis reads as potential.

4. **Signal flows left to right.** Inputs left, outputs right. Right-to-left is reserved for real feedback.

5. **The sheet is a grid of titled functional blocks**, each readable on its own, with whitespace
   between them. Blocks are the unit of composition — see **Sheet composition** below.

6. **Nothing overlaps, and no wire is ever drawn at an angle.** No component over a wire, no wire
   through a symbol, no text over text, no wire through text. Orthogonal segments only — rotate a
   component if that is what it takes; a sloped wire cannot be followed where it crosses others and
   it means nothing on a board. Overlap is not only ugly: two pins at one coordinate are one node to
   KiCad, so a sloppy sheet silently merges nets.
   **A reviewer must be able to read a designator and a value beside every part.** That is the bar a
   sheet is handed over at, so measure it: diagonal wires, text-on-text and wire-through-text, each
   to zero. A generator should refuse to emit a diagonal at all rather than rely on its callers.

7. **Net names describe function** (`SPI_MOSI`, `EPD_XSTL`), never the pins they happen to land on.

### The acceptance test

Two questions, both asked of someone who has not seen the board, before opening a PR:

1. **Which capacitor belongs to which IC?** If they have to read net names to answer, the sheet fails.
2. **Point at the blocks and name what each one does.** If the sheet has no visible blocks to point at,
   it fails — however clean its wiring is.

Then look at the sheet from across the room. Composition is visible at that distance and crowding is the
only thing you will see. *Cleanliness is next to godliness*: a sheet is a document people work from under
pressure, and a crowded one costs bench time every time it is opened.

## Sheet composition: the house style

A Karti schematic is **a grid of titled functional blocks that fills its frame**. This is the house
drawing style; match it. Composition is the difference between a sheet that is correct and a sheet
someone can work from, and it is almost entirely what a reviewer reacts to.

**Blocks**
- Every functional block carries a **title in a bordered bar** above it: `RECTIFIER`, `5V BUCK REG.`,
  `BATTERY PMIC`, `USB-C`, `LEVEL SHIFTING`. A block with no name is a block with no reason to exist.
- **The border is never narrower than its own title bar.** A short circuit with a long name - a
  4-pin header and one capacitor under `UART HEADER` - leaves the bar hanging past the border, so
  the thing meant to contain the block is the thing sticking out of it. Size the box to
  `max(content, title bar)`, and measure the block's footprint with the bar included.
- **A block's border encloses everything in the block**, its ground symbols, net labels and wires
  included - not just its symbols. Decide membership when each item is *drawn*; inferring it later
  from a netlist or an ownership map leaves every box cutting off its own grounds.
- Blocks **tile the whole sheet** in a loose grid, roughly three columns, with even whitespace between
  them. A sheet whose content sits in a band at the top with half the page empty is not composed; it is
  packed. Pick the sheet size that the content fills — do not spread one block over A2.
- **Split by block count, not by part count.** Six to ten blocks is a sheet. Two blocks and a lot of
  empty paper is half a sheet, and it should be merged with its neighbour — particularly when the two
  are one chain, e.g. a PMIC and the connector its rails feed.

**Inside a block**
- A **large IC is drawn with short pin stubs and net labels only.** No discretes crowded against its
  pins. Pin numbers outside the body at the pin end, pin names inside.
- **Bulk decoupling for a large IC goes in its own block as a comb**: one horizontal row of capacitors,
  a common rail wire across the top, a common ground wire across the bottom, values stacked under each
  designator. Ten capacitors drawn this way are read at a glance; ten scattered around an IC are not.
- **Repeated identical circuits are tiled on a regular pitch** (level shifters, FET buffers, filters),
  same orientation, aligned rows and columns. Regularity is what makes repetition readable.
- Component text is stacked beside the part: **designator, value, rating** — `C21 / 100V / 100nF`.

**Across the sheet**
- Nets entering or leaving a block use **directional port pennants** on the block edge, not bare labels
  floating in space.
- Ground symbols are **repeated wherever ground is needed**, pointing down. Never a ground bus.
- A sheet carries a **`SHEET CONNECTIONS` block** listing every cross-sheet net with where it goes
  (`System[5C], MCU[3D]`), so a reader can follow a signal off the page without searching.
- **Design intent is written on the drawing** in a note box: `1 A output, passives optimised for 34 V
  input`, `I2C address 6BH`, `Vout = 3.328 V, RFBT = RFBB x (Vout - 0.8 / 0.8)`. The reason a value was
  chosen belongs next to the value. Keep each one short and sourced, and put the layout traps there
  above all - `the thermal pad is PBKG, connect to VN, do NOT connect to ground` is worth more on the
  sheet than in any document. Design tables usually already carry this reasoning in comments; it is
  worth nothing there to someone reading the PDF at the bench.
  Generating them: a note joins the box of the block it explains, so the test for a slot is whether
  the **grown** box is still clear of the other blocks - testing the note's own patch alone puts two
  borders through each other. Where nothing fits beside the block, collect the note into one
  `DESIGN NOTES` panel rather than dropping it; a note a reader has to cross-reference still beats a
  note that exists only in the source. If even that will not fit, say which note by name.
- Title block bottom-right: company, project, sheet name, file, revision, date, licence,
  `Sheet N of M` — and the company's logo if the product has one (see rule 5 in
  `karti-lifecycle`: the asset belongs to the repo, never to the agent; ask once if there
  isn't one, and say in the output whether the drawing got a logo or the name as text).
  Generate the frame as a `.kicad_wks` and point **both** the schematic and the board at it, so
  there is one file to change. A logo goes in as `pngdata`, which is **space-separated hex** in
  `(data "...")` lines — not base64. Written as base64 the bitmap silently fails to draw: the
  frame renders, the cell is simply empty, and nothing reports it. Plot the board with
  `--include-border-title` or you will not see the frame at all. Reserve its rectangle in any generator: a title block larger than
  KiCad's default is invisible to a placer, which will lay blocks straight over it.

**What this means for a generator**

A generator cannot discover this composition, and it should not try. Searching for free space around
each pin produces a correct, crowded sheet and then a bank of parts labelled "did not fit" — which is a
placer announcing on the drawing that it failed.

- **Make the composition explicit data**, reviewed like the netlist: each sheet declares its blocks,
  each block its title, its members and which idiom draws it (`ic_with_labels`, `cap_comb`, `tiled`,
  `network`, `connector`). The generator renders that composition; it does not invent one.
- **Stacked pins are one node, and you wire them once.** Several stock KiCad symbols put
  multiple pins at a single coordinate deliberately: `USB_C_Receptacle_USB2.0_16P` stacks its four
  grounds at one point and its four shield pins at another, and module symbols do it with their
  ground pins. A generator that draws a terminator per pin lays four identical wires and four
  ground symbols on top of each other. Draw the first pin at each coordinate, skip the rest - and
  if two pins at one coordinate carry **different** nets, stop and report it: that is a short the
  symbol is hiding, and nothing downstream will see it.
- **A power symbol needs clearance, and the stub that reaches it needs to be safe.** GND draws
  downward from its pin and every other rail draws upward, so whichever way the stub runs, one of
  the two always draws back *toward* the part - the pennant prints over the part's own pin line.
  Make the depth a rule, not a search: one grid step, two when the graphic would draw backwards.
  Never drop the symbol straight onto the pin. Where a search is needed anyway, bound it by a
  wire-safety check, because a longer stub is a longer wire and a wire ENDPOINT landing on a
  foreign wire is a T; lengthening these stubs without that check merged GND into an ADC net.
- **A power symbol's net name takes space too.** Drawn above-left of the pennant it runs back
  through the part the symbol hangs from - `3V3_NAND` printed across its own pull-up. Put it beside
  the pennant, reserve that text, and make the column pitch wide enough for it: at three grid steps
  one column's rail name ran across the next column's part.
- **Nothing that is only a formality should decide a sheet's height.** The PWR_FLAG strip is one row
  of symbols that says nothing about the circuit; hung below everything drawn, it fell off the page
  as soon as the blocks above it grew. Reference panels - cross-reference tables, flag strips, notes
  - go in leftover space, and report by name when there is none.
- **Measure a reserved row by what it draws, not by its pitch.** A row pitch includes the *next*
  row's lead-in. Using it to find where a block ends reserves space nothing occupies, and the next
  thing starts below the hole.
- **Render idioms, do not search.** A capacitor comb is drawn by formula. Regular geometry is what
  reads as drawn by a person, and it is also what makes the output stable between runs.
- **A part with no block is a hard error**, not a leftover bank. If the generator cannot place it, the
  composition is wrong and a human must fix the composition.
- **Short wire, or a label. Never a long wire.** Cap how far a part may sit from the pin it serves
  (~35 mm worked on an A2 sheet). Past that the wire crosses several others and cannot be followed by
  eye, which is the whole point of drawing the part beside its pin; the part belongs in its block's
  labelled group instead, where the reader follows a net *name*. On one sheet this took the worst run
  from 114 mm to 23 mm.
- **A block's footprint needs two passes.** It must include its decoupling comb *and* whatever fell back
  to its labelled group - and whether a part fits beside its pin is only settled by trying. Run the
  placement once to learn the fallbacks, then pack with the real footprints. One pass cannot know this,
  and a block that under-reserves gets the next block packed on top of it.
- **A free-space test must use the part's REAL extent**, including where its pin terminators, power
  symbols and labels will go, and it must *reserve* that extent afterwards. A fixed-size test on a fixed
  pitch works until a part is wider than the pitch: a 12 mm switch with horizontal pins put its
  terminator on its neighbour's, and a ground symbol and a `n_BOOT` label landed on the same point.
- **Anything laid on a strict grid with no per-item test needs its whole rectangle checked first.** A
  test-point table placed beside the last block dropped a probe onto a switch's node. Either test every
  item as you place it, or test the block of them before you place any.
- **Obstacle tests only know what you told them.** A test that consults symbols and wires does not know
  about block borders, which are usually computed afterwards - so a gap *inside* a block looks free.
  Compute the borders before you place anything into the gaps between them.
- **Never print the same fact twice in the same place.** A test point's Value is the net it probes
  and the label beside it says the same thing at the same coordinate — 35 of them printed on top of
  each other. Keep the label, which is what attaches it to the net, and hide the duplicate; it still
  reaches the BOM and the silkscreen, which is where it was wanted.
- **A panel or note must RESERVE its rectangle.** Text and rectangles reserve nothing by themselves,
  so two notes on one block were drawn superimposed and illegible. Growing the owner block's bounds
  is no protection either, because a slot search skips its own block by design.
- **A note gets its own titled box, not a seat inside its owner's.** Folding it in makes that box the
  union of the two: one PMIC's border grew until the panel connector and the I/O expander were inside
  it, which tells a reader those circuits are part of the PMIC.
- **Derive a border's rectangle in exactly one place.** It is wider than its content whenever the
  title is longer — and every validator that re-derived that geometry forgot the title and placed its
  panel through a neighbour's border. One function, used by the border code and by everything that
  has to avoid one. The same goes for a strip's cell geometry: share it between the placer and the
  validator or they drift.
- **Text occupies space, and you have to estimate it the way the renderer draws it.** KiCad's schematic
  font runs about 1.5 mm per character at size 1.6; a 1.15 estimate put a table's second column on top
  of its first. Every pitch must also be a grid multiple - 4.4 mm snapped to alternating 2.54 and 5.08
  steps and the rows came out in uneven pairs.
- **Do not optimise "parts adjacent to their pin".** That metric is satisfied perfectly by the sheet
  nobody can read. Measure overlaps, measure that every part is in a declared block, and then look at
  the drawing.

## Readability is a number, and the generator owns it

The house style above says what a good sheet looks like. These are the numbers that decide whether
it *is* one. Put them in a checker on day one — "looks better" is not a review, and a style rule
nobody measures is a style rule the generator quietly ignores.

- **Stacked net labels get 3.81 mm centres, never 2.54.** On Sage, 90 label pairs across three
  sheets sat at exactly 2.54 mm — the grid pitch — and at 1.27 mm text height that leaves no white
  between rows. A 23-pin module ended up with two vertical smears of text where its pin names should
  be. Every one of the 90 was at the same spacing, so this is one constant in the generator, not a
  scatter of near-misses: it is the cheapest large readability win available and it is worth doing
  before any layout work.
- **The frame wants 55–80 % coverage.** Below that the reader's eye travels further than the circuit
  does; above it the blocks stop reading as separate. Sage's three sheets measured 29 %, 34 % and
  38 % — two thirds blank — *while their contents were crowded*. That combination is the signature
  of a generator that spaces tightly within a block and loosely between blocks, which is backwards,
  and it is a much better diagnostic than either number alone.
- **A block box is its contents plus one grid unit, derived — never chosen and then filled.** Both
  errors are real: boxes too narrow for their titles, and a `PWR_FLAG` box 100 mm wide holding two
  items.
- **No two blocks on a sheet share a title**, no label on the drawing carries an internal prefix
  (`n_CC1` and `CC1` must not both appear to a reader), and a note box has **one** border, not a
  title bar plus an inner rectangle.
- **Make the quality metric a ratchet, not a report.** Write today's counts into the checker as a
  baseline; a count going **up** fails as a regression, and a count going **down** also fails, with
  instructions to write the better number in. A report nobody must act on rots — nothing has to read
  it, so nothing does. A ratchet cannot rot, it is green the day it lands, and every improvement is
  locked in instead of being given back the next time someone touches the generator.

## Nothing overlaps anything, and overlap is ONE measurement

Ty's standing rule: *"there shouldn't be overlap on any of the sheets between components,
nets, labels, wires/traces, notes, designators, ohms/capacitance/inductance values, etc. the
overlap is what is killing the cleanliness of the schematic."*

**Measure it as one thing.** Sage measured overlap in three separate places that each knew about
two kinds of object — symbol/symbol in one, text/text and wire/text in another, block/block in a
third — and the three added up to 13. One pass over one registry of everything drawn scored the
same sheets at **77**. The drawing had not changed; four of the seven classes had nobody looking at
them. Enumerate the classes explicitly, in one tuple, so a class nobody measures is obvious from
reading the list rather than from reading the code:

`symbol/symbol · symbol/text · text/text · wire/symbol · wire/text · wire/wire · border/content ·
border/border · pin/pin · content/frame`

`lint_schematic`'s `overlap` check is that tuple (`OVERLAP_CLASSES` in karti-hw). It returns one
count plus `overlap_by_class`. **Every class gates at zero.** Ty: "overlap in a schematic is just bad
news." Power symbols are symbols like any other, so a GND symbol with a wire run through it is
`wire/symbol`, and one dropped straight onto a pin is `pin/pin`. On Sage the totals were 175 (import),
106 (generator), **43 (Ty's hand pass)** and 108 (today).

**A wire never enters a symbol except at a pin.** Sage's generator brought the anode-side wire of
D1 and D2 (the EPD PMIC's B5819Ws) and of the status LED to the *middle* of the diode, then ran it
along the body to a pin. The diode then reads as shorted and its direction can't be read. That was
Ty's "diode orientation on EPD PMIC". It is `wire/symbol`, and a generator should refuse to emit it.

The class that is always missing is **text on a symbol body** — a value or pin name printed across
the part it belongs to. It is the defect a reviewer notices first and the one no tool catches,
because text-vs-text and symbol-vs-symbol both miss it.

- **Wire-on-wire is the only overlap that can be legitimate**, and only as a *crossing*. Two nets
  meeting at a point is ordinary drawing and KiCad does not join them. A shared **span** is the same
  copper drawn twice: it hides which net a segment belongs to, and on Sage it left a 2.54 mm stub
  poking out of a power symbol that read, correctly, as a broken connection to the person looking at
  it. Count spans, ignore crossings, and drop a segment already covered by one on the same net and
  line — in both directions, or the case where the longer one is drawn second survives.
- **Test what gets drawn, not the glyph.** A power symbol's free-space test covered its 3.4 mm
  graphic and not the rail name beside it; `VPOS_PANEL` is 9 mm, so the name landed on the part next
  door while the test called the spot clear. Whatever a placer reserves must be the full inked
  extent, text included. This is the schematic twin of *courtyards, not pads*.
- **Inset only where a connection needs it.** A wire has to reach a pin on the body edge, so
  wire/symbol is tested against an inset body. Nothing else is: two symbols never connect by
  touching, and insetting both ends made a sheet with two real collisions report zero.
- **A border is a line, not an area.** Content sits inside a block border or outside it, never
  across it. When you grow a box to enclose its contents, only count items whose *centre* is already
  inside, or a neighbour's label drags the border across the gap between blocks. Growing boxes can
  push them into each other — price that trade in the report rather than hiding it.

## Straight beats staggered

*"I see that you staggered pretty much everything, grounds, nets when they are connected to the same
part. It is actually easier to read some of those things when they aren't staggered."*

A placer that searches outward one symbol at a time **cannot** produce a straight line: whichever
sibling goes first takes the shallow slot and every later one steps past it. Nothing was in the way;
they were staggered by the order of the search.

**Align by default and make stepping out earn its place.** Siblings on the same part, net and
direction try the depth their group already settled on *before* searching. Then report every symbol
that could not sit level with its group — "only when something is genuinely in the way" is a claim,
and a claim in a skill is worth nothing unless the run prints the exceptions.

The same reasoning applies to anything placed by repeated independent search: decoupling combs, test
point rows, label columns. Regularity is not a tie-breaker, it is the property that makes repetition
readable.

## Parts may be rotated

A symbol does not have to be drawn vertical. Rotate it when horizontal reads better — a series part
in a horizontal run, a connector whose pins face the block it feeds, a two-pin discrete lying along
the rail it sits on. A generator that only ever emits one orientation will produce elbows and long
stubs to reach pins that a 90° rotation would have put next to each other, and those elbows are
where wire/symbol and wire/text collisions come from.

## Rules from calibration round 1

In calibration round 1 (KartiLabs/scott-training, `calibration/lessons.md`), Ty graded six Sage
snapshots blind against the agent. The grades agreed, but Ty's notes named five defects that none of
the agent's evidence mentioned. Each one is now a rule, and each is measured by `lint_schematic`
(karti-hw). Run it before and after every schematic change, and put the counts in the PR next to ERC.

1. **Power symbols get clearance in the direction they draw** (L-001, `overlap`). A GND symbol
   draws downward and a rail symbol draws upward. Nothing may sit in that space: no wire running on
   past the pin, no block border, no part, no note. On Sage, 20 power symbols were drawn into a wire or
   a border. Ty: "power flags ... colliding with traces in the power flag rectangles, which is tough to
   read."
2. **Polarity reads at a glance** (L-002, `polarity`, `overlap`).
   - A series diode or LED points left to right, or top to bottom.
   - A shunt diode (anode to ground, or cathode to a rail) points cathode-up, toward the rail.
   - Nothing touches a polarised body: no designator, no value, no pin name.
   - A diode that has to break this rule (a negative charge pump drawn with its output on the right)
     gets a note saying so.
   - On Sage, D5 (VBUS → VSYS_RAW) and the charge LED were both drawn right to left.
3. **A part belongs to the block whose circuit it serves** (L-003, `wrong_block`). Inside its block, a
   part must share a signal net with something else in the block. A part that shares none is in the
   wrong place, and the reader will take it for something else. R8, the battery-sense divider's low
   side, sat inside `USB-C INPUT`, and Ty read it as an LED resistor. The same check found the charge
   LED in `USB ESD` and the ADC filter cap in `BULK DECOUPLING`.
4. **Rotate a two-pin part into its run** (L-004, `rotation`). If both pins' wires leave horizontally,
   draw the part horizontal, and the reverse. "Vertical parts where they can be horizontal" is the most
   common reason a sheet looks staggered.
5. **Value and rating are on the drawing, not only in the fields** (L-005, `missing_value`,
   `missing_rating`).
   - Every C, L, R and F shows a value.
   - Every C also shows a voltage rating, and every L and F a current rating: `C21 / 100nF / 50V`.
   - A rating kept in a hidden field doesn't count. Sage's imported C2 carried `CAPACITANCE 22uF` and
     `VOLTAGE RATING 25V`, both hidden, and Ty read it as "no value".
6. **A capacitor is rated for its rail, with margin** (`rating_margin`). The rating is at least
   **1.5×** the voltage across the part. Aim for **2×** on class-II ceramics (X5R, X7R): they lose much
   of their capacitance under DC bias, so a 6.3 V part on a 5 V rail is both under-margined and
   under-valued. The check reads the voltage from net names (`3V3`, `1V8`, `+12V`, `-20V`, `VBUS`,
   `VBATT`). Rails it can't read go in `karti.yml`:
   ```yaml
   rails: {VPOS: 15, VNEG: -15, VGG: 22, VEE: -20}
   ```
   Capacitors on rails with no known voltage are listed under `not_measured`, never passed silently.

## Rules from the Puck schematic grade

Ty graded Puck rev A (KartiLabs/scott-training, `calibration/lessons.md`) one point below the agent on
`FN`: the first time the agent graded its own function too kindly. Both notes Ty wrote are rules now.

7. **Draw the part that goes on the board, not the thing the user puts in it** (L-007). A
   field-replaceable item (coin cell, battery pack, fuse, SIM, a sensor on a cable) is drawn as the
   board part that receives it: the holder, connector, socket or clip. Its value is that part's
   manufacturer part number. The item itself is a separate BOM line with no board placement, and a
   design note says who fits it.
   - Puck rev A drew `Device:Battery_Cell` with value `CR2032` and the Keystone 3034 holder hidden in
     the footprint field. The sheet showed a battery soldered to the board, and a BOM built from it
     ordered a cell and no holder. Ty: "There is no connector or electrode for the battery connection
     to the board."
   - KiCad has no holder symbol. Draw one in the project library (Puck: `Puck:CoinCell_Holder`, a cell
     inside a dashed retainer outline) and register it in the project's `sym-lib-table`.
   - When the board itself is a contact (a coin cell's − pad, a spring-contact landing), say so in a
     note and give the footprint pad.
   - **Before grading `FN`, walk the product's life, not only its netlist.** Ty's questions: how will
     a user use it, what is field replaceable, and how will it be manufactured? Every answer that
     touches the board needs a part on the drawing.
8. **Block titles name the function only** (L-008). Never `(OPTIONAL)`, `(DNP)` or `(PROTO ONLY)` in a
   title. What is fitted changes between builds; the drawing can't know which build you hold. Mark
   parts that may be left off with KiCad's DNP attribute (or a `Config` field) so the BOM decides, and
   put the reason in a design note: `Y1, C5, C6 may be DNP; firmware then uses the RC clock.`

### Composition is measured too

Ty, after round 1: the unmeasured checks "should be checked since they are important to the overall
flow and readability." They are, in the same tool:

- **Every overlap class**, as one count (above). On Sage that found D2's designator printed over
  `TPS_PGOOD` (the photo in the journal), wires doubled back over themselves, and a 3V3 symbol sitting
  directly on R41's pin.
- **A local label sits *above* its own wire**, so that wire is exempt from `wire/text`. **A global
  label's text runs away from its anchor in the direction of its angle** (0° right, 180° left), whatever
  its `justify` says. Getting either wrong invents hits: on Sage, 260 of the first and every 180° global
  label inside its own IC for the second.
- **`frame_coverage`**: titled blocks cover 55–80 % of the frame. Sage reads 33 %, 29 % and 38 %, which
  agrees with Sage's own checker.
- **`signal_flow`**: a block is drawn after the block that feeds it: to its right on the same row, or
  on a later row. Direction comes from pin types (output → input, power_out → power_in), carried
  through jumpers, 0 Ω links and ferrites unchanged, and diodes anode → cathode. A rail with no driver
  anywhere enters at its connector. On Sage's power sheet it found the 3V3 regulator drawn to the left
  of the load switch that feeds it.

**Battery circuits flow from the cell.** A `BT` part's `+` pin drives its net. A FET carries direction
from whichever of S or D is driven first, and only that way: a load switch runs source → drain, a
reverse-polarity P-FET drain → source (the cell is on the drain). A FET driven from both sides carries
nothing. A connector's `power_in` pin (VTref on an SWD header) senses the rail, it is not where the
rail enters. On Puck, getting these wrong made the debug header "feed" the coin cell.
- **`sheet_connections`**: every net that leaves a sheet is in that sheet's `SHEET CONNECTIONS` table.
  On Sage, `CHG_PG` and `CHG_STAT` were added later and never listed.

**A field's angle and justify are in the symbol's frame, not the sheet's.** KiCad turns them with the
symbol (rotate, then mirror) and then keeps the text upright:

- **On a part at 90° or 270°, a field stored at 90 is drawn horizontal, and one stored at 0 is drawn
  vertical.** To get upright designators beside a rotated part, store the fields at 90. On Puck, the
  lint read it the other way round: 9 false text/text hits on Q1, JR1, D1, D2 and SW1, and the one
  genuinely vertical stack scored clean.
- **Left/right flips** when the text's reading direction ends up pointing left or down (180°; 90°
  with angle 90; 270° with angle 0; a mirror across Y). **Top/bottom flips** when the text's own top
  ends up underneath. So on a symbol turned 180°, a field justified *left* is drawn to the *left* of its
  anchor. On Sage, ignoring this put C6's designator "clear" of the plates it was printed across.
- The stroke font sits about 0.26 mm above where ±size/2 about the anchor puts it, and brackets and
  descenders reach past the capitals. A note line can cross a block border that the anchor says it
  clears (Puck's DESIGN NOTES).

`tests/kicad_text_render.py` re-measures all of this against `kicad-cli sch export pdf`. Run it after
a KiCad upgrade. Account for it in any generator or placer that positions fields.

Also seen and not yet measured: Sage's R8 has its ground pin drawn at the top, so ground points up on
a divider. That breaks rule 3 of **The standard** (positive up, ground down).

## Formatting lives in a table, never in the .kicad_sch

**A generated drawing and a hand-formatted drawing cannot both be the source.** This is the single
most expensive thing to get wrong, because it is not obvious until the work is already lost.

On Sage the user hand-finished three sheets in KiCad and committed them as the example of what the
drawing should look like. Four minutes later a "repair" commit restored all three byte-for-byte to
their pre-format state — and the commit message described surgery (four junctions, a rotated diode)
rather than the wholesale restore it actually was, so nothing in the record read as a warning. The
same commit then set `schematic_source: hand` to protect the format pass, around a file that no
longer contained it, which left the generator switched off and the drawing-quality gate reading
`NOT MEASURED` for the rest of the project.

Three lessons, in order of cost:

1. **Never fix a file by restoring an older copy when the version being replaced holds a person's own
   work.** Repair in place, or say in the *first line* of the commit message that you are discarding
   their edit and what it cost. Say what the commit did to the file, not what the ideal fix would
   have been.
2. **Hand edits to a generated file are invisible in review.** A KiCad GUI save rewrites every sheet
   in its own serialisation — that one added 23,000 lines without changing the circuit — so the real
   change hides inside the reformat. It also silently drops junctions when blocks move: that save
   lost 15 on one sheet, and with them five connections and a diode orientation, none of it visible
   in the drawing because it all still *looks* connected.
3. **So formatting belongs in a reviewable table the generator consumes**, exactly as silkscreen
   positions do on the board side — a `SILK`-style table that the generator honours and **reports on
   when it cannot**. Then formatting survives every regeneration, it is diffable, and a position that
   cannot be met is a build message rather than a silent drift. Build that table *before* turning a
   generator back on over hand-edited sheets, or the loss repeats exactly.

If a schematic is currently hand-owned and the generator is disabled, that is a stalemate, not a
solution: the drawing is frozen and nothing checks it. Say so, and measure what can be measured from
the committed files meanwhile.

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

## Spending the last GPIOs

A pin listed as spare is not automatically free, and the last ones never are — the pins still
unused at the end of a pin map are usually the awkward ones, which is *why* they are still unused.

- **Read the strapping table before you spend a strapping pin**, and read the whole row. On Sage,
  GPIO46 was described in our own notes as "ROM message printing". It also straps **chip boot
  mode**: ESP32-S3 datasheet Table 3-3 requires GPIO46 **low** for joint download boot. The
  pull-up the first design called for would have held it high and stopped the BOOT button reaching
  download mode — i.e. it would have broken flashing, on a board whose whole purpose at EVT is to
  be flashed repeatedly.
- **Which signal goes on which pin is part of the design, not an allocation detail.** Two status
  lines and two free pins is not one decision, it is two, and swapping them changed whether the
  board could be programmed.
- **A pin with no internal pull is a different kind of pin.** ESP32-S3's GPIO3 has none and the
  datasheet says its strap value "must be controlled by the external circuit that cannot be in a
  high impedance state". That is the pin that *wants* the resistor. Putting it on the other pin
  solved nothing and broke something.
- **An internal pull-up is a legitimate design element — and it is a firmware requirement.** Using
  one to read an open-drain status line saves a part and avoids a strap, but nothing in the
  hardware enforces it. Write it where firmware will read it, not only in a commit message.
- **An open-drain or open-collector output with no pull-up is not a signal.** It can only ever pull
  low. A test point on such a net reads nothing. Check what pulls the other way — on Sage a charger
  PG line ran to a single test point with no pull-up for two revisions.

## When you attach a condition to a recommendation, discharge it

"Do A, with X checked first" is two pieces of work, and the second one is the one that gets
dropped — including after the user has said yes to A. On Sage the check turned a two-resistor
change into a one-resistor change and moved which signal went on which pin. **A yes to a
conditional recommendation is a yes to the condition too.** If the check changes the answer, say
so plainly and implement what the evidence supports, rather than the thing that was approved.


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
  attaches every pin to a label produces a correct, unreadable sheet. If it cannot compose titled blocks
  and draw orthogonal wires, either teach it to or draw the sheet by hand and use the generator only to
  bootstrap symbols and connectivity.
- **Measure readability, don't eyeball it** — but measure the right things. These four are worth driving
  to zero, and none of them is "parts not adjacent to their pin":
  **overlapping symbol pairs**, **block boxes overlapping another block's box**, **content running off
  the sheet**, **the longest wire from a part to the pin it serves**, **diagonal wires**,
  **text-on-text** and **wire-through-text**.
  Model the renderer honestly when you measure text: KiCad draws a label's glyphs *off* the wire it
  attaches to, and sizing the box from the reservation rather than the font reported 260
  wire-through-text collisions that did not exist — which would have buried the four that did. "Looks better" is not a review,
  and neither is a number that improves while the drawing gets worse.
- **Generated files must be byte-reproducible, and that includes the CLOCK.** A title block
  carrying today's date makes the output differ from one day to the next, so "do these files
  still match their source?" fails on nothing but the calendar — it passes on the laptop and
  fails in CI a few hours later in a different timezone. A drawing's date is a **revision** date
  somebody sets; with none set, leave the field out rather than invent one. Test it rather than
  trusting it: regenerate a second time with `TZ` fourteen hours ahead and compare.
  Use deterministic ids - derive them from the project, the sheet and a counter - not `uuid4()`. With random ids every regeneration rewrites the
  whole file, so every diff is noise and nobody can see what a change did to the drawing; worse, the
  root and sheet UUIDs move, and those are exactly what the BOARD's footprint instance paths point
  at. Reproducibility is also what lets CI assert that the committed sheets still match the tables.
- **A gate must fail when its own tools fail.** Running the generator with the output captured and
  the return code ignored makes the drift check blind in the worst way: a generator that *crashes*
  leaves the files untouched, which is indistinguishable from "nothing drifted". Check the exit code
  and print what the tool said. This is the same defect as every other one on this list - a clean
  result from a check that never ran.
- **Never hard-code a toolchain path.** KiCad's stock libraries live somewhere different on Linux,
  macOS and Windows, and CI is not your laptop. Search the environment variables and the known
  locations in turn, and raise naming every path tried. A hard-coded macOS path let every stock
  symbol fail to resolve in the CI container, so the gate reported 111 problems that did not exist.
- **Turn each lesson into a gate, not a paragraph.** A rule in a skill is advice that the next
  session may or may not apply; a check that fails the build is enforcement. `templates/hardware/
  check_gates.py` is the one this project arrived at - sheets matching their tables, ERC errors
  *plus* `multiple_net_names`, the netlist pin-for-pin against the tables, each table's own
  consistency, content on the paper, no overlapping block boxes, no stacked pins on different nets.
  Copy it into `tools/` on a new product and wire it into CI on day one.
- **Never load design tables from cached bytecode.** Python reuses a `.pyc` when the source's mtime and
  size match; an edit that keeps the size and lands in the same second satisfies both, so a checker can
  silently verify the previous revision — and the stale result looks clean. Compile the source text.
- **A limitation you predict and ship is a choice, not a constraint.** If you can see the output will fail
  review, it is not ready, and writing the limitation down does not make it ready.

## Reviewing a schematic (checklist)

- [ ] Acceptance test above, on each sheet
- [ ] Every block titled, titles unique; blocks fill 55–80 % of the frame with even whitespace
- [ ] No two stacked labels closer than 3.81 mm; no internal net prefixes on the drawing
- [ ] Overlap measured as ONE number over all seven classes, text-on-symbol-body included
- [ ] Wire crossings allowed; no two wires share a span; no wire drawn twice
- [ ] Power symbols on one part level with each other, every exception printed
- [ ] Parts rotated where horizontal reads better, not vertical by default
- [ ] Any hand formatting lives in a table the generator reads, not inside the `.kicad_sch`
- [ ] No large IC with discretes crowded against its pins; bulk decoupling drawn as a comb
- [ ] No "did not fit" bank anywhere on the drawing
- [ ] Cross-sheet nets listed in a `SHEET CONNECTIONS` block; design intent noted on the drawing
- [ ] Every symbol's pins and electrical types verified against the datasheet, with the source noted
- [ ] References annotatable (`TP1`, not `TP_VBUS`); meaning in the Value field
- [ ] Every rail has a test point; every rail has a series jumper that is genuinely in series
- [ ] Netlist reconciled against the baseline, with declared changes listed
- [ ] Netlist checked pin-for-pin against the design tables
- [ ] ERC errors zero, every remaining warning explained in the gate doc rather than suppressed
- [ ] Nothing overlaps; no part reachable only through a label that should have been a wire
- [ ] `lint_schematic` run before and after, every count in the PR beside ERC, `overlap` at zero in every class. Every remaining item
      fixed or explained, and its `not_measured` list read rather than assumed clean
- [ ] Every capacitor rated ≥ 1.5× the voltage across it (2× for X5R/X7R); unknown rails in `karti.yml`
- [ ] Every field-replaceable item drawn as the board part that receives it (holder, connector,
      socket), with that part's MPN; the item itself a BOM line with no placement (L-007)
- [ ] No block title says optional, DNP or proto-only; fitting is the BOM's call (L-008)
