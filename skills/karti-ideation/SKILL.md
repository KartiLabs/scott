---
name: karti-ideation
description: Run the Karti Labs ideation-to-concept interview with Ty — ask a standard set of product questions in short rounds, record the answers, and turn them into the Ideation brief, the Concept package (requirements, operating-environment spec, block diagram, power budget, key parts with alternates, first COGS estimate) and the public write-ups that tell how the product went from idea to concept and, later, to its first full EVT design. Use when starting a new product, when Ty says "I have an idea", when a product in Ideation or Concept lacks its brief/PRD/block diagram, or when preparing the Ideation or Concept gate.
---

# Ideation → Concept → EVT: interview and write-ups

The agent leads; Ty answers. Ask **standard questions in small rounds** (3–5 per round), record answers
verbatim, then write documents from them. Never invent an answer: if Ty skips a question, record it as an open
question with a proposed default.

## How to run the interview

1. Load `karti.yml` and any existing `docs/requirements/`. Skip questions already answered; confirm instead.
2. Ask one round at a time. Use multiple-choice when the space is known (e.g. radios, power source), free text
   when it isn't. After each round, play back a two-line summary before moving on.
3. Append every question and answer to `docs/requirements/interview.md` (date, question, answer, follow-ups).
4. Stop when every **required** question (★) has an answer or an agreed default, then generate the outputs.

## The question bank

**Round 1: problem and people ★**
- ★ What problem does this solve, in one sentence? Who has it?
- ★ Who is the user, and who is the buyer (if different)? What do they use today instead?
- ★ What would make someone say "I love this"? What would make them return it?
- What's the one thing it must do perfectly? What can it do just "okay"?

**Round 2: where it lives ★** (feeds the operating-environment spec; core value "Made for where it lives")
- ★ Where will it physically be? Indoors/outdoors, mounted/handheld/free-standing, fixed or moving?
- ★ Temperature range in use and in storage? Direct sun / UV? Rain, splashes, condensation, submersion?
- ★ Dust, grease, chemicals, salt air? Drops, vibration, shock (vehicle, machinery)?
- What's around it radio-wise: metal enclosures, fridges, concrete, distance to the router/gateway/phone?
- How long must it last (years of service, charge cycles, button presses)?

**Round 3: what it does ★**
- ★ Must-have functions (ranked). Nice-to-haves. Explicit non-goals.
- ★ Inputs (sensors, buttons, data) and outputs (display, LEDs, relays, sound, data).
- Connectivity: Wi-Fi, BLE, Thread/Zigbee, LoRa, cellular, wired? Who/what does it talk to? Offline behavior?
- Data: what is measured or shown, how often, where it goes, what's private?

**Round 4: power, size, interaction ★**
- ★ Power source: USB-C, battery (rechargeable?), mains adapter, PoE, solar? Target battery life or charge interval?
- ★ Size and weight limits; mounting method (magnet, screws, rail, adhesive, stand).
- How does the user set it up, use it daily, and know its status? App required or optional?
- Repairability and extension: what should a user be able to open, replace or add?

**Round 5: business and constraints ★**
- ★ Target retail price and COGS ceiling. Expected volume (first build, year one).
- ★ Markets (US/Canada/EU/UK) and any known certifications needed.
- Must-use or must-avoid parts, suppliers, or technologies. Reuse from other Karti products?
- Timeline pressures. What does "done enough for EVT" look like?
- How will we know it's working? 3–5 measurable success criteria.

## Outputs

### Ideation gate (`docs/requirements/brief.md`)
Problem, user/buyer, current alternatives, must/nice/non-goals, environment summary, price and **COGS
ceiling**, volume, markets, success criteria, open questions, and a recommendation: go / no-go / reshape.

### Concept package
| File | Contents |
|---|---|
| `docs/requirements/PRD.md` | Numbered requirements (`R-01…`), each testable, with priority and how it will be verified |
| `docs/requirements/environment.md` | Operating and storage temperature, humidity/condensation, IP target (e.g. IP54), UV, drop height, vibration, ESD level, radio environment, lifetime. Each with the DVT test that proves it |
| `docs/architecture/block-diagram.md` | Mermaid block diagram (power tree, MCU/radio, sensors, UI, interfaces) plus a one-paragraph explanation per block |
| `docs/architecture/power-budget.md` | States (sleep/active/transmit) × current × duty cycle → average current and battery life, with margin |
| `docs/architecture/parts.md` | Key parts per block: MPN, why chosen, 1–2 alternates, lifecycle status, JLC basic/extended (see `karti-pcb-dfm`) |
| `docs/cost/estimate.md` | First COGS roll-up by block vs the ceiling (public: totals and ranges only; supplier quotes stay in Karti Ops) |
| `docs/compliance/plan.md` | Radio, battery, power-input decisions and markets (see `karti-compliance`) |

Block diagram template:

```mermaid
flowchart LR
  USB[USB-C 5V] --> CHG[Charger] --> BAT[(Li-ion)] --> REG[3.3V regulator]
  REG --> MCU[MCU + radio module]
  MCU <-->|I²C| SENS[Sensors]
  MCU --> UI[Display / LED / buttons]
  MCU -.->|Wi-Fi / BLE| CLOUD[(Karti Fleet)]
```

GitHub renders Mermaid in the repo. For the website, also export the diagram as an image
(`npx @mermaid-js/mermaid-cli -i block-diagram.mmd -o <date>-block-diagram.png -b transparent`) and use it as
a journal render.

### The write-ups (the story, published via `karti-journal`)
1. **Ideation → Concept** (journal `kind: gate`, `phase: concept`): the problem in plain words, who it's
   for, where it lives, the key decisions and *why* (with the alternatives we rejected), the block diagram
   image, the parts that define the product, and the open risks. Facts and decisions in `findings`; Ty's
   note is Ty's.
2. **Concept → EVT: first full design** (journal `kind: gate`, `phase: evt`): the first complete design.
   Board renders (top/bottom, same camera as later entries), enclosure render or exploded view, the schematic
   PDF link, BOM size and estimated COGS vs ceiling, DFM/DFA scores, what changed from the concept and why,
   and what EVT must prove.

Each write-up also goes in the repo as `docs/gates/NN-<phase>.md` (the engineering record) and links to it.

## Rules

- Ask, don't assume. A default is fine only when written down as one and confirmed by Ty.
- Keep requirements testable ("operates −20 to 50 °C", not "works in the cold").
- Put the environment answers to work everywhere downstream: materials (`karti-industrial-design`),
  sealing and tolerances (`karti-mechanical`), parts temperature grades (`karti-pcb-dfm`), and DVT tests.
- Gates are Ty's: present the package and a recommendation; Ty decides and updates `phase`.
