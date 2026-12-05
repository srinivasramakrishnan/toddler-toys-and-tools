# Custom TraceBox Name Plate Generator

> Generate a custom 2-color TraceBox `.3mf` name tracing plate for any 1–4 letter name (A–Z) in Claude, Gemini, Antigravity, Cursor, Codex, or standalone Python + OpenSCAD.

**Related Print:** [View `tracebox` print files & photos](../../prints/tracebox/)

## Install as an AI Agent Skill (Claude, Gemini, Antigravity, Cursor, Codex)

Install this skill in one command using the Agent Skills CLI:

```bash
npx skills add srinivasramakrishnan/toddler-toys-and-tools --skill custom-tracebox
```

Or copy this folder (`SKILL.md`, `scripts/`, `assets/`) into your agent's skills directory:

- **Claude Code:** `~/.claude/skills/custom-tracebox/` (or `.claude/skills/custom-tracebox/`)
- **Gemini CLI / Antigravity:** `~/.gemini/skills/custom-tracebox/` (or `.agents/skills/custom-tracebox/`)
- **Cursor / Codex:** `.agents/skills/custom-tracebox/`

Then just ask your AI assistant:

> *"Generate a custom TraceBox name plate for MAYA in blue"*

## Or Run Directly (No AI Needed)

**Prerequisites:** Python 3.9+ and [OpenSCAD](https://openscad.org/) (`brew install openscad` on macOS, `sudo apt install openscad` on Ubuntu/Debian).

```bash
git clone https://github.com/srinivasramakrishnan/toddler-toys-and-tools.git
cd toddler-toys-and-tools
python3 skills/custom-tracebox/scripts/generate_tracebox.py JACK --preview
```

### Options

- **Name limit:** 1–4 English letters (`A–Z`, case-insensitive) so the `44 mm` grooved letters keep full toddler-marker groove width on the `200 × 180 mm` plate.
- `--accent-color "#0078BF"` — Change the start-dot & tab inlay color (default `#EC008C` Magenta).
- `--body-color "#FFFFFF"` — Change the plate body color (default `#FFFFFF` Jade White).
- `--out ./TraceBox_Jack.3mf` — Choose the output `.3mf` path.
- `--preview` — Also render a top-down PNG preview.

Open the generated `.3mf` in **Bambu Studio** or **OrcaSlicer**, pick your printer if you aren't using a Bambu Lab X2D, slice, and print!

---

See [`SKILL.md`](./SKILL.md) for the full agent instructions and hardware specification.
