# Working with the Karti design agent: a playbook

How to get the best results from the agent (Claude Code with the `karti` plugin). Short version: **one
product per session, start from the gate doc, ask for outcomes, review pull requests, and keep the decisions
for yourself.**

---

## 1. Setup checklist (each machine)

- [ ] Claude desktop app (Code tab) or Claude Code CLI, signed in
- [ ] `karti` plugin enabled (`~/.claude/settings.json` lists the KartiLabs marketplace). In a session, ask
      *"what karti tools and skills do you have?"*: you should see 12 tools and 10 skills.
- [ ] KiCad 10.0.x, same version on every machine
- [ ] Fusion open and signed in, **KartiFusion** add-in running (Shift+S → Add-Ins → Run on Startup ticked)
- [ ] `gh` signed in as `tykartiganer45`; repos cloned under `~/Documents/personal-repos/`
- [ ] AWS: `aws sso login --sso-session karti` (only when working on Fleet)
- [ ] Optional: **Claude for Manufacturing** plugin (quotes, RFQs, trade studies, root cause and corrective actions)

Full machine setup: [DEV-SETUP.md](https://github.com/KartiLabs/karti.co/blob/main/docs/DEV-SETUP.md)

## 2. The shape of a good session

1. **Open the session in the product's folder** (e.g. `personal-repos/sage`). One product per session keeps
   the context clean; start a new session for a new product or a big new task.
2. **Start with bearings.** *"Where is Sage against its current gate? What's blocking the gate?"* The agent
   reads `karti.yml`, the gate doc and open PRs, and runs the checks.
3. **Ask for an outcome, with constraints and a finish line.**
   - Weak: *"fix the schematic"*
   - Strong: *"Clear all ERC errors on Sage without changing the circuit's function. One category per commit,
     before/after counts in the PR. Flag anything that needs my decision instead of guessing."*
4. **Plan first for anything big.** Ask for a plan before edits (or switch to plan mode). Agree on the plan,
   then let it run.
5. **Review the PR, not the chat.** The pull request is the real output: diff, before/after numbers, CI
   artifacts (PDF, BOM, renders). Comment on the PR or reply in the session. You merge.
6. **Close the loop.** *"Add a journal entry for this"* puts the step on the site with fresh renders. Write
   or edit your note in the entry before merging.

## 3. What to keep for yourself

| Always yours | The agent can draft it |
|---|---|
| Passing or failing a gate | The gate doc with evidence |
| Ordering boards, parts, tooling; paying anyone | Order-ready packages and quotes to review |
| Contacting suppliers, CMs, labs | RFQ text, spec sheets, drawings |
| Your personal notes in the journal | Facts, metrics, findings, a draft note in the PR |
| What's public vs private | A flag when something looks private |
| Merging PRs | Everything up to the merge button |

## 4. Prompts that work well

**Starting something new**
- *"I have an idea for a product. Run the ideation interview."* The agent asks the standard questions in
  rounds of 3–5, then writes the brief, and later the Concept package with block diagram, parts and the
  idea-to-concept story.
- *"Sage has no environment spec. Interview me for it."*

**Getting going**
- *"Read Sage's gate doc and give me the three things most worth doing next, with effort estimates."*
- *"What would stop Sage from passing Concept today? Be blunt."*

**Electrical**
- *"Triage ERC by category. Fix the ones that are mechanical cleanups, and list the ones that change the
  circuit for me to decide."*
- *"Review this schematic against karti-schematic. Can someone at the bench tell which capacitor belongs to
  which IC pin without reading net names? Give me the list of sheets that fail and why."*
- *"Verify every symbol's pins and electrical types against the datasheets before drawing anything, and
  tell me where in each datasheet you read it."*
- *"Route the power section first. Follow karti-pcb-dfm. Show me a render and DRC numbers before going on."*
- *"Check the BOM against JLC basic parts and suggest swaps that cut extended-part fees without changing
  performance."*

**Mechanical**
- *"Fusion is open. Build a first enclosure concept around Sage's board STEP: 2 mm walls, magnets on the
  back, USB-C accessible. Follow karti-industrial-design. Screenshot every major step."*
- *"Run the molding DFx checks on the enclosure and give me the list with fixes."*
- *"Score the assembly with karti-dfa-review and give me the top five simplifications."*

**Gates and story**
- *"Prepare the Concept gate review: tick only what's objectively met and link the evidence."*
- *"Add a journal entry for today's work with renders; leave the note for me."*

**Decisions**
- *"Give me two architecture options for the Switchback radio core with cost, power and certification
  trade-offs, and recommend one."*

## 5. Habits that make a difference

- **Be specific about done.** Numbers beat adjectives: "0 ERC errors", "DFA efficiency ≥ 20 %", "BOM under $X".
- **Say what not to touch.** "Don't change the USB-C section." "Don't rename the project."
- **Small PRs.** One topic per PR keeps review fast and history useful.
- **Keep Fusion saved and open.** The agent edits the open document. Save before asking for big changes,
  and close nothing it's working in.
- **Close KiCad before file edits.** The agent checks, but quitting KiCad avoids save conflicts.
- **Correct it once, durably.** When it gets something wrong that will recur, say *"remember this"*, or
  better, ask it to update the relevant skill in `scott`, so every future session (and the laptop) learns it.
- **Run parallel work as separate sessions.** E.g. one session on Sage's layout, another on the enclosure,
  another on Fleet. Don't let two sessions edit the same files.
- **Gate rhythm.** Hold a short gate review with yourself at the end of each phase: read the gate doc, decide,
  write your journal note. That's the heartbeat of the site and of the work.

## 6. When something goes wrong

| Symptom | Fix |
|---|---|
| Fusion tools say "can't reach Fusion" | Open Fusion, open a design, check KartiFusion is running |
| KiCad tools fail to load a file | Revert the last edit; re-run `run_erc` / `run_drc` |
| Agent seems to have forgotten the rules | Ask it to load the relevant `karti:*` skill by name |
| New plugin version not showing | Start a new session; if needed, update `karti` in the `/plugin` store |
| CI red on a product repo | Ask: *"Read the latest CI run and fix what broke"* |
