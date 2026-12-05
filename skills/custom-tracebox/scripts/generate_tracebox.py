#!/usr/bin/env python3
"""
Custom TraceBox Name Plate Generator (Standalone & Portable)

Generates a 2-color Bambu Studio .3mf alphabet tracing plate matching the exact
TraceBox hardware specification for any 1-to-4-letter name (A-Z):
  - Body: 200.0 x 180.0 x 4.5 mm (R9.0 mm rounded corners)
  - Top Grab-Tab: 34.0 x 13.0 mm (R5.0 mm corners, total height 193.0 mm)
  - Grooves: 9.5 mm mid-width x 2.0 mm deep smooth C1 S-curve U-profile
             (R1.0 mm top lip fillet, R1.5 mm bottom trough fillet, 6.5 mm flat floor)
  - Layout: 3 uniform 44.0 mm visual-height rows, proportionally spaced
  - Letters: Complete A-Z single-stroke geometric sans-serif in HWT stroke order
  - 2-Color Partition:
      Extruder 1 (Aux Nozzle / Body): Jade White (#FFFFFF) + flush White tab text
      Extruder 2 (Main Nozzle / Accent): Magenta (#EC008C) flush start dots + tab inlay
  - Print Settings: 0.12 mm High Quality, 15% Gyroid, All Top Surfaces Ironing (45 mm/s)

Requirements:
  - Python 3.9+ (stdlib only; uses numpy if installed for faster STL processing)
  - OpenSCAD (Manifold backend recommended)
  - Optional: Pillow (PIL) for titled PNG preview header

Usage:
  python3 generate_tracebox.py JACK
  python3 generate_tracebox.py MAYA --accent-color "#0078BF" --preview
  python3 generate_tracebox.py LEO --out ./P00_Leo_Name_Plate.3mf
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

try:
    import numpy as np  # type: ignore
except ImportError:
    np = None

# ---------------------------------------------------------------------------
# Skill-Relative Paths & TraceBox Constants (mm)
# ---------------------------------------------------------------------------
SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = SKILL_DIR / "assets" / "x2d_project_template.json"

MAX_NAME_LENGTH = 4

BODY_W = 200.0
BODY_H = 180.0
BODY_R = 9.0
PLATE_THICKNESS = 4.5
TAB_W = 34.0
TAB_H = 13.0
TAB_R = 5.0
LETTER_VISUAL_H = 44.0

# Smooth C1 S-curve U-groove connecting Z=2.5 (flat floor) to Z=4.5 (flat top)
GROOVE_DEPTH = 2.0
GROOVE_FLOOR_Z = PLATE_THICKNESS - GROOVE_DEPTH  # 2.5 mm
GROOVE_R_TOP = 1.0
GROOVE_R_BOT = 1.5
GROOVE_FLOOR_HALF_W = 3.25  # 6.5 mm flat ironed floor (fits Ø4.5 mm dot with 1.0 mm margin each side)
_COS_THETA = 1.0 - GROOVE_DEPTH / (GROOVE_R_TOP + GROOVE_R_BOT)
_SIN_THETA = math.sqrt(1.0 - _COS_THETA ** 2)
GROOVE_INFLECT_Z = GROOVE_FLOOR_Z + GROOVE_R_BOT * (1.0 - _COS_THETA)  # 3.70 mm
GROOVE_TOP_HALF_W = GROOVE_FLOOR_HALF_W + (GROOVE_R_TOP + GROOVE_R_BOT) * _SIN_THETA  # 5.70 mm

DOT_DIAMETER = 4.5
DOT_DEPTH = 0.40  # flush inset into groove floor (Z = 2.10..2.50)
INLAY_DEPTH = 0.60  # flush top inlay for tab (Z = 3.90..4.50)

# Build plate placement on 256x256 mm bed (clears X2D left exclusion zone X < 20.5 mm)
PLATE_TX = 36.0
PLATE_TY = 15.0


def groove_half_width_at_z(z: float) -> float:
    if z <= GROOVE_FLOOR_Z:
        return GROOVE_FLOOR_HALF_W
    if z >= PLATE_THICKNESS:
        return GROOVE_TOP_HALF_W
    if z <= GROOVE_INFLECT_Z:
        dz = (GROOVE_FLOOR_Z + GROOVE_R_BOT) - z
        return GROOVE_FLOOR_HALF_W + math.sqrt(max(0.0, GROOVE_R_BOT ** 2 - dz ** 2))
    dz = z - (PLATE_THICKNESS - GROOVE_R_TOP)
    return GROOVE_TOP_HALF_W - math.sqrt(max(0.0, GROOVE_R_TOP ** 2 - dz ** 2))


# ---------------------------------------------------------------------------
# Complete A–Z Single-Stroke Geometric Sans-Serif Library (HWT Stroke Order)
# Normalized coordinates: v in [0, 1], u in [0, w_ratio].
# Returns: (w_ratio, list_of_strokes, start_dot_uv)
# ---------------------------------------------------------------------------
def sample_arc(
    cx: float, cy: float, rx: float, ry: float, a0_deg: float, a1_deg: float, n: int = 24
) -> list[tuple[float, float]]:
    return [
        (
            cx + rx * math.cos(math.radians(a0_deg + (a1_deg - a0_deg) * i / n)),
            cy + ry * math.sin(math.radians(a0_deg + (a1_deg - a0_deg) * i / n)),
        )
        for i in range(n + 1)
    ]


def get_letter_geometry(ch: str) -> tuple[float, list[list[tuple[float, float]]], tuple[float, float]]:
    ch = ch.upper()
    if ch == "A":
        w = 0.70
        v_bar = 0.30
        u_l = (w / 2.0) * v_bar
        return w, [[(w / 2.0, 1.0), (0.0, 0.0)], [(w / 2.0, 1.0), (w, 0.0)], [(u_l, v_bar), (w - u_l, v_bar)]], (w / 2.0, 1.0)
    if ch == "B":
        w = 0.70
        r_top = 0.24
        r_bot = 0.26
        rx_t = 0.30
        rx_b = 0.34
        x_t = w - 0.04 - rx_t
        x_b = w - rx_b
        top_bump = [(0.0, 1.0), (x_t, 1.0)] + sample_arc(x_t, 1.0 - r_top, rx_t, r_top, 90, -90, 20) + [(0.0, 1.0 - 2 * r_top)]
        bot_bump = [(0.0, 2 * r_bot), (x_b, 2 * r_bot)] + sample_arc(x_b, r_bot, rx_b, r_bot, 90, -90, 20) + [(0.0, 0.0)]
        return w, [[(0.0, 1.0), (0.0, 0.0)], top_bump, bot_bump], (0.0, 1.0)
    if ch == "C":
        w = 0.64
        arc = sample_arc(w * 0.56, 0.5, w * 0.56, 0.5, 42, 318, 36)
        return w, [arc], arc[0]
    if ch == "D":
        w = 0.64
        rx = w * 0.62
        x_j = w - rx
        curve = [(0.0, 1.0), (x_j, 1.0)] + sample_arc(x_j, 0.5, rx, 0.5, 90, -90, 28) + [(0.0, 0.0)]
        return w, [[(0.0, 1.0), (0.0, 0.0)], curve], (0.0, 1.0)
    if ch == "E":
        w = 0.56
        return w, [[(0.0, 1.0), (0.0, 0.0)], [(0.0, 1.0), (w, 1.0)], [(0.0, 0.52), (w * 0.85, 0.52)], [(0.0, 0.0), (w, 0.0)]], (0.0, 1.0)
    if ch == "F":
        w = 0.56
        return w, [[(0.0, 1.0), (0.0, 0.0)], [(0.0, 1.0), (w, 1.0)], [(0.0, 0.52), (w * 0.85, 0.52)]], (0.0, 1.0)
    if ch == "G":
        w = 0.72
        cx = w * 0.50
        rx = w * 0.50
        arc = sample_arc(cx, 0.5, rx, 0.5, 40, 352, 40)
        bar_end = arc[-1]
        bar = [(cx + 0.08, 0.42), (bar_end[0], 0.42), (bar_end[0], 0.14)]
        return w, [arc, bar], arc[0]
    if ch == "H":
        w = 0.62
        return w, [[(0.0, 1.0), (0.0, 0.0)], [(w, 1.0), (w, 0.0)], [(0.0, 0.50), (w, 0.50)]], (0.0, 1.0)
    if ch == "I":
        w = 0.0
        return w, [[(0.0, 1.0), (0.0, 0.0)]], (0.0, 1.0)
    if ch == "J":
        w = 0.50
        r = w / 2.0
        hook = [(w, 1.0), (w, r)] + sample_arc(r, r, r, r, 0, -175, 22)
        return w, [hook], (w, 1.0)
    if ch == "K":
        w = 0.60
        return w, [[(0.0, 1.0), (0.0, 0.0)], [(w, 1.0), (0.0, 0.44)], [(0.16, 0.53), (w, 0.0)]], (0.0, 1.0)
    if ch == "L":
        w = 0.56
        return w, [[(0.0, 1.0), (0.0, 0.0), (w, 0.0)]], (0.0, 1.0)
    if ch == "M":
        w = 0.86
        return w, [[(0.0, 1.0), (0.0, 0.0)], [(0.0, 1.0), (w / 2.0, 0.30), (w, 1.0), (w, 0.0)]], (0.0, 1.0)
    if ch == "N":
        w = 0.68
        return w, [[(0.0, 1.0), (0.0, 0.0)], [(0.0, 1.0), (w, 0.0), (w, 1.0)]], (0.0, 1.0)
    if ch == "O":
        w = 0.70
        arc = sample_arc(w / 2.0, 0.5, w / 2.0, 0.5, 90, 450, 44)
        return w, [arc], (w / 2.0, 1.0)
    if ch == "P":
        w = 0.66
        r = 0.28
        rx = 0.33
        x_j = w - rx
        bowl = [(0.0, 1.0), (x_j, 1.0)] + sample_arc(x_j, 1.0 - r, rx, r, 90, -90, 22) + [(0.0, 1.0 - 2 * r)]
        return w, [[(0.0, 1.0), (0.0, 0.0)], bowl], (0.0, 1.0)
    if ch == "Q":
        w = 0.70
        arc = sample_arc(w / 2.0, 0.5, w / 2.0, 0.5, 90, 450, 44)
        tail = [(w * 0.64, 0.22), (w * 0.98, -0.04)]
        return w, [arc, tail], (w / 2.0, 1.0)
    if ch == "R":
        w = 0.68
        r = 0.27
        rx = 0.33
        x_j = w - rx
        bowl = [(0.0, 1.0), (x_j, 1.0)] + sample_arc(x_j, 1.0 - r, rx, r, 90, -90, 22) + [(0.0, 1.0 - 2 * r)]
        leg = [(w * 0.52, 1.0 - 2 * r), (w, 0.0)]
        return w, [[(0.0, 1.0), (0.0, 0.0)], bowl, leg], (0.0, 1.0)
    if ch == "S":
        w = 0.62
        cx = w / 2.0
        top_arc = sample_arc(cx, 0.75, w * 0.46, 0.25, 25, 270, 28)
        bot_arc = sample_arc(cx, 0.25, w * 0.50, 0.25, 90, -155, 28)
        return w, [top_arc + bot_arc[1:]], top_arc[0]
    if ch == "T":
        w = 0.62
        return w, [[(w / 2.0, 1.0), (w / 2.0, 0.0)], [(0.0, 1.0), (w, 1.0)]], (w / 2.0, 1.0)
    if ch == "U":
        w = 0.64
        r = w / 2.0
        stroke = [(0.0, 1.0), (0.0, r)] + sample_arc(r, r, r, r, 180, 360, 26) + [(w, 1.0)]
        return w, [stroke], (0.0, 1.0)
    if ch == "V":
        w = 0.66
        return w, [[(0.0, 1.0), (w / 2.0, 0.0), (w, 1.0)]], (0.0, 1.0)
    if ch == "W":
        w = 0.92
        return w, [[(0.0, 1.0), (w * 0.24, 0.0), (w * 0.50, 0.64), (w * 0.76, 0.0), (w, 1.0)]], (0.0, 1.0)
    if ch == "X":
        w = 0.64
        return w, [[(0.0, 1.0), (w, 0.0)], [(w, 1.0), (0.0, 0.0)]], (0.0, 1.0)
    if ch == "Y":
        w = 0.64
        return w, [[(0.0, 1.0), (w / 2.0, 0.46)], [(w, 1.0), (w / 2.0, 0.46), (w / 2.0, 0.0)]], (0.0, 1.0)
    if ch == "Z":
        w = 0.62
        return w, [[(0.0, 1.0), (w, 1.0), (0.0, 0.0), (w, 0.0)]], (0.0, 1.0)
    raise ValueError(f"Unsupported character: {ch!r} (only A-Z are supported)")


def layout_proportional_row(chars: list[str], cy: float, visual_height: float):
    """Place 1-4 characters centered horizontally on BODY_W with equal edge-to-edge gaps."""
    hc = visual_height - 9.5
    specs = []
    for ch in chars:
        w_ratio, norm_strokes, dot_uv = get_letter_geometry(ch)
        wc = w_ratio * hc
        vis_w = wc + 9.5
        specs.append((ch, wc, vis_w, norm_strokes, dot_uv))

    n = len(specs)
    total_vis_w = sum(s[2] for s in specs)

    if n == 1:
        gap_mm = 0.0
    else:
        # Target 18 mm side margins (BODY_W - 36.0 = 164 mm), capped at 17 mm inter-letter gap.
        # For unusually wide 4-letter names (e.g. W/M combinations), relax side margins down to 10 mm
        # while keeping at least a 4.5 mm gap between grooves.
        gap_mm = min(17.0, (BODY_W - 36.0 - total_vis_w) / (n - 1))
        if gap_mm < 4.5:
            gap_mm = max(4.5, (BODY_W - 20.0 - total_vis_w) / (n - 1))

    row_total_w = total_vis_w + gap_mm * max(0, n - 1)
    x_cursor = (BODY_W - row_total_w) / 2.0
    y0 = cy - hc / 2.0

    placed = []
    for ch, wc, vis_w, norm_strokes, (du, dv) in specs:
        x0 = x_cursor + 4.75
        strokes_mm = [[(x0 + u * hc, y0 + v * hc) for (u, v) in st] for st in norm_strokes]
        dot_mm = (x0 + du * hc, y0 + dv * hc)
        placed.append((ch, strokes_mm, dot_mm))
        x_cursor += vis_w + gap_mm
    return placed


# ---------------------------------------------------------------------------
# OpenSCAD Discovery & Execution
# ---------------------------------------------------------------------------
def find_openscad(override: str | None = None) -> str:
    if override:
        p = Path(override)
        if p.exists():
            return str(p)
        raise FileNotFoundError(f"OpenSCAD binary not found at: {override}")

    found = shutil.which("openscad")
    if found:
        return found

    candidates = [
        "/opt/homebrew/bin/openscad",
        "/usr/local/bin/openscad",
        "/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD",
        "/usr/bin/openscad",
        r"C:\Program Files\OpenSCAD\openscad.exe",
    ]
    for c in candidates:
        if Path(c).exists():
            return c

    raise FileNotFoundError(
        "OpenSCAD not found on PATH or standard install locations. "
        "Install OpenSCAD (e.g., `brew install openscad` on macOS, `apt install openscad` on Linux) "
        "or pass `--openscad /path/to/openscad`."
    )


def scad_stroke_2d_module(name: str, all_strokes: list[list[tuple[float, float]]]) -> str:
    lines = [f"module {name}() {{", "  union() {"]
    for st in all_strokes:
        for i in range(len(st) - 1):
            x0, y0 = st[i]
            x1, y1 = st[i + 1]
            lines.append(
                f"    hull() {{ translate([{x0:.4f}, {y0:.4f}]) circle(r=0.05, $fn=12); "
                f"translate([{x1:.4f}, {y1:.4f}]) circle(r=0.05, $fn=12); }}"
            )
    lines.append("  }")
    lines.append("}")
    return "\n".join(lines)


def scad_groove_cutter_module(name: str, stroke_mod: str, n_slices: int = 24) -> str:
    dz = GROOVE_DEPTH / n_slices
    lines = [f"module {name}() {{", "  union() {"]
    for i in range(n_slices):
        z0 = GROOVE_FLOOR_Z + i * dz
        z_mid = z0 + 0.5 * dz
        r = groove_half_width_at_z(z_mid) - 0.05
        h = dz + (0.04 if i == n_slices - 1 else 0.005)
        lines.append(
            f"    translate([0, 0, {z0:.4f}]) linear_extrude(height={h:.4f}) "
            f"offset(r={r:.4f}, $fn=24) {stroke_mod}();"
        )
    lines.append("  }")
    lines.append("}")
    return "\n".join(lines)


def run_openscad_stl(openscad_bin: str, scad_path: Path, stl_path: Path, part_name: str) -> None:
    cmd = [
        openscad_bin,
        "--backend=manifold",
        "--export-format",
        "binstl",
        "-D",
        f'part="{part_name}"',
        "-o",
        str(stl_path),
        str(scad_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 and "manifold" in (proc.stderr or "").lower():
        # Fallback for older OpenSCAD builds without --backend=manifold
        cmd_fallback = [
            openscad_bin,
            "-D",
            f'part="{part_name}"',
            "-o",
            str(stl_path),
            str(scad_path),
        ]
        proc = subprocess.run(cmd_fallback, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"OpenSCAD failed ({scad_path.name}, {part_name}):\n{proc.stderr}")


def read_binary_stl(stl_path: Path) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    """Read binary STL and weld duplicate vertices (fast numpy path with stdlib fallback)."""
    data = stl_path.read_bytes()
    n_tris = struct.unpack_from("<I", data, 80)[0]
    if n_tris == 0:
        return [], []

    if np is not None:
        dtype = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("attr", "<u2")])
        arr = np.frombuffer(data, dtype=dtype, offset=84, count=n_tris)
        raw_v = arr["v"].reshape(-1, 3)
        q = np.round(raw_v * 2000.0).astype(np.int64)
        _, idx, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
        verts = raw_v[idx].astype(np.float32).tolist()
        faces = inv.reshape(-1, 3).astype(np.int32).tolist()
        return verts, faces

    # Pure Python stdlib fallback
    vert_map: dict[tuple[int, int, int], int] = {}
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    offset = 84
    tri_struct = struct.Struct("<12fH")
    for _ in range(n_tris):
        vals = tri_struct.unpack_from(data, offset)
        offset += 50
        tri_idx = []
        for k in range(3):
            x, y, z = vals[3 + 3 * k], vals[4 + 3 * k], vals[5 + 3 * k]
            key = (round(x * 2000.0), round(y * 2000.0), round(z * 2000.0))
            vi = vert_map.get(key)
            if vi is None:
                vi = len(verts)
                vert_map[key] = vi
                verts.append((x, y, z))
            tri_idx.append(vi)
        faces.append((tri_idx[0], tri_idx[1], tri_idx[2]))
    return verts, faces


# ---------------------------------------------------------------------------
# Bambu Studio X2D 2-Color .3mf Packager
# ---------------------------------------------------------------------------
def normalize_hex_color(color: str) -> str:
    c = color.strip().upper()
    if not c.startswith("#"):
        c = "#" + c
    if not re.fullmatch(r"#[0-9A-F]{6}", c):
        raise ValueError(f"Invalid hex color {color!r}; expected #RRGGBB (e.g. #EC008C)")
    return c


def build_x2d_project_settings(
    body_color: str,
    accent_color: str,
    wipe_tower_xy: tuple[float, float],
) -> dict:
    with open(TEMPLATE_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    n_fil = 2
    non_fil_len4 = {"printable_area", "head_wrap_detect_zone"}
    for k, v in list(cfg.items()):
        if isinstance(v, list) and len(v) == 4 and k not in non_fil_len4:
            cfg[k] = [v[0]] * n_fil

    cfg["filament_dev_ams_drying_ams_limitations"] = ["1", "0"] * n_fil
    cfg["filament_dev_ams_drying_temperature"] = ["45"] * (4 * n_fil)
    cfg["filament_dev_ams_drying_time"] = ["12"] * (4 * n_fil)
    cfg["flush_volumes_vector"] = ["140"] * (2 * n_fil)
    mat = ["0", "220", "320", "0"]
    cfg["flush_volumes_matrix"] = mat + mat

    cfg["filament_colour"] = [body_color, accent_color]
    cfg["filament_settings_id"] = [
        "Bambu PLA Basic @BBL X2D 0.4 nozzle",
        "Bambu PLA Basic @BBL X2D 0.4 nozzle",
    ]
    cfg["filament_type"] = ["PLA", "PLA"]
    cfg["filament_vendor"] = ["Bambu Lab", "Bambu Lab"]
    cfg["filament_colour_type"] = ["1", "1"]
    cfg["default_filament_colour"] = ["", ""]
    cfg["filament_max_volumetric_speed"] = ["21", "21"]
    cfg["filament_nozzle_map"] = ["1", "0"]
    cfg["filament_extruder_variant"] = ["Bowden Standard", "Direct Drive Standard"]

    cfg["printer_settings_id"] = "Bambu Lab X2D 0.4 nozzle"
    cfg["print_settings_id"] = "0.12mm High Quality @BBL X2D"
    cfg["curr_bed_type"] = "Textured PEI Plate"
    cfg["layer_height"] = "0.12"
    cfg["sparse_infill_pattern"] = "gyroid"
    cfg["sparse_infill_density"] = "15%"
    cfg["ironing_type"] = "top"
    cfg["ironing_flow"] = "10%"
    cfg["ironing_speed"] = "45"
    cfg["ironing_spacing"] = "0.15"
    cfg["enable_support"] = "0"
    cfg["enable_prime_tower"] = "1"
    cfg["prime_tower_width"] = "45"
    cfg["prime_tower_rib_wall"] = "0"
    cfg["prime_tower_flat_ironing"] = "0"
    cfg["wipe_tower_x"] = [f"{wipe_tower_xy[0]:.2f}"]
    cfg["wipe_tower_y"] = [f"{wipe_tower_xy[1]:.2f}"]
    return cfg


def write_tracebox_3mf(
    out_path: Path,
    name_upper: str,
    parts: list[dict],
    body_color: str,
    accent_color: str,
    wipe_tower_xy: tuple[float, float],
) -> None:
    res_xml, comps_xml, part_entries = [], [], []
    xs, ys, zs = [], [], []
    pid = 1

    for part in parts:
        verts, faces = part["verts"], part["faces"]
        for vx, vy, vz in verts:
            xs.append(vx)
            ys.append(vy)
            zs.append(vz)
        vs = "".join(f'<vertex x="{p[0]:.4f}" y="{p[1]:.4f}" z="{p[2]:.4f}"/>' for p in verts)
        ts = "".join(f'<triangle v1="{t[0]}" v2="{t[1]}" v3="{t[2]}"/>' for t in faces)
        res_xml.append(
            f'<object id="{pid}" type="model"><mesh><vertices>{vs}</vertices>'
            f'<triangles>{ts}</triangles></mesh></object>'
        )
        comps_xml.append(
            f'<component objectid="{pid}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>'
        )
        part_entries.append(
            f'<part id="{pid}" subtype="normal_part">'
            f'<metadata key="name" value="{part["name"]}"/>'
            f'<metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>'
            f'<metadata key="extruder" value="{part["extruder"]}"/>'
            f'</part>'
        )
        pid += 1

    x_min, x_max = min(xs) + PLATE_TX, max(xs) + PLATE_TX
    y_min, y_max = min(ys) + PLATE_TY, max(ys) + PLATE_TY
    z_min, z_max = min(zs), max(zs)

    print(
        f"  Bounds: X=[{x_min:.2f}..{x_max:.2f}] (L={x_min:.1f}, R={256.0 - x_max:.1f}), "
        f"Y=[{y_min:.2f}..{y_max:.2f}] (B={y_min:.1f}, T={256.0 - y_max:.1f}), "
        f"Z=[{z_min:.2f}..{z_max:.2f}]"
    )
    assert x_min >= 25.0 and x_max <= 241.0, f"X out of bounds: [{x_min:.2f}..{x_max:.2f}]"
    assert y_min >= 15.0 and y_max <= 241.0, f"Y out of bounds: [{y_min:.2f}..{y_max:.2f}]"
    assert abs(z_min) < 1e-3, f"Plate not flat on bed: Z_min={z_min:.4f}"

    oid = pid
    res_xml.append(
        f'<object id="{oid}" type="model"><components>{"".join(comps_xml)}</components></object>'
    )

    model_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<model unit="millimeter" xml:lang="en-US" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
        'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021">\n'
        '<metadata name="Application">BambuStudio-02.09.01.70</metadata>\n'
        '<metadata name="BambuStudio:3mfVersion">1</metadata>\n'
        f'<metadata name="Title">TraceBox Custom Name Plate — {name_upper}</metadata>\n'
        f'<resources>{"".join(res_xml)}</resources>\n'
        f'<build><item objectid="{oid}" transform="1 0 0 0 1 0 0 0 1 {PLATE_TX:.4f} {PLATE_TY:.4f} 0" printable="1"/></build>\n'
        '</model>\n'
    )

    model_settings_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<config>\n'
        f'<object id="{oid}">'
        f'<metadata key="name" value="P00_{name_upper}_Name_Plate"/>'
        '<metadata key="extruder" value="1"/>'
        f'{"".join(part_entries)}'
        '</object>\n'
        '<plate>\n'
        '  <metadata key="plater_id" value="1"/>\n'
        f'  <metadata key="plater_name" value="P00 {name_upper}"/>\n'
        '  <metadata key="locked" value="false"/>\n'
        '  <metadata key="filament_map_mode" value="Auto For Flush"/>\n'
        '  <metadata key="filament_maps" value="2 1"/>\n'
        '  <metadata key="filament_volume_maps" value="0 0"/>\n'
        '  <model_instance>\n'
        f'    <metadata key="object_id" value="{oid}"/>\n'
        '    <metadata key="instance_id" value="0"/>\n'
        '    <metadata key="identify_id" value="101"/>\n'
        '  </model_instance>\n'
        '</plate>\n'
        '</config>\n'
    )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
        '  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
        '  <Default Extension="config" ContentType="application/octet-stream"/>\n'
        '</Types>\n'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        '  <Relationship Target="/3D/3dmodel.model" Id="rel-1" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
        '</Relationships>\n'
    )

    proj_cfg = build_x2d_project_settings(
        body_color=body_color,
        accent_color=accent_color,
        wipe_tower_xy=wipe_tower_xy,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model_xml)
        z.writestr("Metadata/model_settings.config", model_settings_xml)
        z.writestr("Metadata/project_settings.config", json.dumps(proj_cfg, indent=4))


# ---------------------------------------------------------------------------
# Main Name Plate Generation
# ---------------------------------------------------------------------------
def validate_name(raw_name: str) -> str:
    name = raw_name.strip().upper()
    if not name:
        raise ValueError("Name cannot be empty.")
    if not re.fullmatch(r"[A-Z]+", name):
        raise ValueError(f"Name {raw_name!r} must contain only English letters A-Z (no spaces, numbers, or punctuation).")
    if len(name) > MAX_NAME_LENGTH:
        raise ValueError(
            f"Name {name!r} has {len(name)} letters, which exceeds the maximum of {MAX_NAME_LENGTH} letters "
            f"for a standard 200x180 mm TraceBox plate with 44 mm grooved letters."
        )
    return name


def hex_to_rgb01(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def generate_tracebox_plate(
    raw_name: str,
    out_path: Path,
    body_color: str = "#FFFFFF",
    accent_color: str = "#EC008C",
    tab_x: float = 12.0,
    openscad_bin: str | None = None,
    render_preview: bool = False,
) -> tuple[Path, Path | None]:
    name_upper = validate_name(raw_name)
    body_color = normalize_hex_color(body_color)
    accent_color = normalize_hex_color(accent_color)

    if not (12.0 <= tab_x <= 154.0):
        raise ValueError(f"--tab-x must be between 12.0 and 154.0 mm, got {tab_x}")

    scad_bin = find_openscad(openscad_bin)
    chars = list(name_upper)

    row_ys = [144.0, 90.0, 36.0]
    all_strokes = []
    all_dots = []
    for ry in row_ys:
        placed = layout_proportional_row(chars, ry, LETTER_VISUAL_H)
        for _, sts, dot in placed:
            all_strokes.extend(sts)
            all_dots.append(dot)

    dots_scad = "\n".join(
        f"    translate([{dx:.4f}, {dy:.4f}, {GROOVE_FLOOR_Z - DOT_DEPTH:.4f}]) "
        f"cylinder(d={DOT_DIAMETER:.4f}, h={DOT_DEPTH:.4f}, $fn=36);"
        for dx, dy in all_dots
    )

    tab_cx = tab_x + TAB_W / 2.0
    tab_cy = BODY_H + TAB_H / 2.0 - 0.3
    font_size = 7.0

    scad_code = f"""
part = "white";
$fn = 48;

module rounded_rect(w, h, r) {{
  offset(r=r) offset(r=-r) square([w, h]);
}}

module plate_2d() {{
  union() {{
    rounded_rect({BODY_W:.2f}, {BODY_H:.2f}, {BODY_R:.2f});
    translate([{tab_x:.2f}, {BODY_H - 6.0:.2f}])
      rounded_rect({TAB_W:.2f}, {TAB_H + 6.0:.2f}, {TAB_R:.2f});
  }}
}}

module tab_inlay_2d() {{
  intersection() {{
    plate_2d();
    translate([{tab_x:.2f}, {BODY_H:.2f}])
      square([{TAB_W:.2f}, {TAB_H + 1.0:.2f}]);
  }}
}}

module tab_text_2d() {{
  translate([{tab_cx:.2f}, {tab_cy:.2f}])
    text("{name_upper}", size={font_size:.2f}, font="Helvetica:style=Bold", halign="center", valign="center", $fn=24);
}}

{scad_stroke_2d_module("strokes_2d", all_strokes)}
{scad_groove_cutter_module("grooves_3d", "strokes_2d", n_slices=24)}

module dots_3d() {{
  union() {{
{dots_scad}
  }}
}}

module part_accent() {{
  union() {{
    dots_3d();
    translate([0, 0, {PLATE_THICKNESS - INLAY_DEPTH:.4f}])
      linear_extrude(height={INLAY_DEPTH:.4f})
        difference() {{
          tab_inlay_2d();
          tab_text_2d();
        }}
  }}
}}

module part_body() {{
  difference() {{
    linear_extrude(height={PLATE_THICKNESS:.4f}) plate_2d();
    grooves_3d();
    dots_3d();
    translate([0, 0, {PLATE_THICKNESS - INLAY_DEPTH:.4f}])
      linear_extrude(height={INLAY_DEPTH + 0.1:.4f})
        difference() {{
          tab_inlay_2d();
          tab_text_2d();
        }}
  }}
}}

if (part == "white") part_body();
else if (part == "accent") part_accent();
"""

    print(f"Generating Custom TraceBox plate for '{name_upper}' (200x193x4.5 mm, 2-color)...")
    preview_out: Path | None = None

    with tempfile.TemporaryDirectory(prefix=f"tracebox_{name_upper.lower()}_") as tmp:
        work_dir = Path(tmp)
        scad_path = work_dir / f"P00_{name_upper}.scad"
        scad_path.write_text(scad_code, encoding="utf-8")

        parts = []
        for p_key, p_name, ext in [("white", "Body_Plate", 1), ("accent", "Accent_Dots_and_Tab", 2)]:
            stl_path = work_dir / f"P00_{name_upper}_{p_key}.stl"
            run_openscad_stl(scad_bin, scad_path, stl_path, p_key)
            verts, faces = read_binary_stl(stl_path)
            z_vals = [v[2] for v in verts]
            print(f"  {p_name:<22s} {len(faces):7,d} tris  Z=[{min(z_vals):.2f}, {max(z_vals):.2f}]")
            parts.append({"name": p_name, "extruder": ext, "verts": verts, "faces": faces})

        wt_xy = (170.0, 216.0) if tab_x < 85.0 else (45.0, 216.0)
        write_tracebox_3mf(
            out_path=out_path,
            name_upper=name_upper,
            parts=parts,
            body_color=body_color,
            accent_color=accent_color,
            wipe_tower_xy=wt_xy,
        )
        print(f"  Wrote 3MF: {out_path} ({out_path.stat().st_size / 1024.0:.1f} KB)")

        if render_preview:
            ar, ag, ab = hex_to_rgb01(accent_color)
            prev_scad = work_dir / f"P00_{name_upper}_prev.scad"
            prev_scad.write_text(
                scad_code.split('if (part == "white")')[0]
                + f"""
color([0.74, 0.80, 0.88]) intersection() {{ part_body(); translate([-5, -5, -1]) cube([220, 220, 5.45]); }}
color([0.97, 0.98, 0.99]) intersection() {{ part_body(); translate([-5, -5, 4.45]) cube([220, 220, 1.0]); }}
color([{ar:.3f}, {ag:.3f}, {ab:.3f}]) part_accent();
""",
                encoding="utf-8",
            )
            preview_out = out_path.with_name(out_path.stem + "_preview.png")
            prev_raw = work_dir / "top.png"
            subprocess.run(
                [
                    scad_bin,
                    "--backend=manifold",
                    "--render",
                    "--projection=ortho",
                    "--camera=100,96,0,0,0,0,610",
                    "--imgsize=640,640",
                    "--colorscheme=Tomorrow",
                    "-o",
                    str(prev_raw),
                    str(prev_scad),
                ],
                check=True,
                capture_output=True,
            )
            try:
                from PIL import Image, ImageDraw, ImageFont  # type: ignore

                im = Image.open(prev_raw).convert("RGB")
                sheet = Image.new("RGB", (720, 760), (255, 255, 255))
                draw = ImageDraw.Draw(sheet)
                try:
                    font_lbl = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 20)
                except Exception:
                    font_lbl = ImageFont.load_default()
                draw.text(
                    (24, 18),
                    f"P00 — {name_upper} (TRACEBOX CUSTOM NAME PLATE, 200×193 mm)",
                    fill=(17, 24, 39),
                    font=font_lbl,
                )
                sheet.paste(im.resize((680, 680), Image.Resampling.LANCZOS), (20, 56))
                sheet.save(preview_out)
            except ImportError:
                shutil.copy2(prev_raw, preview_out)
            print(f"  Wrote preview: {preview_out}")

    return out_path, preview_out


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a custom TraceBox 2-color alphabet tracing plate (.3mf) for any 1-to-4-letter name."
    )
    parser.add_argument(
        "name",
        help="Name to engrave (1 to 4 English letters A-Z, e.g. JACK, CLAY, LISA, LEO).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Explicit output .3mf file path (default: <out-dir>/TraceBox_<Name>.3mf).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("."),
        help="Output directory when --out is not specified (default: current directory).",
    )
    parser.add_argument(
        "--body-color",
        default="#FFFFFF",
        help="Body filament hex color (default: #FFFFFF Jade White).",
    )
    parser.add_argument(
        "--accent-color",
        default="#EC008C",
        help="Start dots + tab inlay filament hex color (default: #EC008C Magenta).",
    )
    parser.add_argument(
        "--tab-x",
        type=float,
        default=12.0,
        help="Staggered top tab X offset in mm, 12.0..154.0 (default: 12.0 for P00 slot).",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Also render a top-down preview PNG alongside the .3mf.",
    )
    parser.add_argument(
        "--openscad",
        default=None,
        help="Optional explicit path to the OpenSCAD executable.",
    )
    args = parser.parse_args()

    try:
        clean_name = validate_name(args.name)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    out_path = args.out if args.out is not None else (args.out_dir / f"TraceBox_{clean_name.capitalize()}.3mf")
    generate_tracebox_plate(
        raw_name=clean_name,
        out_path=out_path,
        body_color=args.body_color,
        accent_color=args.accent_color,
        tab_x=args.tab_x,
        openscad_bin=args.openscad,
        render_preview=args.preview,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
