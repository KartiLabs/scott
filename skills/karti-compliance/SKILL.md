---
name: karti-compliance
description: Regulatory and certification planning for Karti Labs products sold in the US, Canada and Europe/UK — FCC Part 15 (B and C), ISED Canada, CE (RED/EMC/LVD) and UKCA, using pre-certified radio modules, lithium battery safety and shipping (IEC 62133-2, UN 38.3), RoHS/REACH/WEEE, product labeling, and a compliance file per product. Use from Concept onward when choosing radios, batteries and power supplies, designing labels and enclosures, planning DVT pre-compliance, or preparing to sell or ship a product.
---

# Compliance

Plan certification from **Concept**, not at PVT. Most cost and schedule risk comes from three choices made
early: **the radio, the battery, and the power input.** This skill is an engineering checklist, not legal
advice. Confirm the plan with an accredited test lab before DVT.

## Decide early (record in `docs/compliance/plan.md`)

| Decision | Default for Karti | Why |
|---|---|---|
| Radio | **Pre-certified module** (e.g. ESP32-S3-WROOM-1) used exactly per its integration guide | Reuses the module's FCC/ISED/RED radio grant; avoids full intentional-radiator testing |
| Antenna | The module's on-board or listed antenna only | A different antenna can void the modular grant |
| Power input | USB-C 5 V (SELV); no mains inside the product | Keeps LVD/mains safety out of scope |
| Battery | Cells/packs with **IEC 62133-2** and **UN 38.3** test summaries from the supplier; protection circuit | Required to sell and ship lithium |
| Markets | US + Canada first, EU/UK when ready | Each market adds tests and labels |

## Market checklists

**United States (FCC)**
- Part 15 **Subpart B** (unintentional emissions): every product with digital electronics. Usually
  Supplier's Declaration of Conformity (SDoC) with test data from a lab.
- Part 15 **Subpart C** (intentional radiator): covered by the module's grant if integration rules are
  followed; label "Contains FCC ID: XXX".
- User manual statements (Part 15.19/15.21/15.105 text).

**Canada (ISED)**: ICES-003 (digital), module's IC number ("Contains IC: XXXX"), bilingual notices.

**EU (CE) / UK (UKCA)**
- Radio Equipment Directive (RED) covers radio, EMC and safety for radio products: EN 300 328 (2.4 GHz),
  EN 301 489-1/-17 (EMC), EN 62368-1 (safety), EN 62311/62479 (RF exposure). Plus RED cybersecurity
  requirements for connected devices (EN 18031 series).
- RoHS (2011/65/EU), REACH SVHC declaration, WEEE marking and registration, Battery Regulation
  (EU 2023/1542) obligations for products with batteries.
- EU Declaration of Conformity + technical file; an EU/UK importer or authorized representative address on
  the product or packaging.

**Batteries & shipping**: UN 38.3 summary for every cell/pack shipped; correct Section/PI for lithium
in or with equipment; IEC 62133-2 for the cell/pack; charger thermal limits verified in DVT.

## Design-for-compliance (EVT onward)

- Follow the module's layout guide exactly: antenna keep-out, ground, placement at the board edge, no metal
  near the antenna (check enclosure, magnets, battery).
- Keep fast edges short, use the 4-layer stackup with solid ground, filter cables leaving the box (USB:
  ESD diode + optional common-mode choke), spread-spectrum clocks where available.
- ESD: TVS on every external connector and touch point; plan IEC 61000-4-2 (±4 kV contact / ±8 kV air).
- Enclosure: plastic over the antenna; no metal paint or labels over it.
- Firmware: no test modes that transmit outside the module's certified configuration; document TX power.

## Pre-compliance in DVT

- Radiated/conducted emissions pre-scan at a lab (or a near-field probe + SA for debugging first).
- ESD gun test on the enclosure.
- Battery: charge/discharge at temperature extremes; charger cutoffs; short-circuit and reverse-polarity
  behavior.
- Record results in `docs/compliance/precompliance.md`; fix before PVT.

## Labeling (coordinate with `karti-industrial-design`)

Product name and model · input rating (5 V ⎓ x A) · "Contains FCC ID" / "Contains IC" · FCC SDoC text or
compliance statement in manual · CE and/or UKCA mark · WEEE crossed-bin · recycling and battery marks ·
manufacturer name and address (Karti Labs) · EU/UK representative if required · serial/date code.

## Compliance file per product (`docs/compliance/`)

`plan.md` (markets, standards, lab), module certificates and integration guides, battery test summaries,
test reports, Declarations of Conformity, label artwork, user-manual regulatory text.

Gate rules: **Concept**: plan.md exists with radio/battery/power choices. **DVT**: pre-compliance passed.
**PVT**: final reports and DoCs in hand before selling.
