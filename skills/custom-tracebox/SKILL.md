---
name: custom-tracebox
description: >-
  Generates a custom 2-color 3D-printable TraceBox alphabet tracing plate (.3mf)
  for any 1-to-4-letter name (A-Z) using the exact TraceBox hardware spec
  (200x180x4.5 mm body, staggered top grab-tab, 2.0 mm smooth C1 S-curve
  U-grooves, 44 mm proportionally spaced HWT-order letters, flush starting dots,
  and Bambu Studio / OrcaSlicer .3mf packaging). Use whenever a user asks to
  create or customize a TraceBox name plate or toddler name tracing board.
---

# Custom TraceBox Name Plate Generator

Generates a print-ready, 2-color `.3mf` **TraceBox** name tracing plate for any **1-to-4-letter English name (`A–Z`)**.

## Rules & Constraints

- **Maximum 4 letters (`1–4` characters, `A–Z` only):** Names longer than 4 letters (or containing spaces, digits, or punctuation) are rejected so the 44 mm grooved letters maintain full toddler-marker groove width and comfortable spacing on the `200 × 180 mm` plate. If the user asks for a 5+ letter name, let them know the 4-letter limit and suggest a 1–4 letter nickname or initials.
- **Exact TraceBox Hardware Spec (fixed):**
  - **Plate body:** `200.0 × 180.0 × 4.5 mm`, `R9.0 mm` rounded corners
  - **Staggered top grab-tab:** `34.0 × 13.0 mm`, `R5.0 mm` corners (`tab_x = 12.0 mm` default for the `P00` name slot; total height `193.0 mm`)
  - **Groove profile:** `9.5 mm` nominal mid-width × `2.0 mm` deep smooth C1 S-curve U-groove (`R1.0 mm` top lip fillet, `R1.5 mm` bottom trough fillet, `6.5 mm` flat ironed floor)
  - **Rows & typography:** 3 uniform `44.0 mm` visual-height rows (`Y = 144, 90, 36 mm`), proportionally spaced, complete A–Z single-stroke geometric sans-serif in Handwriting Without Tears (HWT) stroke order
  - **Flush 2-color inlays:** `Ø4.5 × 0.40 mm` starting dots in each groove floor + `0.60 mm` flush tab inlay with body-color knocked-out tab text
  - **Default print profile:** `0.12 mm High Quality`, `15%` Gyroid infill, **All Top Surfaces Ironing** (`45 mm/s`, `10%` flow, `0.15 mm` spacing), Textured PEI Plate, Bambu Lab X2D dual-nozzle layout (also opens cleanly in Bambu Studio / OrcaSlicer for any ≥200×200 mm printer—just select your printer preset before slicing)

## Prerequisites

- **Python 3.9+** (stdlib only; uses `numpy` if installed for faster STL welding and `Pillow` if installed for titled PNG previews)
- **OpenSCAD** installed on `PATH` (or standard macOS/Linux/Windows location). Install on macOS with `brew install openscad`, on Ubuntu/Debian with `sudo apt install openscad`.

## Workflow

1. **Validate the name** from the user's request (`1–4` letters `A–Z`, case-insensitive). If the user specifies a custom accent color (e.g., blue `#0078BF`, green `#00AE42`, purple `#5E43B7`) or body color, pass `--accent-color` / `--body-color`.
2. **Run the generator script** located at `scripts/generate_tracebox.py` relative to this `SKILL.md`:

   ```bash
   python3 <path-to-skill>/scripts/generate_tracebox.py <NAME> --out-dir <output-dir> --preview
   ```

   ### Options
   - `name` — Required. 1–4 letters `A–Z` (e.g., `JACK`, `CLAY`, `LISA`, `LEO`, `BO`).
   - `--out <file.3mf>` — Explicit output `.3mf` path (default: `<out-dir>/TraceBox_<Name>.3mf`).
   - `--out-dir <dir>` — Output directory when `--out` is omitted (default: `.`).
   - `--body-color "#FFFFFF"` — Filament hex color for Extruder 1 / body (default: `#FFFFFF` Jade White).
   - `--accent-color "#EC008C"` — Filament hex color for Extruder 2 / start dots & tab inlay (default: `#EC008C` Magenta).
   - `--tab-x 12.0` — Staggered top tab X offset in mm (`12.0` to `154.0`, default `12.0`).
   - `--preview` — Also render a top-down preview PNG (`*_preview.png`) alongside the `.3mf`.
   - `--openscad <path>` — Override path to the OpenSCAD binary if not auto-detected.

3. **Verify the result:**
   - Confirm the script prints valid build-plate bounds (`X=[36.00..236.00]`, `Y=[15.00..208.00]`, `Z=[0.00..4.50]`) and exits `0`.
   - If `--preview` was used, inspect the generated `*_preview.png` to confirm letter spacing, starting dots, and tab text look clean.
   - Return the `.3mf` file path to the user so they can open it directly in Bambu Studio or OrcaSlicer, slice, and print.
