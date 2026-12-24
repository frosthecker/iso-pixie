#!/usr/bin/env python3
"""Procedural 2:1 isometric pixel-art farm asset pack (Pillow only).

The renderer uses the exact 2:1 projection

    screen_x = (x - y)
    screen_y = (x + y) // 2 - z

on the classic design grid, but the grid is rasterised at native 128x128
resolution (``zoom=2``) so outlines, grain and shading are true 1px details.
Sprites are saved with nearest-neighbour resampling (``resample=Image.NEAREST``).
All shapes, shading, outlines, dithering and shadows are generated in code;
no external image or font assets are read.
"""
from __future__ import annotations

import argparse
import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Cozy farm palette
# ---------------------------------------------------------------------------


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def ramp(deep: str, dark: str, mid: str, light: str, highlight: str):
    """A five-step material ramp from shadow to highlight."""
    return (hex_rgb(deep), hex_rgb(dark), hex_rgb(mid), hex_rgb(light), hex_rgb(highlight))


PALETTE = {
    "outline": hex_rgb("#2a1c1c"),
    "shadow": hex_rgb("#48425a"),
    "paper": hex_rgb("#f2ede2"),
    "ink": hex_rgb("#2a2522"),
    "wood": ramp("#482a1d", "#693e24", "#8d552f", "#b17642", "#d39d61"),
    "wood_pale": ramp("#6d4d31", "#967047", "#bb935f", "#d8b57c", "#eed49c"),
    "wood_weathered": ramp("#3e3635", "#5a4c46", "#78675a", "#978573", "#b8a58c"),
    "thatch": ramp("#7c4d20", "#a86926", "#cf9334", "#e7b84e", "#f5da84"),
    "thatch_weathered": ramp("#4a403a", "#66584b", "#85745e", "#a39178", "#c2b094"),
    "terracotta_weathered": ramp("#4e3230", "#72443d", "#94604f", "#b27e68", "#caa085"),
    "hay": ramp("#80551f", "#a87428", "#cd9834", "#e8be50", "#f6dc86"),
    "terracotta": ramp("#56271f", "#853925", "#b45430", "#d77742", "#eda065"),
    "slate": ramp("#29303e", "#3e495a", "#58677a", "#7b8d9e", "#a9b8c2"),
    "stone": ramp("#38383f", "#55565c", "#777873", "#9e9d8f", "#c7c3ad"),
    "plaster": ramp("#8a7a65", "#b6a281", "#d9c6a0", "#eddcb9", "#f7ecd2"),
    "foliage": ramp("#1d3324", "#2c4f2d", "#447236", "#69963f", "#a1c356"),
    "foliage_light": ramp("#35522a", "#537536", "#7a9b43", "#a4c05b", "#cfe18a"),
    "soil": ramp("#2e1c17", "#472a1f", "#633b28", "#825135", "#a46d46"),
    "metal": ramp("#333944", "#535b66", "#7a848d", "#a6afb4", "#d4d8d5"),
    "snow": ramp("#8fa0b5", "#b4c3d2", "#d7e2e8", "#edf3f4", "#ffffff"),
    # --- terrain ramps (cozy Sunnyside palette) ---------------------------
    "grass": ramp("#264a2b", "#356b33", "#4f903e", "#76b34c", "#a8d468"),
    "hedge": ramp("#173222", "#234a2b", "#346a33", "#4c8a3a", "#74ac4a"),
    "earth": ramp("#3a2118", "#57311f", "#7a4528", "#9e6236", "#c1834b"),
    "soil_dry": ramp("#4a2c1c", "#6b3f25", "#8f5530", "#b06d3e", "#cc8b56"),
    "soil_wet": ramp("#1e1310", "#332019", "#4a2e21", "#63402c", "#7e573b"),
    "sand": ramp("#9c7438", "#bf9450", "#dcb86a", "#edd089", "#f7e4ad"),
    "path_dirt": ramp("#5c3e27", "#7b5433", "#9a6d42", "#b78855", "#d0a672"),
    "gravel": ramp("#4f4c48", "#6f6a61", "#8e877a", "#aaa292", "#c6beaa"),
    "cobble": ramp("#38383f", "#55565c", "#777873", "#9e9d8f", "#c7c3ad"),
    "flagstone": ramp("#4c4640", "#6c655b", "#8e8576", "#afa591", "#cbc0a8"),
    "water_deep": ramp("#173f57", "#1f5a72", "#2b7d92", "#3fa0ad", "#6fc4c4"),
    "water_shallow": ramp("#276079", "#377f92", "#4b9fab", "#6cbcc0", "#9bd8d0"),
    "foam": ramp("#8fc9c3", "#b9e2d9", "#d7f2e9", "#eefbf5", "#ffffff"),
    "crop": {
        "wheat": ramp("#6e4a1f", "#9f6b26", "#ce9635", "#e9be55", "#f6dd8a"),
        "corn": ramp("#5b3e1c", "#8d6123", "#c28f2e", "#e4b843", "#f4d878"),
        "carrot": ramp("#74331c", "#a64b20", "#d96b2b", "#ef8d3e", "#f7af61"),
        "cabbage": ramp("#31522d", "#4c7837", "#72a044", "#9ec662", "#cbe294"),
        "pumpkin": ramp("#6b2d18", "#9e461e", "#d46824", "#ec8b2e", "#f6ad49"),
        "potato": ramp("#563d29", "#80603b", "#a98152", "#cba36c", "#e3c596"),
        "tomato": ramp("#641d1c", "#962822", "#c93a2d", "#e45b42", "#f38b68"),
        "sunflower": ramp("#5b3617", "#86501f", "#bc7c25", "#dfa632", "#f2cd5b"),
        "lettuce": ramp("#335a2b", "#507d35", "#78a243", "#a2c75f", "#cde28c"),
        "bean": ramp("#27482a", "#3c6831", "#58893c", "#7cab4d", "#a5c96c"),
        "strawberry": ramp("#641e25", "#962a31", "#c93f43", "#e76661", "#f3988e"),
        "lavender": ramp("#382a59", "#553e7c", "#7653a1", "#9877bd", "#bfa5dc"),
        "onion": ramp("#65442c", "#8e6540", "#bb8855", "#d9aa76", "#edcd9d"),
        "melon": ramp("#35542c", "#537a37", "#7fa346", "#a8c760", "#d1e391"),
    },
    "accent": {
        "glass_lit": hex_rgb("#f2c75c"),
        "glass_warm": hex_rgb("#d98d3c"),
        "glass": hex_rgb("#6e9a97"),
        "glass_light": hex_rgb("#a5cfc7"),
        "glass_dark": hex_rgb("#38545b"),
        "water": hex_rgb("#4e8b9b"),
        "water_light": hex_rgb("#83b9c1"),
        "cream": hex_rgb("#ead8b4"),
        "white": hex_rgb("#f5ecd8"),
        "red": hex_rgb("#b23c2e"),
        "red_light": hex_rgb("#dc6045"),
        "orange": hex_rgb("#d9772c"),
        "orange_light": hex_rgb("#f0a142"),
        "yellow": hex_rgb("#ecc44d"),
        "yellow_light": hex_rgb("#f7df8c"),
        "pink": hex_rgb("#d4868c"),
        "pink_light": hex_rgb("#efb4b2"),
        "purple": hex_rgb("#6c4b8d"),
        "purple_light": hex_rgb("#9c76b9"),
        "rope": hex_rgb("#b59668"),
        "dark": hex_rgb("#33241f"),
    },
}

OUTLINE = PALETTE["outline"]
FACE_TOP, FACE_LEFT, FACE_RIGHT, FACE_ROOF = 1.05, 0.91, 0.73, 1.0
SHADOW_DX, SHADOW_DY = 0.62, 0.20
BAYER4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)

# ---------------------------------------------------------------------------
# Colour and material helpers
# ---------------------------------------------------------------------------


@lru_cache(maxsize=4096)
def shade(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    """Warm top-light shading; >1 lifts toward cream, <1 sinks toward umber."""
    r, g, b = color[:3]
    if factor >= 1.0:
        t = min(0.85, factor - 1.0)
        target = (255, 243, 205)
    else:
        t = min(0.92, 1.0 - factor)
        target = (31, 24, 36)
    return (
        int(round(r + (target[0] - r) * t)),
        int(round(g + (target[1] - g) * t)),
        int(round(b + (target[2] - b) * t)),
    )


def ramp_list(colors) -> list[tuple[int, int, int]]:
    if colors is None:
        return []
    if isinstance(colors, dict):
        return [colors[k] for k in ("deep", "dark", "mid", "light", "highlight") if k in colors]
    return list(colors)


def _hash(*values) -> float:
    h = 2166136261
    for value in values:
        h ^= int(value * 977) & 0xFFFFFFFF
        h = (h * 16777619) & 0xFFFFFFFF
    return (h >> 8) / float(0xFFFFFF)


def _choices(cols: list[tuple[int, int, int]], color, fallback=None):
    if len(cols) >= 5:
        return cols
    base = color if color is not None else (fallback or cols[0])
    return [shade(base, 0.58), shade(base, 0.78), base, shade(base, 1.16), shade(base, 1.34)]


# ---------------------------------------------------------------------------
# Surface patterns  (ctx: px, py, u, v, base, ramp, seed, opts)
# ---------------------------------------------------------------------------


def _pat_planks(px, py, u, v, base, cols, seed, opts, vertical=True):
    cols = _choices(cols, base)
    width = float(opts.get("width", 2.6))
    t = u if vertical else v
    k = math.floor(t / width)
    f = t - k * width
    rnd = _hash(k, seed, 11)
    if f < 0.42:
        col = cols[1] if rnd > 0.28 else cols[0]
    elif rnd < 0.16:
        col = cols[1]
    elif rnd > 0.86:
        col = cols[3]
    else:
        col = cols[2]
    if opts.get("knots", True) and _hash(int(px * 0.7), int(py * 0.7), seed, 5) > 0.975:
        col = cols[1]
    return col


def _pat_thatch(px, py, u, v, base, cols, seed, opts):
    """Layered straw courses. v runs from ridge (0) to eave."""
    cols = _choices(cols, base, PALETTE["thatch"][2])
    row_h = float(opts.get("row_h", 1.3))
    col_w = float(opts.get("col_w", 1.9))
    row = math.floor(v / row_h)
    fv = v - row * row_h
    off = row * 0.67 + (row & 1) * 0.55
    ci = math.floor((u + off) / col_w)
    fu = (u + off) - ci * col_w
    rnd = _hash(row, ci, seed, 13)
    if fv > row_h - 0.32:
        col = cols[1] if rnd > 0.42 else cols[0]
    elif fu < 0.30:
        col = cols[1] if rnd > 0.62 else cols[2]
    elif fv < 0.42 and rnd > 0.52:
        col = cols[4] if rnd > 0.86 else cols[3]
    elif rnd > 0.84:
        col = cols[3]
    elif rnd < 0.14:
        col = cols[1]
    else:
        col = cols[2]
    return col


def _pat_shingles(px, py, u, v, base, cols, seed, opts):
    cols = _choices(cols, base, PALETTE["terracotta"][2])
    row_h = float(opts.get("row_h", 1.15))
    col_w = float(opts.get("col_w", 1.85))
    row = math.floor(v / row_h)
    fv = v - row * row_h
    off = (row & 1) * (col_w * 0.5)
    ci = math.floor((u + off + row * 0.13) / col_w)
    fu = (u + off + row * 0.13) - ci * col_w
    rnd = _hash(row, ci, seed, 17)
    if fv > row_h - 0.33 or fu < 0.27:
        col = cols[0] if rnd > 0.35 else cols[1]
    elif rnd > 0.80:
        col = cols[3] if fv < row_h * 0.55 else cols[2]
    elif rnd > 0.50:
        col = cols[3] if opts.get("bright", True) and fv < row_h * 0.45 else cols[2]
    elif rnd < 0.15:
        col = cols[1]
    else:
        col = cols[2]
    return col


def _pat_stone(px, py, u, v, base, cols, seed, opts):
    cols = _choices(cols, base, PALETTE["stone"][2])
    row_h = float(opts.get("row_h", 2.15))
    col_w = float(opts.get("col_w", 3.1))
    row = math.floor(v / row_h)
    fv = v - row * row_h
    off = (row & 1) * col_w * 0.52 + row * 0.23
    ci = math.floor((u + off) / col_w)
    fu = (u + off) - ci * col_w
    rnd = _hash(row, ci, seed, 19)
    if fv < 0.42 or fu < 0.42:
        col = cols[1] if rnd > 0.3 else cols[0]
    elif rnd > 0.82:
        col = cols[3]
    elif rnd > 0.48:
        col = cols[2]
    elif rnd > 0.18:
        col = cols[2] if fv < row_h * 0.7 else cols[1]
    else:
        col = cols[1]
    return col


def _pat_brick(px, py, u, v, base, cols, seed, opts):
    cols = _choices(cols, base, PALETTE["terracotta"][2])
    row_h = float(opts.get("row_h", 1.4))
    col_w = float(opts.get("col_w", 2.7))
    row = math.floor(v / row_h)
    fv = v - row * row_h
    off = (row & 1) * col_w * 0.5
    ci = math.floor((u + off) / col_w)
    fu = (u + off) - ci * col_w
    rnd = _hash(row, ci, seed, 23)
    if fv < 0.38 or fu < 0.36:
        col = cols[1] if rnd > 0.25 else cols[0]
    elif rnd > 0.78:
        col = cols[3]
    elif rnd < 0.18:
        col = cols[1]
    else:
        col = cols[2]
    return col


def _pat_noise(px, py, u, v, base, cols, seed, opts):
    cols = _choices(cols, base)
    rnd = _hash(int(math.floor(u * 1.3)), int(math.floor(v * 1.3)), seed, 29)
    if rnd > 0.84:
        return cols[3]
    if rnd > 0.52:
        return cols[2]
    if rnd > 0.20:
        return cols[1]
    return cols[0]


def _pat_soil(px, py, u, v, base, cols, seed, opts):
    """Tilled earth with soft furrows running along u."""
    cols = _choices(cols, base, PALETTE["soil"][2])
    furrow = math.floor(v / 1.45)
    fv = v - furrow * 1.45
    rnd = _hash(furrow, math.floor(u / 1.6), seed, 31)
    if fv > 1.08:
        return cols[1]
    if fv < 0.34:
        return cols[3] if rnd > 0.45 else cols[2]
    if rnd > 0.82:
        return cols[3]
    if rnd < 0.22:
        return cols[1]
    return cols[2]


def _pat_weave(px, py, u, v, base, cols, seed, opts):
    """Wicker / fine horizontal slat texture."""
    cols = _choices(cols, base, PALETTE["hay"][2])
    row_h = float(opts.get("row_h", 1.05))
    col_w = float(opts.get("col_w", 1.45))
    row = math.floor(v / row_h)
    fv = v - row * row_h
    off = (row & 1) * col_w * 0.5
    ci = math.floor((u + off) / col_w)
    fu = (u + off) - ci * col_w
    rnd = _hash(row, ci, seed, 37)
    if fv < 0.28:
        return cols[1]
    if fu < 0.26:
        return cols[0] if rnd > 0.4 else cols[1]
    if rnd > 0.72:
        return cols[3]
    return cols[2]


PATTERNS: dict[str, Callable] = {
    "planks_v": lambda px, py, u, v, b, c, s, o: _pat_planks(px, py, u, v, b, c, s, o, True),
    "planks_h": lambda px, py, u, v, b, c, s, o: _pat_planks(px, py, u, v, b, c, s, o, False),
    "thatch": _pat_thatch,
    "hay": lambda px, py, u, v, b, c, s, o: _pat_thatch(
        px, py, u, v, b, c, s, {**{"row_h": 0.95, "col_w": 1.35}, **o}
    ),
    "shingles": _pat_shingles,
    "tiles": lambda px, py, u, v, b, c, s, o: _pat_shingles(
        px, py, u, v, b, c, s, {**{"row_h": 1.05, "col_w": 1.6, "bright": False}, **o}
    ),
    "stone": _pat_stone,
    "brick": _pat_brick,
    "noise": _pat_noise,
    "soil": _pat_soil,
    "weave": _pat_weave,
}


def _pattern_fn(pattern):
    if pattern is None:
        return None
    if callable(pattern):
        return pattern
    if pattern not in PATTERNS:
        raise KeyError(f"Unknown pattern: {pattern!r}")
    return PATTERNS[pattern]


# ---------------------------------------------------------------------------
# Core isometric renderer
# ---------------------------------------------------------------------------


class IsoCanvas:
    """Low-resolution 2:1 isometric pixel canvas with automatic lighting FX.

    The public ``project`` method is the exact integer 2:1 projection:
    ``(ox + x - y, oy + (x + y) // 2 - z)``.  Surface rasterisation uses the
    continuous form of the same projection and samples pixel centres, which
    avoids gaps and overlaps on 2:1 diagonals.
    """

    def __init__(self, width: int = 128, height: int = 128, origin=(32, 38), zoom: int = 2):
        # Design coordinates stay on the classic 2:1 voxel grid (tile 2x1).
        # ``zoom`` rasterises that grid at 1px per pixel (zoom=2 on a 128px
        # canvas), keeping the saved 128x128 sprites crisp instead of chunky.
        self.zoom = max(1, int(zoom))
        self.width = int(width)
        self.height = int(height)
        self.ox, self.oy = int(origin[0]), int(origin[1])
        self.img = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        self._px = self.img.load()
        self._shadow = Image.new("L", (self.width, self.height), 0)
        self._shadow_draw = ImageDraw.Draw(self._shadow)

    # -- projection ---------------------------------------------------------
    def project(self, x: int, y: int, z: int) -> tuple[int, int]:
        """Project an integer voxel coordinate with the exact 2:1 formula.

        At the base grid (zoom=1): screen_x = x - y, screen_y = (x+y)//2 - z.
        Higher zoom factors rasterise that same grid at pixel resolution.
        """
        zf = self.zoom
        return (self.ox * zf + (x - y) * zf, self.oy * zf + ((x + y) // 2 - z) * zf)

    def fit(self, x0, y0, x1, y1, bottom=54, center_x=32) -> "IsoCanvas":
        """Place the base footprint so its centre is horizontally centred."""
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        self.ox = int(round(center_x - (cx - cy)))
        self.oy = int(round(bottom - (x1 + y1) / 2.0))
        return self

    def _cont(self, x, y, z) -> tuple[float, float]:
        zf = self.zoom
        return ((self.ox + x - y) * zf, (self.oy + (x + y) * 0.5 - z) * zf)

    def _inv(self, px: int, py: int) -> tuple[float, float]:
        """Inverse of ``_cont`` for a pixel centre, returning design coords."""
        zf = self.zoom
        return ((px + 0.5) / zf - self.ox, (py + 0.5) / zf - self.oy)

    def _in_canvas(self, px: int, py: int) -> bool:
        return 0 <= px < self.width and 0 <= py < self.height

    # -- pixels -------------------------------------------------------------
    def put(self, px: int, py: int, color, blend: bool = False, alpha: int | None = None) -> None:
        px, py = int(px), int(py)
        if not self._in_canvas(px, py):
            return
        r, g, b = color[:3]
        a = alpha if alpha is not None else (color[3] if len(color) > 3 else 255)
        if not blend:
            self._px[px, py] = (r, g, b, a)
            return
        if a >= 255:
            self._px[px, py] = (r, g, b, 255)
            return
        if a <= 0:
            return
        dr, dg, db, da = self._px[px, py]
        if da == 0:
            self._px[px, py] = (r, g, b, a)
            return
        sa = a / 255.0
        da_f = da / 255.0
        out_a = sa + da_f * (1.0 - sa)
        if out_a <= 0:
            return
        nr = int(round((r * sa + dr * da_f * (1.0 - sa)) / out_a))
        ng = int(round((g * sa + dg * da_f * (1.0 - sa)) / out_a))
        nb = int(round((b * sa + db * da_f * (1.0 - sa)) / out_a))
        self._px[px, py] = (nr, ng, nb, int(round(out_a * 255)))

    def at(self, px: int, py: int):
        px, py = int(px), int(py)
        if not self._in_canvas(px, py):
            return (0, 0, 0, 0)
        return self._px[px, py]

    def dot3(self, x, y, z, color, factor: float = 1.0) -> None:
        """Place a single pixel at an integer voxel coordinate."""
        px, py = self.project(x, y, z)
        self.put(px, py, shade(color, factor))

    # -- convex polygon rasterisation at pixel centres ----------------------
    @staticmethod
    def _inside_convex(cx: float, cy: float, pts: Sequence[tuple[float, float]]) -> bool:
        pos = neg = False
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            cross = (x2 - x1) * (cy - y1) - (y2 - y1) * (cx - x1)
            if cross > 1e-7:
                pos = True
            elif cross < -1e-7:
                neg = True
            if pos and neg:
                return False
        return True

    def _pixels_in_convex(self, pts: Sequence[tuple[float, float]]):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x_start = max(0, int(math.floor(min(xs))) - 1)
        x_end = min(self.width - 1, int(math.ceil(max(xs))) + 1)
        y_start = max(0, int(math.floor(min(ys))) - 1)
        y_end = min(self.height - 1, int(math.ceil(max(ys))) + 1)
        for py in range(y_start, y_end + 1):
            cy = py + 0.5
            for px in range(x_start, x_end + 1):
                if self._inside_convex(px + 0.5, cy, pts):
                    yield px, py

    def _paint(self, base, pattern, cols, seed, opts, factor, raw):
        out = base
        if pattern is not None:
            out = pattern(None, None, 0, 0, base, cols, seed, opts)
        return out if raw else shade(out, factor)

    # -- textured faces -----------------------------------------------------
    def fill_top(self, x0, y0, x1, y1, z, color=None, *, pattern=None, colors=None,
                 seed: int = 0, opts: dict | None = None, raw: bool = False,
                 clip: Callable | None = None):
        cols = ramp_list(colors)
        base = color or (cols[2] if cols else PALETTE["stone"][2])
        fn = _pattern_fn(pattern)
        opts = opts or {}
        pts = [self._cont(x0, y0, z), self._cont(x1, y0, z), self._cont(x1, y1, z), self._cont(x0, y1, z)]
        for px, py in self._pixels_in_convex(pts):
            sxr, syr = self._inv(px, py)
            y = syr - sxr * 0.5 + z
            x = sxr + y
            u, v = x - x0, y - y0
            if clip is not None and not clip(u, v):
                continue
            col = fn(px, py, u, v, base, cols, seed, opts) if fn else base
            self.put(px, py, col if raw else shade(col, FACE_TOP))

    def fill_left(self, x0, y0, x1, y1, z0, z1, color=None, *, pattern=None, colors=None,
                  seed: int = 0, opts: dict | None = None, raw: bool = False,
                  clip: Callable | None = None):
        """Face at y=y1, facing screen-left (medium shade)."""
        cols = ramp_list(colors)
        base = color or (cols[2] if cols else PALETTE["wood"][2])
        fn = _pattern_fn(pattern)
        opts = opts or {}
        y = y1
        pts = [self._cont(x0, y, z0), self._cont(x1, y, z0), self._cont(x1, y, z1), self._cont(x0, y, z1)]
        for px, py in self._pixels_in_convex(pts):
            sxr, syr = self._inv(px, py)
            x = sxr + y
            z = (x + y) * 0.5 - syr
            u, v = x - x0, z - z0
            if clip is not None and not clip(u, v):
                continue
            col = fn(px, py, u, v, base, cols, seed, opts) if fn else base
            self.put(px, py, col if raw else shade(col, FACE_LEFT))

    def fill_right(self, x0, y0, x1, y1, z0, z1, color=None, *, pattern=None, colors=None,
                   seed: int = 0, opts: dict | None = None, raw: bool = False,
                   clip: Callable | None = None):
        """Face at x=x1, facing screen-right (dark shade)."""
        cols = ramp_list(colors)
        base = color or (cols[2] if cols else PALETTE["wood"][2])
        fn = _pattern_fn(pattern)
        opts = opts or {}
        x = x1
        pts = [self._cont(x, y0, z0), self._cont(x, y1, z0), self._cont(x, y1, z1), self._cont(x, y0, z1)]
        for px, py in self._pixels_in_convex(pts):
            sxr, syr = self._inv(px, py)
            y = x - sxr
            z = (x + y) * 0.5 - syr
            u, v = y - y0, z - z0
            if clip is not None and not clip(u, v):
                continue
            col = fn(px, py, u, v, base, cols, seed, opts) if fn else base
            self.put(px, py, col if raw else shade(col, FACE_RIGHT))

    def box(self, x0, y0, z0, x1, y1, z1, color=None, *, pattern=None, colors=None,
            seed: int = 0, opts: dict | None = None,
            top=None, left=None, right=None,
            top_pattern=..., left_pattern=..., right_pattern=...,
            top_opts=None, left_opts=None, right_opts=None,
            edge: bool = False, draw_top: bool = True) -> None:
        """Draw a cube/box with automatic top/left/right lighting."""
        side_l = left if left is not None else color
        side_r = right if right is not None else color
        face_t = top if top is not None else color
        lp = pattern if left_pattern is ... else left_pattern
        rp = pattern if right_pattern is ... else right_pattern
        tp = pattern if top_pattern is ... else top_pattern
        self.fill_left(x0, y0, x1, y1, z0, z1, side_l, pattern=lp, colors=colors, seed=seed,
                       opts=left_opts or opts)
        self.fill_right(x0, y0, x1, y1, z0, z1, side_r, pattern=rp, colors=colors, seed=seed + 1,
                        opts=right_opts or opts)
        if draw_top:
            self.fill_top(x0, y0, x1, y1, z1, face_t, pattern=tp, colors=colors, seed=seed + 2,
                          opts=top_opts or opts)
        if edge:
            ec = shade(color if color is not None else PALETTE["wood"][0], 0.58)
            self.line3d(x0, y1, z0, x0, y1, z1, ec)
            self.line3d(x1, y0, z0, x1, y0, z1, ec)
            self.line3d(x1, y1, z0, x1, y1, z1, ec)
            self.line3d(x0, y1, z1, x1, y1, z1, ec)
            self.line3d(x1, y0, z1, x1, y1, z1, ec)

    # -- roof helpers -------------------------------------------------------
    @staticmethod
    def _roof_params(x0, y0, x1, y1, z_eave, ridge_h):
        ym = (y0 + y1) * 0.5
        half = (y1 - y0) * 0.5
        slope = ridge_h / half
        zr = z_eave + ridge_h
        return ym, half, slope, zr

    def gable_triangle(self, x0, y0, x1, y1, z_eave, ridge_h, color=None, *,
                       pattern=None, colors=None, seed: int = 0, opts: dict | None = None,
                       plane_x: float | None = None):
        """Fill the visible gable wall triangle on plane x=plane_x (default x1)."""
        cols = ramp_list(colors)
        base = color or (cols[2] if cols else PALETTE["wood"][2])
        fn = _pattern_fn(pattern)
        opts = opts or {}
        ym, half, slope, zr = self._roof_params(x0, y0, x1, y1, z_eave, ridge_h)
        x = x1 if plane_x is None else plane_x
        pts = [self._cont(x, y0, z_eave), self._cont(x, y1, z_eave), self._cont(x, ym, zr)]
        for px, py in self._pixels_in_convex(pts):
            sxr, syr = self._inv(px, py)
            y = x - sxr
            z = (x + y) * 0.5 - syr
            top_z = zr - abs(y - ym) * slope
            if z < z_eave - 1e-6 or z > top_z + 1e-6 or y < y0 - 1e-6 or y > y1 + 1e-6:
                continue
            u, v = y - y0, z - z_eave
            col = fn(px, py, u, v, base, cols, seed, opts) if fn else base
            self.put(px, py, shade(col, FACE_RIGHT))

    def roof_slope(self, x0, y0, x1, y1, z_eave, ridge_h, color=None, *,
                   pattern="thatch", colors=None, seed: int = 0, opts: dict | None = None,
                   overhang: float = 0.0, x_overhang: float = 0.0,
                   cap_color=None, trim_color=None, shade_factor: float = FACE_ROOF):
        """Draw the visible (front-left) slope of a pitched roof.

        The ridge runs along x at the middle of y0..y1.  Overhangs extend the
        roof plane beyond the body without changing its pitch.
        """
        cols = ramp_list(colors)
        base = color or (cols[2] if cols else PALETTE["thatch"][2])
        fn = _pattern_fn(pattern)
        opts = opts or {}
        ym, half, slope, zr = self._roof_params(x0, y0, x1, y1, z_eave, ridge_h)
        rx0, rx1 = x0 - x_overhang, x1 + x_overhang
        ey = y1 + overhang
        ez = z_eave - slope * overhang
        p0, p1 = (rx0, ym, zr), (rx1, ym, zr)
        p2, p3 = (rx1, ey, ez), (rx0, ey, ez)
        pts = [self._cont(*p0), self._cont(*p1), self._cont(*p2), self._cont(*p3)]
        for px, py in self._pixels_in_convex(pts):
            sxr, syr = self._inv(px, py)
            y = (syr - sxr * 0.5 + zr + ym * slope) / (1.0 + slope)
            x = sxr + y
            u, v = x - rx0, y - ym
            col = fn(px, py, u, v, base, cols, seed, opts) if fn else base
            self.put(px, py, shade(col, shade_factor))
        cap = cap_color or (cols[4] if cols else PALETTE["thatch"][4])
        trim = trim_color or (cols[0] if cols else PALETTE["thatch"][0])
        self.line3d(*p0, *p1, shade(cap, shade_factor), raw=True)
        self.line3d(*p3, *p2, shade(trim, 0.95), raw=True)
        self.line3d(*p1, *p2, shade(trim, 1.0), raw=True)

    def gable_roof(self, x0, y0, x1, y1, z_eave, ridge_h, color=None, *,
                   pattern="thatch", colors=None, seed: int = 0, opts: dict | None = None,
                   overhang: float = 0.0, x_overhang: float = 0.0,
                   gable: bool = True, gable_color=None, gable_pattern="planks_v",
                   gable_colors=None, gable_opts: dict | None = None,
                   cap_color=None, trim_color=None):
        """Convenience: build gable triangle (optional) then the roof slope."""
        if gable:
            self.gable_triangle(x0, y0, x1, y1, z_eave, ridge_h,
                                color=gable_color or gable_color or PALETTE["wood"][2],
                                pattern=gable_pattern, colors=gable_colors or PALETTE["wood"],
                                seed=seed + 5, opts=gable_opts)
        self.roof_slope(x0, y0, x1, y1, z_eave, ridge_h, color=color, pattern=pattern,
                        colors=colors, seed=seed, opts=opts, overhang=overhang,
                        x_overhang=x_overhang, cap_color=cap_color, trim_color=trim_color)

    def pyramid_roof(self, x0, y0, x1, y1, z_eave, height, color=None, *,
                     pattern="tiles", colors=None, seed: int = 0, opts: dict | None = None,
                     overhang: float = 0.0):
        """Four-sided hipped/pyramid roof with a single apex."""
        cols = ramp_list(colors)
        base = color or (cols[2] if cols else PALETTE["terracotta"][2])
        fn = _pattern_fn(pattern)
        opts = opts or {}
        rx0, rx1, ry0, ry1 = x0 - overhang, x1 + overhang, y0 - overhang, y1 + overhang
        cx, cy = (rx0 + rx1) * 0.5, (ry0 + ry1) * 0.5
        apex = (cx, cy, z_eave + height)
        # visible faces: front-left (y=ry1) and front-right (x=rx1)
        left_pts = [self._cont(rx0, ry1, z_eave), self._cont(cx, ry1, z_eave), self._cont(rx1, ry1, z_eave), self._cont(*apex)]
        right_pts = [self._cont(rx1, ry0, z_eave), self._cont(rx1, ry1, z_eave), self._cont(rx1, cy, z_eave), self._cont(*apex)]
        # generalised wedge raster via triangles / quads
        for face_pts, factor, plane, const in (
            (left_pts, 0.96, "y", ry1), (right_pts, 0.68, "x", rx1)
        ):
            # use convex fan triangles
            for tri in self._fan(face_pts):
                for px, py in self._pixels_in_convex(tri):
                    sxr, syr = self._inv(px, py)
                    if plane == "y":
                        # plane through y=const is not vertical; interpolate via triangle barycentric
                        pass
                    # approximate u,v from ground projection and height
                    u = sxr + (const if plane == "y" else 0.0)
                    # use screen-space u/v for texture: x+y coordinate
                    if plane == "y":
                        y = ry1
                        x = sxr + y
                        z = (x + y) * 0.5 - syr
                        uu, vv = x - rx0, z - z_eave
                        # fade v down the roof for rows
                        vv = (z_eave + height - z)
                    else:
                        x = rx1
                        y = x - sxr
                        z = (x + y) * 0.5 - syr
                        uu, vv = y - ry0, (z_eave + height - z)
                    col = fn(px, py, uu, vv, base, cols, seed, opts) if fn else base
                    self.put(px, py, shade(col, factor))
        # ridge lines from apex to front corner
        self.line3d(*apex, cx, ry1, z_eave, shade(cols[4] if cols else base, 0.92), raw=True)
        self.line3d(*apex, rx1, cy, z_eave, shade(cols[0] if cols else base, 0.9), raw=True)
        self.line3d(rx0, ry1, z_eave, rx1, ry1, z_eave, shade(cols[0] if cols else base, 0.85), raw=True)
        self.line3d(rx1, ry0, z_eave, rx1, ry1, z_eave, shade(cols[0] if cols else base, 0.8), raw=True)

    @staticmethod
    def _fan(pts):
        return [(pts[0], pts[i], pts[i + 1]) for i in range(1, len(pts) - 1)]

    # -- lines --------------------------------------------------------------
    def _line_px(self, x0: int, y0: int, x1: int, y1: int, color, raw: bool = True):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.put(x0, y0, color if raw else shade(color, 1.0))
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def line3d(self, x0, y0, z0, x1, y1, z1, color, raw: bool = True):
        """Project and rasterise a 3D line with a crisp 1px Bresenham line."""
        a = self._cont(x0, y0, z0)
        b = self._cont(x1, y1, z1)
        col = color if raw else shade(color, 1.0)
        self._line_px(int(round(a[0])), int(round(a[1])), int(round(b[0])), int(round(b[1])), col)

    # -- automatic silhouette outline --------------------------------------
    def apply_outline(self, color=None, threshold: int = 160) -> "IsoCanvas":
        """Add a 1px dark outline on transparent pixels touching the silhouette."""
        col = tuple(color or OUTLINE)[:3] + (255,)
        src = self.img.copy().load()
        for py in range(self.height):
            for px in range(self.width):
                if src[px, py][3] >= threshold:
                    continue
                for nx, ny in ((px - 1, py), (px + 1, py), (px, py - 1), (px, py + 1)):
                    if 0 <= nx < self.width and 0 <= ny < self.height and src[nx, ny][3] >= threshold:
                        self._px[px, py] = col
                        break
        return self

    # -- cast shadows -------------------------------------------------------
    def cast_shadow_box(self, x0, y0, x1, y1, z0=0.0, z1=None, strength: int = 255) -> None:
        """Project a prism's ground shadow along the top-left light direction."""
        z1 = z1 if z1 is not None else z0
        pts = []
        for zz in (z0, z1):
            for x in (x0, x1):
                for y in (y0, y1):
                    pts.append(self._cont(x + SHADOW_DX * zz, y + SHADOW_DY * zz, 0.0))
        hull = convex_hull(pts)
        self._shadow_draw.polygon([(int(round(x)), int(round(y))) for x, y in hull], fill=strength)

    def cast_shadow_poly(self, ground_pts: Iterable[tuple[float, float]], strength: int = 255) -> None:
        """Add an arbitrary ground-plane shadow polygon (in world x/y units)."""
        pts = [self._cont(x, y, 0.0) for x, y in ground_pts]
        self._shadow_draw.polygon([(int(round(x)), int(round(y))) for x, y in pts], fill=strength)

    def composite_shadow(self, color=None, alpha: int = 88, coverage: float = 0.82) -> "IsoCanvas":
        """Dither the accumulated cast shadow onto the canvas, subtle and cool."""
        col = color or PALETTE["shadow"]
        thresh = int(round(coverage * 16))
        sm = self._shadow.load()
        for py in range(self.height):
            for px in range(self.width):
                # Shadows sit on the ground plane *behind* opaque sprite pixels.
                if sm[px, py] and BAYER4[py & 3][px & 3] < thresh and self._px[px, py][3] == 0:
                    self.put(px, py, col, alpha=alpha)
        return self

    # -- output -------------------------------------------------------------
    def scaled(self, size=(128, 128)) -> Image.Image:
        # Nearest-neighbour keeps every logical pixel crisp and square.
        return self.img.resize(size, resample=Image.NEAREST)

    def save(self, path, size=(128, 128)) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.scaled(size).save(path)
        return path


def convex_hull(points: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted(set((round(x, 6), round(y, 6)) for x, y in points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[float, float]] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list[tuple[float, float]] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


# ---------------------------------------------------------------------------
# Test sprite: wooden barn
# ---------------------------------------------------------------------------


def draw_barn(c: IsoCanvas, look: str = "new") -> None:
    """A cosy timber barn with stone footing, gable roof and loft hatch."""
    W = PALETTE["wood"]
    ST = PALETTE["stone"]
    HA = PALETTE["hay"]
    TH = PALETTE["thatch"]
    TC = PALETTE["terracotta"]
    AC = PALETTE["accent"]
    if look == "weathered":
        W = PALETTE["wood_weathered"]
        TH = PALETTE["thatch_weathered"]
        TC = PALETTE["terracotta_weathered"]
        ST = PALETTE["stone"]
    elif look == "snowy":
        TH = PALETTE["snow"]
        TC = PALETTE["terracotta"]

    ox, oy = 28, 38
    c.ox, c.oy = ox, oy
    x0, y0, x1, y1 = 0, 0, 20, 12
    wall_top = 12
    foot_h = 2

    # roof / wall parameters
    ym, half = 6.0, 6.0
    ridge_h = 7.2
    slope = ridge_h / half
    zr = wall_top + ridge_h

    # stone footing first, then the timber body on top of it (painter order)
    c.box(x0, y0, 0, x1, y1, foot_h, color=ST[2], pattern="stone", colors=ST, seed=2,
          opts={"row_h": 1.05, "col_w": 2.8})
    c.box(x0, y0, foot_h, x1, y1, wall_top, color=W[2], pattern="planks_v", colors=W,
          seed=3, opts={"width": 2.6})

    # subtle vertical corner posts and a sill beam on the visible corner
    c.line3d(x0, y1, foot_h, x0, y1, wall_top, shade(W[3], FACE_LEFT), raw=True)
    c.line3d(x1, y1, foot_h, x1, y1, wall_top, shade(W[0], 0.95), raw=True)
    c.line3d(x1, y0, foot_h, x1, y0, wall_top, shade(W[2], FACE_RIGHT), raw=True)

    # --- left wall window -------------------------------------------------
    wx0, wx1, wz0, wz1 = 3.2, 8.4, 4.0, 7.5
    c.fill_left(wx0 - 0.55, y0, wx1 + 0.55, y1, wz0 - 0.55, wz1 + 0.55, color=W[4], raw=True)
    c.fill_left(wx0, y0, wx1, y1, wz0, wz1, color=AC["glass_lit"], raw=True)
    c.fill_left(wx0, y0, wx1, y1, wz0, wz1, color=AC["glass_warm"], raw=True,
                clip=lambda u, v: (wz1 - wz0) - 0.85 < v < (wz1 - wz0) - 0.15 and int(u * 1.7) % 2 == 0)
    c.line3d((wx0 + wx1) / 2, y1, wz0, (wx0 + wx1) / 2, y1, wz1, shade(W[1], 0.86), raw=True)
    c.line3d(wx0, y1, (wz0 + wz1) / 2, wx1, y1, (wz0 + wz1) / 2, shade(W[1], 0.86), raw=True)
    c.line3d(wx0 - 0.55, y1, wz0 - 0.55, wx1 + 0.55, y1, wz0 - 0.55, shade(W[0], 0.82), raw=True)

    # --- big double doors on the right (gable-end) wall -------------------
    dy0, dy1, dz0, dz1 = 3.0, 9.0, 2.1, 8.5
    c.fill_right(x1, dy0 - 0.55, x1, dy1 + 0.55, dz0 - 0.5, dz1 + 0.55, color=W[4], raw=True)
    c.fill_right(x1 + 0.02, dy0, x1 + 0.02, dy1, dz0, dz1, color=TC[2], pattern="planks_v", colors=TC,
                 seed=12, opts={"width": 1.6, "knots": False})
    # door braces and centre seam
    brace = shade(W[4], FACE_RIGHT * 1.06)
    mid = (dy0 + dy1) / 2
    c.line3d(x1 + 0.04, dy0 + 0.4, dz0 + 0.4, x1 + 0.04, mid - 0.15, dz1 - 0.4, brace, raw=True)
    c.line3d(x1 + 0.04, mid + 0.15, dz0 + 0.4, x1 + 0.04, dy1 - 0.4, dz1 - 0.4, brace, raw=True)
    c.line3d(x1 + 0.04, dy0 + 0.4, dz1 - 0.4, x1 + 0.04, mid - 0.15, dz0 + 0.4, shade(W[3], FACE_RIGHT), raw=True)
    c.line3d(x1 + 0.04, mid + 0.15, dz1 - 0.4, x1 + 0.04, dy1 - 0.4, dz0 + 0.4, shade(W[3], FACE_RIGHT), raw=True)
    c.line3d(x1 + 0.05, mid, dz0 + 0.1, x1 + 0.05, mid, dz1 - 0.1, shade(W[0], 0.76), raw=True)
    c.put(*c.project(x1, 7, 5), shade(AC["yellow_light"], 0.95))

    # --- gable triangle + hayloft opening ---------------------------------
    c.gable_triangle(x0, y0, x1, y1, wall_top, ridge_h, color=W[2], pattern="planks_v",
                     colors=W, seed=6, opts={"width": 2.2})
    c.line3d(x1, y0, wall_top, x1, y1, wall_top, shade(W[0], 0.95), raw=True)
    hx0, hx1, hz0, hz1 = 4.8, 7.2, 13.3, 16.2
    c.fill_right(x1 + 0.02, hx0 - 0.45, x1 + 0.02, hx1 + 0.45, hz0 - 0.45, hz1 + 0.45,
                 color=W[4], raw=True)
    c.fill_right(x1 + 0.04, hx0, x1 + 0.04, hx1, hz0, hz1, color=shade(W[0], 0.72), raw=True)
    c.fill_right(x1 + 0.06, hx0 + 0.5, x1 + 0.06, hx1 - 0.4, hz0 + 0.2, hz0 + 1.35,
                 color=HA[3], pattern="hay", colors=HA, seed=2)
    c.line3d(x1 + 0.06, hx0, hz1 - 0.25, x1 + 0.06, hx1, hz1 - 0.25, shade(W[1], 0.9), raw=True)

    # --- huge warm thatched roof ------------------------------------------
    c.roof_slope(x0, y0, x1, y1, wall_top, ridge_h, color=TH[2], pattern="thatch",
                 colors=TH, seed=21, overhang=0.85, x_overhang=0.9,
                 opts={"row_h": 1.25, "col_w": 2.15}, cap_color=TH[4], trim_color=TH[0])

    # --- ridge cupola with its own tiny pitched cap -----------------------
    cx0, cy0, cx1, cy1, cz0, cz1 = 13.0, 4.8, 16.0, 7.2, 18.4, 21.0
    c.box(cx0, cy0, cz0, cx1, cy1, cz1, color=W[3], pattern="planks_v", colors=W, seed=23,
          opts={"width": 1.5, "knots": False})
    c.line3d(cx1, cy0, cz0 + 0.2, cx1, cy1, cz0 + 0.2, shade(W[0], 0.9), raw=True)
    c.fill_right(cx1 + 0.03, 5.65, cx1 + 0.03, 6.35, 19.35, 20.3, color=shade(PALETTE["accent"]["dark"], 1.0), raw=True)
    c.roof_slope(cx0, cy0, cx1, cy1, cz1, 1.5, color=TH[2], pattern="thatch", colors=TH,
                 seed=25, overhang=0.55, x_overhang=0.6, opts={"row_h": 0.8, "col_w": 1.25},
                 cap_color=TH[4], trim_color=TH[0])
    c.line3d(cx0, 6.0, cz1 + 1.5, cx1, 6.0, cz1 + 1.5, shade(TH[4], 1.04), raw=True)

    # --- a little hay bale by the left wall -------------------------------
    c.box(1.2, 13.9, 0.0, 3.7, 15.6, 2.0, color=HA[2], pattern="hay", colors=HA, seed=31,
          top_pattern="hay", opts={"row_h": 0.85, "col_w": 1.3})
    c.line3d(1.9, 15.6, 0.15, 1.9, 15.6, 1.95, shade(HA[0], 0.95), raw=True)
    c.line3d(3.0, 15.6, 0.15, 3.0, 15.6, 1.95, shade(HA[0], 0.95), raw=True)

    # shadows are accumulated in world space, then composited under the sprite
    c.cast_shadow_box(x0 - 1.0, y0, x1 + 1.0, y1 + 1.0, 0, 17.5)
    c.cast_shadow_box(1.2, 13.9, 3.7, 15.6, 0, 2.0)


def render_barn(look: str = "new", size=(128, 128)) -> Image.Image:
    c = IsoCanvas(128, 128, origin=(28, 38), zoom=2)
    draw_barn(c, look=look)
    c.apply_outline()
    c.composite_shadow()
    return c.scaled(size)


# ---------------------------------------------------------------------------
# Reusable sprite helpers
# ---------------------------------------------------------------------------


def finish_canvas(c: IsoCanvas, outline: bool = True, shadow: bool = True, size=(128, 128)):
    if outline:
        c.apply_outline()
    if shadow:
        c.composite_shadow()
    return c.scaled(size)


def window_left(c: IsoCanvas, x0, x1, z0, z1, y_plane, *, lit=True, frame=None,
                trim=0.45, bars=True):
    W, AC = PALETTE["wood"], PALETTE["accent"]
    frame = frame or W[4]
    c.fill_left(x0 - trim, 0, x1 + trim, y_plane, z0 - trim, z1 + trim, color=frame, raw=True)
    c.fill_left(x0, 0, x1, y_plane, z0, z1, color=AC["glass_lit"] if lit else AC["glass"], raw=True)
    if lit:
        c.fill_left(x0, 0, x1, y_plane, z0, z1, color=AC["glass_warm"], raw=True,
                    clip=lambda u, v: v > (z1 - z0) - 0.9 and int(u * 1.3) % 2 == 0)
    else:
        c.fill_left(x0, 0, x1, y_plane, z0, z1, color=AC["glass_light"], raw=True,
                    clip=lambda u, v: v > (z1 - z0) - 0.8)
    if bars:
        dk = shade(frame, 0.72)
        c.line3d((x0 + x1) / 2, y_plane, z0, (x0 + x1) / 2, y_plane, z1, dk, raw=True)
        c.line3d(x0, y_plane, (z0 + z1) / 2, x1, y_plane, (z0 + z1) / 2, dk, raw=True)
    c.line3d(x0 - trim, y_plane, z0 - trim, x1 + trim, y_plane, z0 - trim, shade(W[0], 0.82), raw=True)


def window_right(c: IsoCanvas, y0, y1, z0, z1, x_plane, *, lit=True, frame=None,
                 trim=0.45, bars=True):
    W, AC = PALETTE["wood"], PALETTE["accent"]
    frame = frame or W[4]
    c.fill_right(x_plane, y0 - trim, x_plane, y1 + trim, z0 - trim, z1 + trim, color=frame, raw=True)
    c.fill_right(x_plane, y0, x_plane, y1, z0, z1, color=AC["glass_lit"] if lit else AC["glass"], raw=True)
    if lit:
        c.fill_right(x_plane, y0, x_plane, y1, z0, z1, color=AC["glass_warm"], raw=True,
                     clip=lambda u, v: v > (z1 - z0) - 0.9 and int(u * 1.3) % 2 == 0)
    else:
        c.fill_right(x_plane, y0, x_plane, y1, z0, z1, color=AC["glass_light"], raw=True,
                     clip=lambda u, v: v > (z1 - z0) - 0.8)
    if bars:
        dk = shade(frame, 0.72)
        c.line3d(x_plane, (y0 + y1) / 2, z0, x_plane, (y0 + y1) / 2, z1, dk, raw=True)
        c.line3d(x_plane, y0, (z0 + z1) / 2, x_plane, y1, (z0 + z1) / 2, dk, raw=True)
    c.line3d(x_plane, y0 - trim, z0 - trim, x_plane, y1 + trim, z0 - trim, shade(W[0], 0.82), raw=True)


def door_right(c: IsoCanvas, x_plane, y0, y1, z0, z1, *, color=None, colors=None,
               frame=None, trim=0.5, braces=True, knob=True, seed=4):
    W, TC = PALETTE["wood"], PALETTE["terracotta"]
    frame = frame or W[4]
    colors = colors or (TC if color is None else None)
    c.fill_right(x_plane, y0 - trim, x_plane, y1 + trim, z0 - trim, z1 + trim, color=frame, raw=True)
    c.fill_right(x_plane + 0.02, y0, x_plane + 0.02, y1, z0, z1, color=color or colors[2],
                 pattern="planks_v", colors=colors, seed=seed, opts={"width": 1.5, "knots": False})
    if braces:
        rail = shade(frame, 0.86)
        c.line3d(x_plane + 0.04, y0 + 0.35, z0 + (z1 - z0) * 0.26, x_plane + 0.04, y1 - 0.35,
                 z0 + (z1 - z0) * 0.26, rail, raw=True)
        c.line3d(x_plane + 0.04, y0 + 0.35, z0 + (z1 - z0) * 0.74, x_plane + 0.04, y1 - 0.35,
                 z0 + (z1 - z0) * 0.74, rail, raw=True)
        mid = (y0 + y1) / 2
        c.line3d(x_plane + 0.05, mid, z0 + 0.15, x_plane + 0.05, mid, z1 - 0.15,
                 shade(W[0], 0.78), raw=True)
    if knob:
        ky = y1 - 0.7 if y1 - 0.7 > y0 + 0.5 else y0 + 0.7
        c.put(*[int(round(v)) for v in c._cont(x_plane + 0.06, ky, z0 + (z1 - z0) * 0.5)],
              PALETTE["accent"]["yellow_light"])


def ladder3d(c: IsoCanvas, top_a, top_b, bot_a, bot_b, rungs=5, color=None, rung_color=None):
    rail = color or PALETTE["wood"][4]
    rung = rung_color or PALETTE["wood"][2]
    c.line3d(*top_a, *bot_a, rail, raw=True)
    c.line3d(*top_b, *bot_b, rail, raw=True)
    for i in range(1, rungs + 1):
        t = i / (rungs + 1.0)
        a = [top_a[k] + (bot_a[k] - top_a[k]) * t for k in range(3)]
        b = [top_b[k] + (bot_b[k] - top_b[k]) * t for k in range(3)]
        c.line3d(*a, *b, rung, raw=True)


def iso_ground_disc(c: IsoCanvas, wx, wy, radius, height, top_colors, side_colors,
                    seed=0, pattern="noise"):
    """Raised circular ground patch (grass/mud) drawn with 2:1 screen ellipses."""
    bcx, bcy = c._cont(wx, wy, 0.0)
    tcx, tcy = c._cont(wx, wy, height)
    zf = c.zoom
    rx, ry = radius * zf, radius * 0.5 * zf
    cols_top = ramp_list(top_colors)
    cols_side = ramp_list(side_colors)
    from math import floor, ceil
    for py in range(max(0, int(floor(tcy - ry)) - 1), min(c.height, int(ceil(bcy + ry)) + 2)):
        cy = py + 0.5
        for px in range(max(0, int(floor(bcx - rx)) - 1), min(c.width, int(ceil(bcx + rx)) + 2)):
            cx = px + 0.5
            db = ((cx - bcx) / rx) ** 2 + ((cy - bcy) / ry) ** 2
            dt = ((cx - tcx) / rx) ** 2 + ((cy - tcy) / ry) ** 2
            if db <= 1.0:
                col = cols_side[1] if _hash(px, py, seed, 3) > 0.4 else cols_side[0]
                c.put(px, py, shade(col, 0.94))
            if dt <= 1.0:
                ang = math.atan2((cy - tcy) / 0.5, cx - tcx)
                u, v = (ang + math.pi) * radius * 0.9, ((cx - tcx) / rx + (cy - tcy) / ry) * radius
                col = _pat_noise(px, py, u, v, cols_top[2], cols_top, seed, {})
                c.put(px, py, shade(col, FACE_TOP))


def iso_ring_wall(c: IsoCanvas, wx, wy, radius, thickness, height, colors, seed=0,
                  arc: str | None = None):
    """Low circular stone wall using top and bottom 2:1 ellipses.

    ``arc`` may be ``"back"`` or ``"front"`` to draw only the far or near half
    of the ring, so interior sprites can be sandwiched between the two passes.
    """
    bcx, bcy = c._cont(wx, wy, 0.0)
    tcx, tcy = c._cont(wx, wy, height)
    cols = ramp_list(colors)
    zf = c.zoom
    rx, ry = radius * zf, radius * 0.5 * zf
    ri = max(0.5, radius - thickness)
    rxi, ryi = ri * zf, ri * 0.5 * zf
    from math import floor, ceil
    for py in range(max(0, int(floor(tcy - ry)) - 1), min(c.height, int(ceil(bcy + ry)) + 2)):
        cy = py + 0.5
        for px in range(max(0, int(floor(bcx - rx)) - 1), min(c.width, int(ceil(bcx + rx)) + 2)):
            cx = px + 0.5
            dbo = ((cx - bcx) / rx) ** 2 + ((cy - bcy) / ry) ** 2
            dbi = ((cx - bcx) / rxi) ** 2 + ((cy - bcy) / ryi) ** 2
            if dbo <= 1.0 and dbi > 1.0:
                # The far side wall extrudes the upper base-ellipse branch;
                # the near side extrudes the lower branch.
                if arc is not None:
                    is_back = cy < bcy
                    if (arc == "back") != is_back:
                        pass
                    else:
                        sx_ = (cx - bcx) / rx
                        u = (sx_ + 1.0) * radius
                        v = (cy - bcy) / zf
                        col = _pat_stone(px, py, u, v, cols[2], cols, seed + 1,
                                         {"row_h": 1.0, "col_w": 2.0})
                        c.put(px, py, shade(col, 0.98 - 0.22 * sx_))
                else:
                    sx_ = (cx - bcx) / rx
                    u = (sx_ + 1.0) * radius
                    v = (cy - bcy) / zf
                    col = _pat_stone(px, py, u, v, cols[2], cols, seed + 1,
                                     {"row_h": 1.0, "col_w": 2.0})
                    c.put(px, py, shade(col, 0.98 - 0.22 * sx_))
            dto = ((cx - tcx) / rx) ** 2 + ((cy - tcy) / ry) ** 2
            dti = ((cx - tcx) / rxi) ** 2 + ((cy - tcy) / ryi) ** 2
            if dto <= 1.0 and dti > 1.0:
                if arc is not None:
                    is_back = cy < tcy
                    if (arc == "back") != is_back:
                        continue
                ang = math.atan2((cy - tcy) / 0.5, cx - tcx)
                u, v = (ang + math.pi) * radius * 1.4, ((cx - tcx) / rx - (cy - tcy) / ry) * radius
                col = _pat_stone(px, py, u, v, cols[2], cols, seed, {"row_h": 1.1, "col_w": 2.2})
                c.put(px, py, shade(col, FACE_TOP))


def draw_chicken(c: IsoCanvas, wx, wy, body=None):
    """Crisp native-resolution hen, roughly 14x12px, facing right."""
    AC = PALETTE["accent"]
    body = body or AC["white"]
    sx, sy = c._cont(wx, wy, 0.0)
    sx, sy = int(round(sx)), int(round(sy))
    # legs and toes
    for lx in (-2, 1):
        c.put(sx + lx, sy - 1, shade(AC["orange"], 0.94))
        c.put(sx + lx, sy, shade(AC["orange"], 0.8))
        c.put(sx + lx + 1, sy, shade(AC["orange"], 0.72))
    # fanned tail feathers behind the body
    for dx, dy, f in ((-6, -7, 0.86), (-7, -8, 0.98), (-7, -7, 0.9),
                      (-6, -6, 0.8), (-8, -8, 0.88)):
        c.put(sx + dx, sy + dy, shade(body, f))
    # body ellipse with soft top-left lighting
    bcx, bcy, brx, bry = -0.5, -5.6, 5.2, 3.9
    for py in range(int(bcy - bry) - 1, int(bcy + bry) + 2):
        for px in range(int(bcx - brx) - 1, int(bcx + brx) + 2):
            nx, ny = (px + 0.5 - bcx) / brx, (py + 0.5 - bcy) / bry
            if nx * nx + ny * ny > 1.0:
                continue
            light = -0.38 * nx - 0.72 * ny
            f = 0.84 + 0.28 * max(0.0, min(1.0, light + 0.3))
            c.put(sx + px, sy + py, shade(body, f))
    # folded wing
    for px, py, f in ((-2, -6, 0.88), (-1, -6, 0.93), (0, -5, 1.0), (1, -5, 0.94),
                      (-1, -5, 0.86), (0, -4, 0.88), (1, -4, 0.82), (2, -5, 0.85)):
        c.put(sx + px, sy + py, shade(body, f))
    # breast ruff and head
    for px, py, f in ((2, -8, 0.96), (3, -9, 1.03), (4, -9, 1.1), (3, -10, 1.06),
                      (4, -10, 1.04), (5, -9, 1.0), (4, -8, 0.94), (5, -8, 0.9), (3, -8, 0.92)):
        c.put(sx + px, sy + py, shade(body, f))
    c.put(sx + 6, sy - 9, AC["orange"])           # beak
    c.put(sx + 7, sy - 9, shade(AC["orange"], 0.85))
    c.put(sx + 6, sy - 8, AC["red"])              # wattle
    c.put(sx + 3, sy - 11, AC["red"])             # comb
    c.put(sx + 4, sy - 12, AC["red_light"])
    c.put(sx + 5, sy - 11, AC["red"])
    c.put(sx + 4, sy - 9, AC["dark"])             # eye
    c.put(sx + 4, sy - 10, shade(body, 1.18))


def draw_sheep(c: IsoCanvas, wx, wy, wool=None):
    """Fluffy woolly sheep with dark face and four short legs."""
    AC = PALETTE["accent"]
    wool = wool or AC["white"]
    sx, sy = c._cont(wx, wy, 0.0)
    sx, sy = int(round(sx)), int(round(sy))
    dark = AC["dark"]
    # legs
    for lx in (-4, -1, 2, 4):
        c.put(sx + lx, sy - 2, shade(dark, 1.05))
        c.put(sx + lx, sy - 1, dark)
        c.put(sx + lx, sy, shade(dark, 0.82))
    # fluffy wool body built from overlapping tufts
    blobs = ((-4, -6, 3.1), (-1, -8, 3.3), (2, -7, 3.0), (-5, -5, 2.5),
             (0, -6, 3.4), (4, -5, 2.7), (-2, -4, 2.9), (1, -4, 2.8), (3, -3, 2.4))
    for bx, by, br in blobs:
        for py in range(int(by - br) - 1, int(by + br) + 2):
            for px in range(int(bx - br) - 1, int(bx + br) + 2):
                d2 = (px + 0.5 - bx) ** 2 + (py + 0.5 - by) ** 2
                if d2 > br * br:
                    continue
                light = (-0.22 * px - 0.30 * (py + 6)) / 3.0
                f = 0.92 + 0.18 * max(0.0, min(1.0, light + 0.45))
                if (px * 3 + py * 5 + bx) % 7 == 0:
                    f -= 0.07
                c.put(sx + px, sy + py, shade(wool, f))
    # dark face and ear on the right
    for py in range(-10, -3):
        for px in range(3, 9):
            nx, ny = (px + 0.5 - 5.6) / 2.5, (py + 0.5 + 6.6) / 2.9
            if nx * nx + ny * ny <= 1.0:
                f = 1.05 + 0.15 * (-nx * 0.4 - ny * 0.7)
                c.put(sx + px, sy + py, shade(dark, f))
    for px, py, f in ((2, -8, 1.15), (3, -9, 1.08), (6, -10, 0.95), (5, -10, 1.0)):
        c.put(sx + px, sy + py, shade(dark, f))
    c.put(sx + 6, sy - 7, shade(AC["white"], 0.78))   # eye glint
    c.put(sx + 7, sy - 5, shade(dark, 0.7))           # nose
    # little wool tuft over the brow
    c.put(sx + 4, sy - 10, shade(wool, 1.05))
    c.put(sx + 6, sy - 10, shade(wool, 0.95))


def draw_pig(c: IsoCanvas, wx, wy, body=None):
    """Compact round pink pig (~13x10px) with snout, ear and curly tail."""
    AC = PALETTE["accent"]
    body = body or AC["pink"]
    sx, sy = c._cont(wx, wy, 0.0)
    sx, sy = int(round(sx)), int(round(sy))
    # short stubby legs
    for lx in (-3, -1, 2, 4):
        c.put(sx + lx, sy - 2, shade(body, 0.8))
        c.put(sx + lx, sy - 1, shade(body, 0.68))
        c.put(sx + lx, sy, shade(body, 0.56))
    # curly tail
    for dx, dy, f in ((-5, -5, 0.9), (-6, -6, 1.0), (-5, -7, 1.05), (-6, -4, 0.8)):
        c.put(sx + dx, sy + dy, shade(body, f))
    # round body, top-left lit
    bcx, bcy, brx, bry = -0.3, -5.5, 4.9, 3.4
    for py in range(-10, 0):
        for px in range(-7, 7):
            nx, ny = (px + 0.5 - bcx) / brx, (py + 0.5 - bcy) / bry
            if nx * nx + ny * ny > 1.0:
                continue
            light = -0.42 * nx - 0.72 * ny
            f = 0.86 + 0.3 * max(0.0, min(1.0, light + 0.35))
            c.put(sx + px, sy + py, shade(body, f))
    # ear and eye
    for px, py, f in ((0, -8, 0.9), (1, -8, 0.95), (1, -9, 1.0), (2, -8, 0.84)):
        c.put(sx + px, sy + py, shade(body, f))
    c.put(sx + 2, sy - 6, AC["dark"])
    c.put(sx + 1, sy - 6, shade(body, 1.16))
    # snout
    snout = AC["pink_light"]
    for py in range(-7, -2):
        for px in range(2, 7):
            nx, ny = (px + 0.5 - 4.6) / 2.1, (py + 0.5 + 4.9) / 1.7
            if nx * nx + ny * ny <= 1.0:
                f = 1.0 + 0.1 * (-nx - ny * 0.4)
                c.put(sx + px, sy + py, shade(snout, f))
    c.put(sx + 4, sy - 5, shade(AC["pink"], 0.6))    # nostrils
    c.put(sx + 6, sy - 5, shade(AC["pink"], 0.6))
    c.put(sx + 5, sy - 6, shade(snout, 1.1))


def draw_piglet(c: IsoCanvas, wx, wy, body=None):
    """Tiny round piglet (~10x7px) trotting after the sows."""
    AC = PALETTE["accent"]
    body = body or AC["pink_light"]
    sx, sy = c._cont(wx, wy, 0.0)
    sx, sy = int(round(sx)), int(round(sy))
    for lx in (-2, 1):
        c.put(sx + lx, sy - 1, shade(body, 0.76))
        c.put(sx + lx, sy, shade(body, 0.6))
    for dx, dy, f in ((-4, -4, 0.9), (-5, -4, 1.0), (-4, -5, 1.05)):
        c.put(sx + dx, sy + dy, shade(body, f))
    bcx, bcy, brx, bry = 0.0, -3.3, 3.3, 2.3
    for py in range(-6, 0):
        for px in range(-4, 5):
            nx, ny = (px + 0.5 - bcx) / brx, (py + 0.5 - bcy) / bry
            if nx * nx + ny * ny > 1.0:
                continue
            light = -0.42 * nx - 0.72 * ny
            f = 0.88 + 0.26 * max(0.0, min(1.0, light + 0.35))
            c.put(sx + px, sy + py, shade(body, f))
    for px, py, f in ((0, -5, 0.92), (1, -5, 0.98), (1, -6, 1.02)):
        c.put(sx + px, sy + py, shade(body, f))
    c.put(sx + 2, sy - 4, AC["dark"])
    for px, py in ((2, -4), (3, -4), (4, -4)):
        c.put(sx + px, sy + py, shade(AC["pink_light"], 0.96 + 0.08 * (4 - px) / 2.0))
    c.put(sx + 3, sy - 4, shade(AC["pink"], 0.62))


def smoke_puff(c: IsoCanvas, px, py, radius, color, shade_color=None):
    """Crisp dithered smoke puff; radius is in pixels."""
    shade_color = shade_color or shade(color, 0.82)
    r = int(math.ceil(radius))
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            d2 = dx * dx + dy * dy
            if d2 > radius * radius:
                continue
            edge = d2 > (radius - 1.0) ** 2
            if edge and ((dx + dy + px + py) % 3 == 0):
                continue
            lit = (-dx * 0.45 - dy * 0.8) > radius * 0.12
            c.put(px + dx, py + dy, color if lit else shade_color)


# ---------------------------------------------------------------------------
# Farm buildings (13)
# ---------------------------------------------------------------------------


def draw_hay_barn(c: IsoCanvas) -> None:
    W, ST = PALETTE["wood_weathered"], PALETTE["stone"]
    HA, TH = PALETTE["hay"], PALETTE["thatch"]
    THW = PALETTE["thatch_weathered"]
    x0, y0, x1, y1 = 0, 0, 16, 10
    c.fit(x0, y0, x1, y1, bottom=55)
    c.box(x0, y0, 0, x1, y1, 1, color=ST[2], pattern="stone", colors=ST, seed=2,
          opts={"row_h": 1.0, "col_w": 3.0})
    c.box(x1 - 1.1, y0, 1, x1, y0 + 1.1, 8, color=W[2], pattern="planks_v", colors=W, seed=4,
          opts={"width": 1.1, "knots": False})
    bales = [
        (1.8, 5.4, 1, 5.2, 8.1, 3.0, HA),
        (5.6, 5.4, 1, 9.0, 8.1, 3.0, TH),
        (8.8, 6.0, 1, 12.2, 8.7, 3.05, HA),
        (4.0, 6.2, 3.0, 7.6, 8.9, 5.0, HA),
        (7.8, 6.6, 3.05, 11.2, 9.3, 5.05, TH),
    ]
    for i, (a, b, z0, cc, d, z1, ramp) in enumerate(bales):
        c.box(a, b, z0, cc, d, z1, color=ramp[2], pattern="hay", colors=ramp, seed=10 + i,
              opts={"row_h": 0.9, "col_w": 1.45})
        c.line3d(cc - 0.3, d + 0.01, z0 + 0.15, cc - 0.3, d + 0.01, z1 - 0.15,
                 shade(W[0], 0.9), raw=True)
    c.box(x0, y1 - 1.2, 1, x0 + 1.2, y1, 8.0, color=W[3], pattern="planks_v", colors=W, seed=7,
          opts={"width": 1.1, "knots": False})
    c.box(x1 - 1.2, y1 - 1.2, 1, x1, y1, 8.0, color=W[2], pattern="planks_v", colors=W, seed=8,
          opts={"width": 1.1, "knots": False})
    c.line3d(x0, y1 - 0.6, 8.0, x1, y1 - 0.6, 8.0, shade(W[0], 0.9), raw=True)
    c.line3d(x0 + 0.6, y0 + 0.6, 8.0, x0 + 0.6, y1 - 0.6, 8.0, shade(W[1], 0.9), raw=True)
    # loose golden hay bale sitting open on the ground in front-left
    c.box(0.9, 10.9, 0.0, 3.8, 12.7, 2.1, color=HA[2], pattern="hay", colors=HA, seed=21,
          top_pattern="hay", opts={"row_h": 0.85, "col_w": 1.3})
    c.line3d(1.7, 12.71, 0.12, 1.7, 12.71, 2.0, shade(HA[0], 0.95), raw=True)
    c.line3d(2.9, 12.71, 0.12, 2.9, 12.71, 2.0, shade(HA[0], 0.95), raw=True)
    for dx, dy in ((-0.25, 0.05), (0.2, 0.15), (0.55, 0.0)):
        c.put(*[int(round(v)) for v in c._cont(3.8 + dx, 12.7 + dy, 0.05)], HA[4])
    c.roof_slope(x0, y0, x1, y1, 8.0, 5.2, color=THW[2], pattern="thatch", colors=THW, seed=15,
                 overhang=0.95, x_overhang=1.0, opts={"row_h": 1.25, "col_w": 2.1},
                 cap_color=THW[4], trim_color=THW[0])
    c.cast_shadow_box(x0 - 1, y0, x1 + 1, y1 + 1, 0, 11.5)
    c.cast_shadow_box(0.9, 10.9, 3.8, 12.7, 0, 2.1)


def draw_chicken_coop(c: IsoCanvas) -> None:
    W, ST, PL, TC, AC = (PALETTE[k] for k in ("wood", "stone", "plaster", "terracotta", "accent"))
    x0, y0, x1, y1 = 0, 0, 10, 8
    c.fit(x0, y0, x1, y1, bottom=55)
    c.box(x0, y0, 0, x1, y1, 1, color=ST[2], pattern="stone", colors=ST, seed=2,
          opts={"row_h": 1.0, "col_w": 2.6})
    # cream plastered walls with warm timber framing
    c.box(x0, y0, 1, x1, y1, 6, color=PL[3], seed=4)
    c.fill_left(x0, y0, x1, y1, 1.6, 3.2, color=PL[2], raw=True,
                clip=lambda u, v: _hash(int(u * 1.2), 11, 5) > 0.58)
    c.fill_right(x0, y0, x1, y1, 1.6, 3.2, color=PL[2], raw=True,
                 clip=lambda u, v: _hash(int(u * 1.2), 17, 5) > 0.58)
    # corner posts, sill and gable-frame timbers
    c.box(x0, y1 - 0.65, 1, x0 + 0.65, y1, 6.1, color=W[3], pattern="planks_v", colors=W,
          seed=5, opts={"width": 1.0, "knots": False})
    c.box(x1 - 0.65, y1 - 0.65, 1, x1, y1, 6.1, color=W[2], pattern="planks_v", colors=W,
          seed=6, opts={"width": 1.0, "knots": False})
    c.box(x1 - 0.65, y0, 1, x1, y0 + 0.65, 6.1, color=W[1], pattern="planks_v", colors=W,
          seed=7, opts={"width": 1.0, "knots": False})
    c.line3d(x0, y1, 6.0, x1, y1, 6.0, shade(W[1], FACE_LEFT), raw=True)
    c.line3d(x1, y0, 6.0, x1, y1, 6.0, shade(W[0], FACE_RIGHT), raw=True)
    c.gable_triangle(x0, y0, x1, y1, 6, 4.3, color=PL[3], seed=6)
    c.line3d(x1, y1, 6, x1, (y0 + y1) / 2.0, 10.3, shade(W[1], FACE_RIGHT), raw=True)
    c.line3d(x1, y0, 6, x1, (y0 + y1) / 2.0, 10.3, shade(W[0], 0.96), raw=True)
    c.line3d(x1, y0, 6, x1, y0, 10.0, shade(W[1], FACE_RIGHT), raw=True)
    c.line3d(x1, y1, 1, x1, y1, 6, shade(W[0], 0.95), raw=True)
    window_left(c, 1.3, 3.9, 3.3, 5.0, y1, lit=True, frame=W[4], bars=True)
    # pop-hole and little ladder ramp
    c.fill_right(x1 + 0.01, 3.3, x1 + 0.01, 4.7, 1.2, 3.4, color=shade(W[0], 0.62), raw=True)
    c.line3d(x1 + 0.02, 3.3, 1.2, x1 + 3.4, 3.3, 0.15, W[4], raw=True)
    c.line3d(x1 + 0.02, 4.7, 1.2, x1 + 3.4, 4.7, 0.15, W[4], raw=True)
    for i in range(1, 5):
        t = i / 5.0
        c.line3d(x1 + 3.4 * t, 3.3, 1.2 - 1.05 * t, x1 + 3.4 * t, 4.7, 1.2 - 1.05 * t,
                 shade(W[3], 0.9), raw=True)
    # terracotta clay tile roof
    c.roof_slope(x0, y0, x1, y1, 6, 4.3, color=TC[2], pattern="tiles", colors=TC, seed=14,
                 overhang=0.8, x_overhang=0.85, opts={"row_h": 1.05, "col_w": 1.55},
                 cap_color=TC[4], trim_color=TC[0])
    for wx, wy, col in ((1.0, 10.2, AC["white"]), (2.0, 12.0, AC["cream"]), (5.0, 11.0, AC["white"])):
        draw_chicken(c, wx, wy, col)
    c.cast_shadow_box(x0 - 0.8, y0, x1 + 0.9, y1 + 0.9, 0, 9.5)


def draw_pigsty(c: IsoCanvas) -> None:
    W, ST, SO, TC, AC = (PALETTE[k] for k in ("wood_pale", "stone", "soil", "terracotta_weathered", "accent"))
    x0, y0, x1, y1 = 0, 0, 16, 12
    c.fit(x0, y0, x1, y1, bottom=55)
    # muddy floor
    c.box(x0, y0, 0, x1, y1, 0.6, color=SO[2], pattern="soil", colors=SO, seed=2,
          opts={"row_h": 1.5})
    c.fill_top(2.0, 3.2, 7.2, 7.6, 0.61, color=AC["water"], pattern="noise",
               colors=[SO[0], SO[1], AC["water"], AC["water_light"]], seed=4, opts={})
    # far walls
    c.box(x0, y0, 0, x1, y0 + 1.0, 2.8, color=ST[2], pattern="stone", colors=ST, seed=5,
          opts={"row_h": 1.05, "col_w": 2.4})
    c.box(x0, y0 + 1.0, 0, x0 + 1.0, y1, 2.8, color=ST[2], pattern="stone", colors=ST, seed=6,
          opts={"row_h": 1.05, "col_w": 2.4})
    # shelter in back-right corner: pale timber walls, weathered terracotta tiles
    sx0, sy0, sx1, sy1 = x1 - 6.2, y0 + 1.2, x1 - 1.2, y0 + 5.4
    c.box(sx0, sy0, 0.6, sx1, sy1, 4.9, color=W[2], pattern="planks_v", colors=W, seed=8,
          opts={"width": 2.0})
    c.fill_right(sx1 + 0.01, 3.4, sx1 + 0.01, 4.6, 1.2, 3.8, color=shade(W[0], 0.64), raw=True)
    c.gable_triangle(sx0, sy0, sx1, sy1, 4.9, 2.7, color=W[2], pattern="planks_v", colors=W,
                     seed=9, opts={"width": 1.8})
    c.roof_slope(sx0, sy0, sx1, sy1, 4.9, 2.7, color=TC[2], pattern="tiles", colors=TC, seed=11,
                 overhang=0.6, x_overhang=0.6, opts={"row_h": 0.95, "col_w": 1.5},
                 cap_color=TC[4], trim_color=TC[0])
    # trough sits behind the front sow but in front of the piglet
    c.box(1.8, 5.0, 0.6, 4.6, 6.4, 1.9, color=W[3], pattern="planks_h", colors=W, seed=15,
          opts={"width": 0.9, "knots": False})
    c.line3d(1.8, 5.7, 1.91, 4.6, 5.7, 1.91, PALETTE["hay"][3], raw=True)
    c.line3d(2.4, 5.0, 1.91, 2.4, 6.4, 1.91, PALETTE["hay"][2], raw=True)
    # piglet + two adults spread across the pen
    draw_piglet(c, 3.2, 4.2, AC["pink_light"])
    draw_pig(c, 2.8, 8.2, AC["pink"])
    draw_pig(c, 10.0, 6.4, AC["pink"])
    # near walls (drawn last so the interior stays visible)
    c.box(x0, y1 - 1.0, 0, x1, y1, 2.8, color=ST[2], pattern="stone", colors=ST, seed=12,
          opts={"row_h": 1.05, "col_w": 2.5})
    c.box(x1 - 1.0, y0 + 1.0, 0, x1, y1 - 1.0, 2.8, color=ST[2], pattern="stone", colors=ST,
          seed=13, opts={"row_h": 1.05, "col_w": 2.5})
    c.cast_shadow_box(x0, y0, x1, y1, 0, 6.8)


def draw_cowshed(c: IsoCanvas) -> None:
    W, ST, PL, FO, AC = (PALETTE[k] for k in ("wood", "stone", "plaster", "foliage_light", "accent"))
    x0, y0, x1, y1 = 0, 0, 18, 10
    c.fit(x0, y0, x1, y1, bottom=55)
    c.box(x0, y0, 0, x1, y1, 1, color=ST[2], pattern="stone", colors=ST, seed=2,
          opts={"row_h": 1.0, "col_w": 3.0})
    c.box(x0, y0, 1, x1, y1, 8.4, color=PL[3], seed=4)
    # gentle plaster mottling
    c.fill_left(x0, y0, x1, y1, 1.8, 2.8, color=PL[2], raw=True,
                clip=lambda u, v: _hash(int(u * 1.1), 3, 5) > 0.55)
    c.fill_right(x0, y0, x1, y1, 1.8, 2.8, color=PL[2], raw=True,
                 clip=lambda u, v: _hash(int(u * 1.1), 7, 5) > 0.55)
    c.gable_triangle(x0, y0, x1, y1, 8.4, 5.2, color=PL[3], seed=6)
    c.line3d(x1, y0, 1, x1, y0, 8.4, shade(W[2], FACE_RIGHT), raw=True)
    c.line3d(x1, y1, 1, x1, y1, 8.4, shade(W[0], 0.95), raw=True)
    c.line3d(x0, y1, 1, x0, y1, 8.4, shade(W[2], FACE_LEFT), raw=True)
    window_left(c, 2.0, 4.8, 4.3, 6.5, y1, lit=True)
    window_left(c, 11.4, 14.2, 4.3, 6.5, y1, lit=False)
    door_right(c, x1, 3.4, 6.2, 1.15, 5.6, color=W[1], colors=W, frame=W[4], seed=9)
    # little boot-scraper stone / hay tuft
    c.box(x1 + 0.4, 2.2, 0, x1 + 2.2, 3.4, 0.9, color=ST[3], pattern="stone", colors=ST, seed=12,
          opts={"row_h": 1.0, "col_w": 1.5})
    c.roof_slope(x0, y0, x1, y1, 8.4, 5.2, color=FO[2], pattern="thatch", colors=FO, seed=15,
                 overhang=0.85, x_overhang=0.95, opts={"row_h": 1.2, "col_w": 2.0},
                 cap_color=FO[4], trim_color=FO[0])
    # mossy roof tufts and tiny wildflowers growing in the living turf roof
    zr, ym, slope_r = 13.6, 5.0, 1.04
    for wx, wy in ((2.2, 7.6), (5.4, 9.0), (8.8, 6.6), (11.2, 8.8), (15.2, 7.4),
                   (6.6, 8.4), (13.4, 9.8), (16.2, 6.4)):
        z = zr - (wy - ym) * slope_r
        tx, ty = [int(round(v)) for v in c._cont(wx, wy, z)]
        for bx, by, col in ((0, 0, FO[0]), (-1, 0, FO[2]), (1, 0, FO[1]), (0, -1, FO[4]),
                            (-1, -2, FO[3]), (0, -2, FO[4]), (1, -2, FO[2]), (-2, -1, FO[3])):
            c.put(tx + bx, ty + by, col)
    for wx, wy, kind in ((4.0, 8.2, "white"), (9.6, 7.8, "pink"), (14.0, 8.4, "yellow"),
                         (7.2, 10.0, "white"), (12.0, 6.8, "pink")):
        z = zr - (wy - ym) * slope_r
        fx, fy = [int(round(v)) for v in c._cont(wx, wy, z)]
        petal = AC["white"] if kind == "white" else (AC["pink_light"] if kind == "pink" else AC["yellow_light"])
        center = AC["yellow"] if kind != "yellow" else AC["orange"]
        c.put(fx, fy + 1, FO[4]); c.put(fx, fy + 2, FO[2]); c.put(fx, fy + 3, FO[1])
        c.put(fx - 1, fy, petal); c.put(fx + 1, fy, petal); c.put(fx, fy - 1, petal)
        c.put(fx, fy, center)
    c.cast_shadow_box(x0 - 0.8, y0, x1 + 0.9, y1 + 0.85, 0, 12.5)


def draw_granary(c: IsoCanvas) -> None:
    W, ST, PL, TC, AC = (PALETTE[k] for k in ("wood", "stone", "plaster", "terracotta", "accent"))
    x0, y0, x1, y1 = 0, 0, 11, 8
    c.fit(x0, y0, x1, y1, bottom=55)
    # stone piers
    for i, (a, b) in enumerate(((x0 + 0.4, y0 + 0.4), (x1 - 2.0, y0 + 0.4),
                                (x1 - 2.0, y1 - 2.0), (x0 + 0.4, y1 - 2.0))):
        c.box(a, b, 0, a + 1.6, b + 1.6, 2.4, color=ST[2], pattern="stone", colors=ST, seed=3 + i,
              opts={"row_h": 1.05, "col_w": 2.0})
    c.box(x0, y0, 2.4, x1, y1, 8.6, color=PL[3], seed=5)
    c.gable_triangle(x0, y0, x1, y1, 8.6, 4.2, color=PL[3], seed=6)
    # timber frame strips
    c.line3d(x1, y1, 2.4, x1, y1, 8.6, shade(W[1], 0.9), raw=True)
    c.line3d(x0, y1, 2.4, x0, y1, 8.6, shade(W[2], FACE_LEFT), raw=True)
    c.line3d(x1, y0, 2.4, x1, y0, 8.6, shade(W[2], FACE_RIGHT), raw=True)
    c.line3d(x0, y1, 8.45, x1, y1, 8.45, shade(W[1], FACE_LEFT), raw=True)
    c.line3d(x1, y0, 2.55, x1, y1, 2.55, shade(W[1], FACE_RIGHT), raw=True)
    door_right(c, x1, 2.8, 5.2, 2.45, 5.9, color=W[1], colors=W, frame=W[4], seed=8)
    window_left(c, 2.0, 4.4, 5.3, 7.1, y1, lit=True)
    # leaning ladder to the door
    ladder3d(c, (x1 + 0.15, 2.6, 6.0), (x1 + 0.15, 3.8, 6.0),
             (x1 + 3.2, 2.6, 0.2), (x1 + 3.2, 3.8, 0.2), rungs=5,
             color=PALETTE["wood"][4], rung_color=PALETTE["wood"][2])
    c.roof_slope(x0, y0, x1, y1, 8.6, 4.2, color=TC[2], pattern="tiles", colors=TC, seed=15,
                 overhang=0.8, x_overhang=0.85, opts={"row_h": 1.05, "col_w": 1.55},
                 cap_color=TC[4], trim_color=TC[0])
    # burlap grain sacks stacked by the front-left wall
    for wx, wy, sd in ((1.2, 9.3, 1), (6.2, 9.5, 2)):
        draw_sack(c, wx, wy, height=5.2, width=2.5, colors=PL, seed=sd)
        gx, gy = c._cont(wx, wy, 0.0)
        ex, ey = int(round(gx)), int(round(gy)) - 7
        # muted stencilled wheat ear
        c.put(ex, ey, PALETTE["hay"][3]); c.put(ex, ey + 1, PALETTE["hay"][3])
        c.put(ex, ey + 2, PALETTE["hay"][2]); c.put(ex, ey + 3, PALETTE["hay"][1])
        c.put(ex - 1, ey + 1, PALETTE["hay"][2]); c.put(ex + 1, ey + 1, PALETTE["hay"][3])
        c.put(ex - 1, ey + 2, PALETTE["hay"][1]); c.put(ex + 1, ey + 2, PALETTE["hay"][2])
        c.cast_shadow_box(wx - 1.2, wy - 1.1, wx + 1.2, wy + 1.1, 0, 5.2)
    c.cast_shadow_box(x0 - 0.8, y0, x1 + 1.2, y1 + 0.8, 0, 12.2)


def draw_corn_crib(c: IsoCanvas) -> None:
    W, ST = PALETTE["wood_weathered"], PALETTE["stone"]
    TH, HA = PALETTE["thatch_weathered"], PALETTE["hay"]
    x0, y0, x1, y1 = 0, 0, 11, 8
    c.fit(x0, y0, x1, y1, bottom=55)
    for i, (a, b) in enumerate(((x0 + 0.5, y0 + 0.5), (x1 - 2.1, y0 + 0.5),
                                (x1 - 2.1, y1 - 2.1), (x0 + 0.5, y1 - 2.1))):
        c.box(a, b, 0, a + 1.6, b + 1.6, 2.5, color=ST[2], pattern="stone", colors=ST, seed=3 + i,
              opts={"row_h": 1.1, "col_w": 1.9})
    c.box(x0, y0, 2.5, x1, y1, 10.3, color=W[2], pattern="planks_h", colors=W, seed=5,
          opts={"width": 1.0, "knots": False})
    # golden corn visible between the slats on both faces
    for bi, (zb0, zb1) in enumerate(((2.95, 3.9), (4.38, 5.52), (5.98, 7.12),
                                     (7.58, 8.72), (9.15, 9.95))):
        c.fill_left(x0 + 0.3, y0, x1 - 0.3, y1, zb0, zb1, color=HA[2], pattern="hay",
                    colors=HA, seed=40 + bi, opts={"row_h": 0.82, "col_w": 1.2})
        c.fill_right(x1, y0 + 0.3, x1, y1 - 0.3, zb0, zb1, color=HA[2], pattern="hay",
                     colors=HA, seed=50 + bi, opts={"row_h": 0.82, "col_w": 1.2})
    # slatted crib bands, thin vertical slats and corner posts
    for vx in (x0 + 0.35, x0 + 2.6, x0 + 4.95, x0 + 7.3, x1 - 0.35):
        c.line3d(vx, y1, 2.55, vx, y1, 10.25, shade(W[0], 0.95), raw=True)
    for vy in (y0 + 0.35, y0 + 2.35, y0 + 4.35, y1 - 0.35):
        c.line3d(x1, vy, 2.55, x1, vy, 10.25, shade(W[0], 0.85), raw=True)
    for z in (4.1, 5.7, 7.3, 8.9):
        c.line3d(x0, y1, z, x1, y1, z, shade(W[0], 0.86), raw=True)
        c.line3d(x1, y0, z, x1, y1, z, shade(W[0], 0.82), raw=True)
    c.line3d(x1, y1, 2.5, x1, y1, 10.3, shade(W[0], 0.92), raw=True)
    c.line3d(x1, y0, 2.5, x1, y0, 10.3, shade(W[1], FACE_RIGHT), raw=True)
    c.line3d(x0, y1, 2.5, x0, y1, 10.3, shade(W[3], FACE_LEFT), raw=True)
    c.gable_triangle(x0, y0, x1, y1, 10.3, 4.6, color=W[1], pattern="planks_v", colors=W, seed=7,
                     opts={"width": 2.0})
    c.fill_right(x1 + 0.02, 3.5, x1 + 0.02, 4.5, 8.6, 10.0, color=shade(W[0], 0.66), raw=True)
    ladder3d(c, (x1 + 0.2, 2.7, 8.0), (x1 + 0.2, 3.8, 8.0),
             (x1 + 3.0, 2.7, 0.2), (x1 + 3.0, 3.8, 0.2), rungs=6,
             color=W[4], rung_color=W[2])
    c.roof_slope(x0, y0, x1, y1, 10.3, 4.6, color=TH[2], pattern="thatch", colors=TH, seed=15,
                 overhang=1.05, x_overhang=1.1, opts={"row_h": 1.15, "col_w": 2.0},
                 cap_color=TH[4], trim_color=TH[0])
    c.cast_shadow_box(x0 - 1.0, y0, x1 + 1.1, y1 + 1.05, 0, 14.5)


def draw_sheepfold(c: IsoCanvas) -> None:
    W, ST, SO, FO = (PALETTE[k] for k in ("wood_weathered", "stone", "soil", "foliage_light"))
    TH, HA = PALETTE["thatch_weathered"], PALETTE["hay"]
    c.fit(0, 0, 20, 20, bottom=55)
    iso_ground_disc(c, 10, 10, 9.6, 1.3, FO, SO, seed=3)
    # lighter circular dry-stone wall: far arc first, near arc last so the
    # flock and shelter sit correctly inside the fold
    ring_stone = tuple(shade(col, 1.03) for col in ST)
    iso_ring_wall(c, 10, 10, radius=9.6, thickness=1.9, height=2.8, colors=ring_stone,
                  seed=11, arc="back")
    # cosy weathered-timber shelter tucked inside the back of the fold
    sx0, sy0, sx1, sy1 = 11.0, 4.2, 14.4, 6.8
    c.box(sx0, sy0, 1.3, sx1, sy1, 4.8, color=W[2], pattern="planks_v", colors=W, seed=4,
          opts={"width": 1.8, "knots": False})
    c.gable_triangle(sx0, sy0, sx1, sy1, 4.8, 2.2, color=W[2], pattern="planks_v", colors=W,
                     seed=5, opts={"width": 1.6})
    c.roof_slope(sx0, sy0, sx1, sy1, 4.8, 2.2, color=TH[2], pattern="thatch", colors=TH, seed=6,
                 overhang=0.55, x_overhang=0.55, opts={"row_h": 0.9, "col_w": 1.5},
                 cap_color=TH[4], trim_color=TH[0])
    # golden hay pile
    c.box(4.0, 5.4, 1.3, 6.3, 7.4, 3.1, color=HA[2], pattern="hay", colors=HA, seed=8,
          opts={"row_h": 0.85, "col_w": 1.35})
    # flock spread around the fold (back-left, back-right, right, front)
    draw_sheep(c, 6.25, 3.75, PALETTE["accent"]["cream"])
    draw_sheep(c, 5.0, 13.0)
    draw_sheep(c, 16.0, 9.5)
    draw_sheep(c, 12.0, 14.5)
    iso_ring_wall(c, 10, 10, radius=9.6, thickness=1.9, height=2.8, colors=ring_stone,
                  seed=11, arc="front")
    c.cast_shadow_box(1.0, 1.0, 19.0, 19.0, 0, 5.2)


def draw_oast_house(c: IsoCanvas) -> None:
    W, ST, SL, PL, AC = (PALETTE[k] for k in ("wood", "stone", "slate", "plaster", "accent"))
    x0, y0, x1, y1 = 0, 0, 9, 9
    c.fit(x0, y0, x1, y1, bottom=55)
    c.box(x0, y0, 0, x1, y1, 14, color=ST[2], pattern="stone", colors=ST, seed=3,
          opts={"row_h": 2.3, "col_w": 3.0})
    # string course and corner quoins
    for z in (5.2, 10.2):
        c.line3d(x0, y1, z, x1, y1, z, shade(ST[4], FACE_LEFT), raw=True)
        c.line3d(x1, y0, z, x1, y1, z, shade(ST[3], FACE_RIGHT), raw=True)
    c.line3d(x1, y1, 0.2, x1, y1, 13.8, shade(ST[0], 0.95), raw=True)
    c.line3d(x1, y0, 0.2, x1, y0, 13.8, shade(ST[1], FACE_RIGHT), raw=True)
    door_right(c, x1, 3.2, 5.6, 0.2, 3.9, color=W[1], colors=W, frame=W[4], seed=6)
    window_right(c, 5.7, 7.2, 7.4, 9.4, x1, lit=True)
    window_left(c, 3.0, 4.8, 8.0, 10.0, y1, lit=False)
    # steep conical dark slate shingle roof
    c.pyramid_roof(x0, y0, x1, y1, 14.0, 5.4, color=SL[2], pattern="shingles", colors=SL, seed=9,
                   overhang=0.65, opts={"row_h": 1.25, "col_w": 1.85})
    # white cowl / ventilator at the apex
    cx, cy = 4.5, 4.5
    c.box(cx - 1.15, cy - 1.1, 18.7, cx + 1.15, cy + 1.1, 20.6, color=PL[4], seed=11)
    c.line3d(cx + 1.15, cy - 1.1, 19.0, cx + 1.15, cy + 1.1, 19.0, PL[2], raw=True, )
    c.fill_right(cx + 1.17, cy - 0.35, cx + 1.17, cy + 0.35, 19.1, 20.1, color=shade(PALETTE["accent"]["dark"], 1.05), raw=True)
    c.pyramid_roof(cx - 1.15, cy - 1.1, cx + 1.15, cy + 1.1, 20.6, 1.35, color=SL[2],
                   pattern="shingles", colors=SL, seed=13, overhang=0.35,
                   opts={"row_h": 0.8, "col_w": 1.0})
    c.cast_shadow_box(x0 - 0.6, y0, x1 + 0.6, y1 + 0.6, 0, 17.2)


def draw_smokehouse(c: IsoCanvas) -> None:
    W, ST, TC, AC = (PALETTE[k] for k in ("wood", "stone", "terracotta", "accent"))
    x0, y0, x1, y1 = 0, 0, 10, 8
    c.fit(x0, y0, x1, y1, bottom=55)
    c.box(x0, y0, 0, x1, y1, 8.2, color=ST[2], pattern="stone", colors=ST, seed=3,
          opts={"row_h": 2.0, "col_w": 2.8})
    c.line3d(x1, y1, 0.2, x1, y1, 8.0, shade(ST[0], 0.95), raw=True)
    door_right(c, x1, 3.2, 5.2, 0.2, 4.2, color=W[1], colors=W, frame=W[4], seed=5)
    window_left(c, 2.0, 4.0, 4.4, 5.9, y1, lit=False, bars=False)
    c.pyramid_roof(x0, y0, x1, y1, 8.2, 4.5, color=TC[2], pattern="tiles", colors=TC, seed=8,
                   overhang=0.7, opts={"row_h": 1.05, "col_w": 1.6})
    # stone chimney growing out of the roof
    chx0, chy0, chx1, chy1 = 6.3, 2.0, 7.7, 3.4
    c.box(chx0, chy0, 10.2, chx1, chy1, 14.0, color=ST[2], pattern="stone", colors=ST, seed=10,
          opts={"row_h": 1.2, "col_w": 1.5})
    c.box(chx0 - 0.35, chy0 - 0.35, 14.0, chx1 + 0.35, chy1 + 0.35, 14.7, color=ST[1], seed=11)
    c.fill_top(chx0 - 0.1, chy0 - 0.1, chx1 + 0.1, chy1 + 0.1, 14.71, color=PALETTE["accent"]["dark"], raw=True)
    # wispy procedural smoke
    sx, sy = c._cont(7.0, 2.7, 15.4)
    zf = c.zoom
    for ox, oy, r, col in ((-0.5, -1.0, 1.0, AC["cream"]), (0.8, -4.0, 1.8, AC["white"]),
                           (-1.2, -7.2, 2.0, AC["cream"]), (1.0, -10.2, 1.5, AC["white"]),
                           (0.2, -12.8, 1.0, AC["cream"])):
        smoke_puff(c, int(round(sx + ox * zf)), int(round(sy + oy * zf)),
                   r * zf, col, shade(col, 0.84))
    c.cast_shadow_box(x0 - 0.7, y0, x1 + 0.7, y1 + 0.7, 0, 12.5)


def _in_arch(dx: float, rel: float, half: float, straight: float, total: float) -> bool:
    """Point-in-round-top-arch test; rel=0 is the base, growing upward."""
    if rel < 0 or rel > total:
        return False
    if rel <= straight:
        return abs(dx) <= half
    return dx * dx + (rel - straight) ** 2 <= half * half


def draw_arch_door(c: IsoCanvas, cx: int, y_base: int, w=7, h=8):
    """Round-top stone-framed wooden door rendered at native 1px detail.

    ``w`` and ``h`` are in design units; ``cx`` and ``y_base`` are pixels.
    """
    W, ST, AC = PALETTE["wood"], PALETTE["stone"], PALETTE["accent"]
    zf = c.zoom
    cx, y_base = int(round(cx)), int(round(y_base))
    wp = max(4, int(round(w * zf)))
    hp = max(6, int(round(h * zf)))
    half = wp / 2.0
    straight = max(0.0, hp - half)
    border = max(2, int(round(zf * 1.15)))
    half_in = max(1.5, half - border)
    hp_in = max(4, hp - border)
    straight_in = max(0.0, hp_in - half_in)
    x0, x1 = int(cx - half) - 2, int(cx + half) + 3
    # outer stone surround
    for py in range(y_base - hp - 1, y_base + 1):
        rel = y_base - py
        for px in range(x0, x1):
            dx = px - cx + 0.5
            if not _in_arch(dx, rel, half, straight, hp):
                continue
            if _in_arch(dx, rel, half_in, straight_in, hp_in):
                continue
            if dx < -half * 0.35:
                col = ST[4]
            elif dx < 0:
                col = ST[3]
            elif dx < half * 0.45:
                col = ST[2]
            else:
                col = shade(ST[1], 0.95)
            # chunky voussoir joints
            if (py + (2 if dx > 0 else 0)) % max(3, int(round(zf * 2.0))) == 0:
                col = shade(col, 0.86)
            c.put(px, py, col)
    # recessed wooden door with vertical planks
    plank_w = max(2, int(round(zf * 1.1)))
    for py in range(y_base - hp_in - 1, y_base + 1):
        rel = y_base - py
        for px in range(x0, x1):
            dx = px - cx + 0.5
            if not _in_arch(dx, rel, half_in, straight_in, hp_in):
                continue
            if dx <= -half_in * 0.05:
                side = 1.06
            elif dx <= half_in * 0.45:
                side = 0.96
            else:
                side = 0.8
            col_i = int((dx + half_in) // plank_w)
            base = W[2] if col_i % 2 == 0 else W[1]
            seam = (dx + half_in) - col_i * plank_w
            if seam < 0.75:
                base = shade(W[0], 0.95)
            elif _hash(int(col_i), py // max(2, int(zf * 1.6)), 17, 5) > 0.86:
                base = shade(base, 0.88)
            c.put(px, py, shade(base, side))
    # iron strap hinges
    for rel in (max(2, int(hp_in * 0.28)), max(2, int(hp_in * 0.68))):
        for dx in range(int(-half_in * 0.85), int(half_in * 0.35)):
            c.put(cx + dx, y_base - rel, shade(PALETTE["metal"][1], 0.9))
    # round window in the arch head
    win_r = max(1.6, zf * 1.05)
    wx = cx
    wy = y_base - int(round(hp_in - max(2.0, zf * 1.8)))
    for ddy in range(-int(win_r) - 2, int(win_r) + 3):
        for ddx in range(-int(win_r) - 2, int(win_r) + 3):
            d = math.hypot(ddx, ddy)
            if d <= win_r:
                lit = (ddx + ddy) < 0.5
                c.put(wx + ddx, wy + ddy, AC["glass_lit"] if lit else AC["glass_warm"])
            elif d <= win_r + 1.05:
                c.put(wx + ddx, wy + ddy, shade(W[0], 0.92))
    c.put(wx - 1, wy - 1, shade(AC["white"], 1.0))
    # brass knob on the right leaf
    kx = cx + int(round(half_in * 0.42))
    ky = y_base - int(round(hp_in * 0.38))
    c.put(kx, ky, AC["yellow_light"])
    c.put(kx + 1, ky, AC["yellow"])
    c.put(kx, ky + 1, shade(AC["yellow"], 0.78))
    # stone step in front
    step_half = int(round(half)) + 2
    for k, (col, f) in enumerate(((ST[3], FACE_TOP), (ST[2], 0.95), (ST[1], 0.9))):
        py = y_base + 1 + k
        for px in range(cx - step_half, cx + step_half + 1):
            dx = px - cx
            base = col if dx <= 0 else (ST[2] if k < 2 else ST[1])
            c.put(px, py, shade(base, f))


def draw_root_cellar(c: IsoCanvas) -> None:
    """Earth-sheltered turf-roofed root cellar with stone arch door."""
    FO, SO, ST, AC = (PALETTE[k] for k in ("foliage_light", "soil", "stone", "accent"))
    c.fit(0, 0, 16, 14, bottom=56)
    zf = c.zoom
    iso_ground_disc(c, 8, 7, 8.8, 1.0, FO, SO, seed=3)
    gcx, gcy = c._cont(8, 7, 1.0)
    ecx, ecy = gcx, gcy - 3.6 * zf
    rx, ry = 12.4 * zf, 7.1 * zf
    for py in range(int(ecy - ry) - 2, int(ecy + ry) + 3):
        for px in range(int(ecx - rx) - 2, int(ecx + rx) + 3):
            if py + 0.5 > gcy + 1.4 * zf:
                continue
            nx, ny = (px + 0.5 - ecx) / rx, (py + 0.5 - ecy) / ry
            if nx * nx + ny * ny > 1.0:
                continue
            light = -0.55 * nx - 0.95 * ny      # top-left is sunlit
            patch = _hash(px // 2, py // 2, 7, 41)
            grain = _hash(px, py, 11, 43)
            if light > 0.42:
                col = FO[4] if patch > 0.45 else FO[3]
            elif light < -0.28:
                col = FO[1] if patch > 0.35 else FO[0]
            elif patch > 0.84:
                col = FO[4]
            elif patch > 0.55:
                col = FO[3]
            elif patch < 0.14:
                col = FO[1]
            else:
                col = FO[2]
            if light > -0.15 and grain > 0.94:
                col = FO[4]
            elif grain < 0.05:
                col = FO[1]
            c.put(px, py, shade(col, FACE_TOP))
    # grass tufts around the dome
    tufts = ((-8.6, -2.8), (-5.8, -4.0), (-1.2, -5.2), (6.2, -2.4),
             (9.2, -1.4), (-10.2, 0.2), (-7.2, 1.0), (7.6, 1.4), (2.4, 2.2))
    for dx, dy in tufts:
        tx, ty = int(round(ecx + dx * zf)), int(round(ecy + dy * zf))
        for bx, by, col in ((0, 0, FO[2]), (-1, -1, FO[4]), (0, -2, FO[4]),
                            (1, -1, FO[3]), (0, -1, FO[3]), (-2, 0, FO[2]), (1, 0, FO[2])):
            c.put(tx + bx, ty + by, col)
    # tiny wildflowers nestled in the turf
    flowers = ((-4.4, -3.0, "white"), (3.0, -4.0, "pink"), (-6.4, -1.0, "white"),
               (6.8, 0.0, "yellow"), (-1.4, -4.8, "pink"), (1.0, -0.6, "white"))
    for dx, dy, kind in flowers:
        fx, fy = int(round(ecx + dx * zf)), int(round(ecy + dy * zf))
        petal = AC["white"] if kind == "white" else (AC["pink_light"] if kind == "pink" else AC["yellow_light"])
        center = AC["yellow"] if kind != "yellow" else AC["orange"]
        c.put(fx, fy + 2, FO[1]); c.put(fx, fy + 1, FO[2])
        for bx, by in ((0, -1), (-1, 0), (1, 0), (0, 1)):
            c.put(fx + bx, fy + by, petal)
        c.put(fx, fy, center)
        c.put(fx - 1, fy - 1, shade(petal, 1.08))
    # arched wooden door and a round window
    draw_arch_door(c, gcx - 3.0 * zf, gcy + 0.8 * zf, w=8, h=9)
    wx, wy = int(round(gcx + 6.0 * zf)), int(round(gcy - 1.6 * zf))
    wr = 4.2
    for ddy in range(-6, 7):
        for ddx in range(-6, 7):
            d = math.hypot(ddx, ddy)
            if d <= wr - 1.4:
                lit = (ddx + ddy) < 0
                c.put(wx + ddx, wy + ddy, AC["glass_lit"] if lit else AC["glass_warm"])
            elif d <= wr:
                ring = ST[4] if ddx + ddy < 0 else ST[2]
                c.put(wx + ddx, wy + ddy, ring)
    c.put(wx - 1, wy - 2, shade(AC["white"], 1.0))
    c.put(wx - 2, wy - 1, shade(AC["yellow_light"], 1.0))
    wd = PALETTE["wood"][0]
    for k in (-2, 2):
        c.put(wx + k, wy, shade(wd, 0.9))
    c.put(wx, wy - 2, wd)
    c.put(wx, wy + 2, wd)
    # little stone chimney/vent peeking out of the turf
    vx = int(round(ecx + 4.0 * zf))
    vbase = int(round(ecy - 4.6 * zf))
    vw, vh = 7, 9
    for iy in range(vh):
        for ix in range(vw):
            bx = vx - vw // 2 + ix
            by = vbase - iy
            if ix < 2:
                col = ST[4]
            elif ix < 4:
                col = ST[3]
            elif ix < 6:
                col = ST[2]
            else:
                col = ST[1]
            if (iy + 1) % 3 == 0 or (ix + (iy // 3) * 2) % 4 == 0:
                col = shade(col, 0.84)
            c.put(bx, by, col)
    for ix in range(-2, vw + 2):
        bx = vx - vw // 2 + ix
        c.put(bx, vbase - vh, ST[4] if ix < vw // 2 else ST[2])
        c.put(bx, vbase - vh - 1, ST[3] if ix < vw // 2 else shade(ST[1], 0.95))
    c.cast_shadow_box(0.8, 0.3, 15.2, 13.7, 0, 6.0)


def draw_tool_shed(c: IsoCanvas) -> None:
    W, ST, SL, ME = (PALETTE[k] for k in ("wood", "stone", "slate", "metal"))
    x0, y0, x1, y1 = 0, 0, 12, 8
    c.fit(x0, y0, x1, y1, bottom=55)
    c.box(x0, y0, 0, x1, y1, 1, color=ST[2], pattern="stone", colors=ST, seed=2,
          opts={"row_h": 1.0, "col_w": 2.8})
    c.box(x0, y0, 1, x1, y1, 7.2, color=W[2], pattern="planks_v", colors=W, seed=4,
          opts={"width": 2.4})
    c.gable_triangle(x0, y0, x1, y1, 7.2, 4.2, color=W[2], pattern="planks_v", colors=W, seed=6,
                     opts={"width": 2.1})
    c.line3d(x1, y0, 1, x1, y0, 7.2, shade(W[2], FACE_RIGHT), raw=True)
    c.line3d(x1, y1, 1, x1, y1, 7.2, shade(W[0], 0.95), raw=True)
    # open tool bay on the left wall
    ox0, ox1, oz0, oz1 = 2.2, 8.0, 1.1, 5.6
    c.fill_left(ox0, 0, ox1, y1, oz0, oz1, color=shade(W[0], 0.62), raw=True)
    frame = W[4]
    c.line3d(ox0, y1, oz0, ox0, y1, oz1, frame, raw=True)
    c.line3d(ox1, y1, oz0, ox1, y1, oz1, frame, raw=True)
    c.line3d(ox0, y1, oz1, ox1, y1, oz1, frame, raw=True)
    # hanging tools: rake, hoe and shovel
    yp = y1
    c.line3d(4.0, yp, 1.8, 4.0, yp, 5.1, W[4], raw=True)
    c.line3d(3.3, yp, 5.1, 4.7, yp, 5.1, ME[3], raw=True)
    for tx in (3.3, 3.8, 4.2, 4.7):
        c.line3d(tx, yp, 5.1, tx, yp, 4.5, ME[3], raw=True)
    c.line3d(5.6, yp, 1.9, 5.6, yp, 4.7, W[3], raw=True)
    c.line3d(5.6, yp, 4.7, 6.4, yp, 4.7, ME[3], raw=True)
    c.line3d(6.4, yp, 4.7, 6.4, yp, 4.2, ME[4], raw=True)
    c.line3d(7.0, yp, 1.7, 7.0, yp, 4.8, W[4], raw=True)
    c.line3d(6.6, yp, 1.7, 7.4, yp, 1.7, ME[3], raw=True)
    for tx in (6.6, 7.0, 7.4):
        c.line3d(tx, yp, 1.7, tx, yp, 1.1, shade(ME[2], 0.9), raw=True)
    window_right(c, 3.4, 5.2, 3.4, 5.1, x1, lit=True)
    # crate outside
    c.box(x1 + 0.8, 6.0, 0, x1 + 2.8, 7.6, 1.8, color=W[3], pattern="planks_h", colors=W, seed=14,
          opts={"width": 0.85, "knots": False})
    c.roof_slope(x0, y0, x1, y1, 7.2, 4.2, color=SL[2], pattern="shingles", colors=SL, seed=15,
                 overhang=0.85, x_overhang=0.9, opts={"row_h": 1.05, "col_w": 1.75},
                 cap_color=SL[4], trim_color=SL[0])
    c.cast_shadow_box(x0 - 0.8, y0, x1 + 0.9, y1 + 0.85, 0, 11.2)


def draw_skep_hive(c: IsoCanvas, wx, wy, seed=0, scale=1.0) -> None:
    """Traditional coiled-straw skep beehive (~12x9px) with dark arched entrance."""
    TH, AC = PALETTE["thatch"], PALETTE["accent"]
    sx, sy = c._cont(wx, wy, 0.0)
    sx, sy = int(round(sx)), int(round(sy))
    zf = c.zoom
    radius = max(4, int(round(2.9 * scale * zf)))
    height = max(5, int(round(3.9 * scale * zf)))
    # soft cast shadow on the grass
    c.cast_shadow_box(wx - 1.9 * scale, wy - 1.9 * scale, wx + 1.9 * scale,
                      wy + 1.9 * scale, 0, 3.2 * scale)
    halfs = [max(1, int(round(radius * math.cos((k / max(1, height - 1)) * math.pi * 0.46))))
             for k in range(height)]
    # crisp 1px silhouette outline so the golden skep pops off grass and roof
    for k, half in enumerate(halfs):
        c.put(sx - half - 1, sy - k, OUTLINE)
        c.put(sx + half + 1, sy - k, OUTLINE)
    c.put(sx, sy - height - 2, OUTLINE)
    c.put(sx - 1, sy - height - 2, OUTLINE)
    c.put(sx + 1, sy - height - 2, OUTLINE)
    for dx in range(-radius - 1, radius + 2):
        c.put(sx + dx, sy + 2, OUTLINE)
    for k in range(height):
        rel = k / max(1, height - 1)
        half = halfs[k]
        py = sy - k
        for dx in range(-half, half + 1):
            t = dx / max(1.0, float(half))
            if t < -0.35:
                col = TH[4] if rel > 0.45 else TH[3]
            elif t < 0.05:
                col = TH[3] if rel > 0.3 else TH[2]
            elif t < 0.5:
                col = TH[2]
            else:
                col = TH[1]
            if k % 2 == 0:
                col = shade(col, 0.85)
            elif _hash(dx, k, seed, 47) > 0.88:
                col = TH[4]
            if k >= height - 2 and dx <= 0:
                col = shade(col, 1.1)
            c.put(sx + dx, py, col)
    # twisted top knot
    c.put(sx, sy - height, TH[4])
    c.put(sx - 1, sy - height, TH[3])
    c.put(sx - 1, sy - height - 1, TH[4])
    # base rim and dark arched entrance hole
    for dx in range(-radius, radius + 1):
        c.put(sx + dx, sy + 1, TH[1] if abs(dx) < radius - 2 else TH[0])
    dark = shade(AC["dark"], 0.9)
    for dx, dy in ((-1, 0), (0, 0), (1, 0), (-1, 1), (0, 1), (1, 1), (0, 2)):
        c.put(sx + dx, sy - dy, dark)
    c.put(sx - 2, sy - 1, TH[4])
    c.put(sx + 2, sy - 1, TH[1])


def draw_bee(c: IsoCanvas, px, py, facing=1) -> None:
    """Tiny striped honeybee: dark head/tail, yellow body, one pale wing (4px)."""
    AC = PALETTE["accent"]
    px, py = int(round(px)), int(round(py))
    f = 1 if facing >= 0 else -1
    c.put(px, py, AC["dark"])              # head
    c.put(px + f, py, AC["yellow"])        # striped body
    c.put(px + 2 * f, py, AC["dark"])      # tail
    c.put(px + f, py - 1, AC["white"])     # single pale wing


def draw_bee_house(c: IsoCanvas) -> None:
    W, ST, WP, SU, HA, PL, ME, AC = (
        PALETTE[k] for k in ("wood", "stone", "wood_pale", "crop", "hay", "plaster", "metal", "accent"))
    FO = PALETTE["foliage_light"]
    su = SU["sunflower"]
    x0, y0, x1, y1 = 0, 0, 13, 8
    c.fit(x0, y0, x1, y1, bottom=55)
    c.box(x0, y0, 0, x1, y1, 1, color=ST[2], pattern="stone", colors=ST, seed=2,
          opts={"row_h": 1.0, "col_w": 2.8})
    c.box(x0, y0, 1, x1, y0 + 1.1, 7.2, color=W[1], pattern="planks_v", colors=W, seed=4,
          opts={"width": 2.0})
    # back and front posts
    for i, (px_, py_, col) in enumerate(((x1 - 1.1, y0, W[2]), (x0, y1 - 1.2, W[3]), (x1 - 1.2, y1 - 1.2, W[2]))):
        c.box(px_, py_, 1, px_ + 1.15, py_ + 1.15, 7.2, color=col, pattern="planks_v", colors=W,
              seed=6 + i, opts={"width": 1.1, "knots": False})
    # stacked golden hive boxes on the verandah
    stacks = [
        (2.0, 4.3, 5.2, 6.7, [su, PALETTE["hay"], su, PALETTE["terracotta"]]),
        (7.7, 4.6, 10.5, 6.9, [PALETTE["hay"], su, PALETTE["hay"]]),
    ]
    for si, (a, b, cc, d, ramps) in enumerate(stacks):
        z = 1.0
        for li, ramp in enumerate(ramps):
            inset = 0.0 if li == 0 else 0.06
            c.box(a + inset, b + inset, z, cc - inset, d - inset, z + 1.3,
                  color=ramp[2], pattern="planks_h", colors=ramp, seed=20 + si * 7 + li,
                  opts={"width": 0.86, "knots": False})
            zc = z + 0.65
            for tx in range(int(a) + 1, int(cc) - 0):
                p = c._cont(tx + 0.2, d + 0.02, zc)
                c.put(int(round(p[0])), int(round(p[1])), shade(PALETTE["accent"]["dark"], 1.05))
            z += 1.3
    c.line3d(x0, y1 - 0.6, 7.2, x1, y1 - 0.6, 7.2, shade(W[0], 0.9), raw=True)
    # pale shingled roof
    c.roof_slope(x0, y0, x1, y1, 7.2, 4.8, color=WP[2], pattern="shingles", colors=WP, seed=31,
                 overhang=1.0, x_overhang=1.0, opts={"row_h": 1.15, "col_w": 1.75},
                 cap_color=WP[4], trim_color=WP[0])
    # grass patch with two straw skep hives at front-left
    iso_ground_disc(c, 2.9, 11.9, 5.4, 0.5, FO, PALETTE["soil"], seed=7)
    for gx, gy in ((1.2, 10.4), (4.2, 9.6), (7.0, 10.4), (3.4, 12.6), (5.4, 13.0)):
        tx, ty = [int(round(v)) for v in c._cont(gx, gy, 0.5)]
        for bx, by, col in ((0, 0, FO[1]), (-1, -1, FO[3]), (0, -2, FO[4]), (1, -1, FO[2])):
            c.put(tx + bx, ty + by, col)
    draw_skep_hive(c, 0.4, 10.9, seed=3, scale=1.1)
    draw_skep_hive(c, 6.6, 11.8, seed=4, scale=1.1)
    # three clear meadow wildflowers spaced along the front edge of the patch
    for i, (wx, wy, kind) in enumerate(((0.0, 14.4, "white"), (2.8, 14.8, "pink"),
                                        (4.6, 14.2, "yellow"))):
        fx, fy = c._cont(wx, wy, 0.5)
        fx, fy = int(round(fx)), int(round(fy))
        petal = AC["white"] if kind == "white" else (AC["pink_light"] if kind == "pink" else AC["yellow_light"])
        center = AC["yellow"] if kind != "yellow" else AC["orange"]
        for k in range(3):
            c.put(fx, fy - k, FO[2] if k < 2 else FO[3])
        c.put(fx - 1, fy - 1, FO[4]); c.put(fx + 1, fy - 2, FO[3])
        tx_, ty_ = fx, fy - 4
        c.put(tx_, ty_, center)
        for bx, by in ((-1, 0), (1, 0), (0, -1)):
            c.put(tx_ + bx, ty_ + by, petal)
        c.put(tx_ - 1, ty_ - 1, shade(petal, 1.08))
    # stacked box hive on a little wooden stand at front-right
    bx0, by0, bx1, by1 = 14.6, 10.0, 17.8, 12.6
    c.cast_shadow_box(bx0 - 0.4, by0 - 0.2, bx1 + 0.4, by1 + 0.7, 0, 5.8)
    c.box(bx0 - 0.18, by0 - 0.18, 0.0, bx1 + 0.18, by1 + 0.18, 0.65, color=W[2],
          pattern="planks_h", colors=W, seed=71, opts={"width": 0.9, "knots": False})
    supers = ((WP[3], WP), (PL[4], PL), (PL[3], PL))
    z = 0.65
    for li, (col, ramp) in enumerate(supers):
        inset = 0.0 if li == 0 else 0.05
        c.box(bx0 + inset, by0 + inset, z, bx1 - inset, by1 - inset, z + 1.5,
              color=col, pattern="planks_h", colors=ramp, seed=73 + li,
              opts={"width": 0.8, "knots": False})
        c.line3d(bx0, by1, z + 1.5, bx1, by1, z + 1.5, shade(W[0], 0.86), raw=True)
        c.line3d(bx1, by0, z + 1.5, bx1, by1, z + 1.5, shade(W[0], 0.8), raw=True)
        z += 1.5
    c.box(bx0 - 0.22, by0 - 0.22, 5.15, bx1 + 0.22, by1 + 0.22, 5.8, color=ME[3],
          pattern="noise", colors=ME, seed=81, opts={})
    c.line3d(bx0 - 0.22, by1 + 0.22, 5.8, bx1 + 0.22, by1 + 0.22, 5.8,
             shade(ME[4], 1.0), raw=True)
    # dark entry slots and a pale landing board
    dark = shade(AC["dark"], 0.92)
    c.fill_left(bx0 + 0.75, by0, bx0 + 2.4, by1, 0.85, 1.4, color=dark, raw=True)
    c.fill_left(bx1 - 2.4, by0, bx1 - 0.75, by1, 2.35, 2.9, color=dark, raw=True)
    c.box(bx0 + 0.45, by1 - 0.02, 0.6, bx0 + 2.75, by1 + 1.05, 0.8, color=WP[4],
          pattern="planks_h", colors=WP, seed=84, opts={"width": 0.8, "knots": False})
    # bees buzzing around the hives, roof and meadow flowers
    bees = ((9.2, 5.6, 6.2, 1), (6.4, 7.8, 5.0, -1), (11.8, 8.5, 4.0, 1),
            (3.2, 8.6, 5.6, -1), (0.0, 12.8, 3.4, 1), (3.8, 13.4, 3.8, -1),
            (11.2, 11.0, 3.2, 1), (17.2, 14.0, 6.8, -1), (13.6, 14.4, 2.2, 1))
    for wx, wy, wz, face in bees:
        bx, by = c._cont(wx, wy, wz)
        draw_bee(c, bx, by, face)
    c.cast_shadow_box(x0 - 1.0, y0, x1 + 1.0, y1 + 1.0, 0, 11.5)


BUILDING_DRAWERS: dict[str, Callable[[IsoCanvas], None]] = {
    "barn": draw_barn,
    "hay_barn": draw_hay_barn,
    "chicken_coop": draw_chicken_coop,
    "pigsty": draw_pigsty,
    "cowshed": draw_cowshed,
    "sheepfold": draw_sheepfold,
    "granary": draw_granary,
    "corn_crib": draw_corn_crib,
    "oast_house": draw_oast_house,
    "smokehouse": draw_smokehouse,
    "root_cellar": draw_root_cellar,
    "tool_shed": draw_tool_shed,
    "bee_house": draw_bee_house,
}
BUILDING_LABELS = {
    "barn": "BARN", "hay_barn": "HAY BARN", "chicken_coop": "CHICKEN COOP",
    "pigsty": "PIGSTY", "cowshed": "COWSHED", "sheepfold": "SHEEPFOLD",
    "granary": "GRANARY", "corn_crib": "CORN CRIB", "oast_house": "OAST HOUSE",
    "smokehouse": "SMOKEHOUSE", "root_cellar": "ROOT CELLAR", "tool_shed": "TOOL SHED",
    "bee_house": "BEE HOUSE",
}


def render_building(kind: str, look: str = "new") -> Image.Image:
    c = IsoCanvas(128, 128, origin=(32, 55 if kind == "root_cellar" else 38), zoom=2)
    if kind == "barn":
        draw_barn(c, look=look)
    else:
        BUILDING_DRAWERS[kind](c)
    return finish_canvas(c)


# ---------------------------------------------------------------------------
# Contact sheets (procedurally drawn labels, no external fonts/images)
# ---------------------------------------------------------------------------


def text_sprite(text: str, color=None, scale: int = 2, spacing: int = 1) -> Image.Image:
    color = color or PALETTE["ink"]
    font = ImageFont.load_default()
    tmp = Image.new("RGBA", (max(8, len(text) * 9 + 8), 14), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tmp)
    x = 0.0
    for ch in text.upper():
        draw.text((round(x), 0), ch, font=font, fill=color + (255,))
        x += font.getlength(ch) + spacing
    bbox = tmp.getbbox() or (0, 0, 1, 1)
    tmp = tmp.crop((0, bbox[1], int(math.ceil(x)) + 1, bbox[3]))
    return tmp.resize((tmp.width * scale, tmp.height * scale), resample=Image.NEAREST)


def make_contact_sheet(items: Sequence[tuple[str, Image.Image]], cols: int, title: str,
                       path: Path, cell_w: int = 164, cell_h: int = 152,
                       margin_x: int = 28, margin_top: int = 46, margin_bottom: int = 26,
                       sprite_top: int = 2, label_scale: int = 1) -> Path:
    rows = int(math.ceil(len(items) / cols))
    width = margin_x * 2 + cols * cell_w
    height = margin_top + rows * cell_h + margin_bottom
    sheet = Image.new("RGBA", (width, height), PALETTE["paper"] + (255,))
    sheet.alpha_composite(text_sprite(title, scale=2, spacing=1), (margin_x, 16))
    for idx, (label, sprite) in enumerate(items):
        row, col = divmod(idx, cols)
        cx = margin_x + col * cell_w
        cy = margin_top + row * cell_h
        sx = cx + (cell_w - sprite.width) // 2
        sy = cy + sprite_top
        sheet.alpha_composite(sprite, (sx, sy))
        if label:
            txt = text_sprite(label, scale=label_scale, spacing=1)
            sheet.alpha_composite(txt, (cx + (cell_w - txt.width) // 2, cy + cell_h - 16))
    sheet.convert("RGB").save(path)
    return path


# ---------------------------------------------------------------------------
# Crops, growth stages and joinable field plots
# ---------------------------------------------------------------------------

CROPS = (
    "wheat", "corn", "carrots", "cabbage", "pumpkins", "potatoes", "tomatoes",
    "sunflowers", "lettuce", "beans", "strawberries", "lavender", "onions", "melons",
)
CROP_LABELS = {name: name.upper() for name in CROPS}
CROP_KEY = {  # crop name -> crop accent ramp key
    "wheat": "wheat", "corn": "corn", "carrots": "carrot", "cabbage": "cabbage",
    "pumpkins": "pumpkin", "potatoes": "potato", "tomatoes": "tomato",
    "sunflowers": "sunflower", "lettuce": "lettuce", "beans": "bean",
    "strawberries": "strawberry", "lavender": "lavender", "onions": "onion", "melons": "melon",
}
CROP_STAGES = ("sprouts", "young", "grown", "ripe")
GROWTH_CROPS = ("wheat", "corn", "pumpkins", "sunflowers")


def draw_crop_plant(c: IsoCanvas, crop: str, stage: int, wx: float, wy: float,
                    z: float, seed: int = 0) -> None:
    """Native 128px pixel-art crop sprite drawn at the projected world anchor."""
    FO, FL = PALETTE["foliage"], PALETTE["foliage_light"]
    CR = PALETTE["crop"]
    AC = PALETTE["accent"]
    sx0, sy0 = c._cont(wx, wy, z)
    sx, sy = int(round(sx0)), int(round(sy0))
    rnd = _hash(seed, int(wx * 13), int(wy * 17))
    ramp = CR[CROP_KEY[crop]]

    def p(x, y, col, f=1.0):
        c.put(sx + x, sy + y, shade(col, f))

    def blade(x0, y0, dx, dy, col, tip=None, f=1.0):
        steps = max(abs(dx), abs(dy), 1)
        for s in range(steps + 1):
            t = s / steps
            px = int(round(x0 + dx * t))
            py = int(round(y0 + dy * t))
            cput = tip if (tip is not None and s >= steps - 1) else col
            p(px, py, cput, f * (0.9 if s == 0 else 1.0))

    def sprout(style: int = 0):
        p(0, 0, FO[2]); p(0, -1, FO[3]); p(0, -2, FL[3])
        if style % 3 == 0:
            p(-1, -2, FL[3]); p(1, -2, FL[4])
        elif style % 3 == 1:
            p(-1, -1, FO[3]); p(1, -2, FL[4]); p(0, -3, FL[4])
        else:
            p(-1, -2, FL[4]); p(1, -1, FO[3]); p(0, -3, FL[3])

    style = int(rnd * 5)

    # ---- wheat ------------------------------------------------------------
    if crop == "wheat":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for dx, h in ((-2, 4), (0, 6), (2, 5)):
                for k in range(h):
                    p(dx, -k, FL[3] if k == h - 1 else (FO[3] if k > 1 else FO[2]))
                p(dx - 1, -h + 1, FL[3]); p(dx + 1, -h + 2, FO[3])
            p(0, -6, FL[4]); return
        if stage == 2:
            for dx, h in ((-4, 7), (-2, 9), (0, 11), (2, 9), (4, 7)):
                for k in range(h):
                    p(dx, -k, FO[2] if k < 3 else (FO[3] if k < h - 2 else FL[3]))
                p(dx - 1, -(h - 2), FL[3]); p(dx + 1, -(h - 3), FO[2])
                p(dx, -h, FL[4])
            return
        xs = (-5, -3, -1, 1, 3, 4)
        heights = (10, 12, 13, 12, 11, 10)
        for i, (dx, h) in enumerate(zip(xs, heights)):
            for k in range(h - 4):
                if k < 3:
                    col = FO[2] if dx <= 0 else FO[3]
                elif k < h - 6:
                    col = FO[3] if dx < 0 else FO[2]
                else:
                    col = ramp[1] if dx > 2 else ramp[2]
                p(dx, -k, col, 0.96 if dx > 2 else 1.0)
            side = -1 if i % 2 == 0 else 1
            for j in range(4):
                y = -(h - 4 + j)
                p(dx, y, ramp[4] if (j + i) % 2 == 0 else ramp[3])
                if j % 2 == 0:
                    p(dx - 1, y, ramp[3])
                else:
                    p(dx + 1, y, ramp[2])
            p(dx, -(h + 1), ramp[4])
            p(dx + side, -(h - 1), ramp[3])
            p(dx - 1, -h - 1, ramp[3]); p(dx + 1, -h, ramp[2])
        p(-6, -5, FO[3]); p(-7, -4, FO[2]); p(6, -6, FO[3]); p(7, -5, FO[2])
        return

    # ---- corn -------------------------------------------------------------
    if crop == "corn":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for k in range(5):
                p(0, -k, FL[3] if k == 4 else FO[2])
            blade(0, -2, -3, -2, FO[3], FL[4])
            blade(0, -3, 3, -2, FL[2], FL[4])
            p(0, -6, FL[4]); return
        if stage == 2:
            h = 12
            for k in range(h):
                p(0, -k, FO[3] if k % 3 == 0 else FO[2])
            for side, yy, L in ((-1, -3, 5), (1, -6, 5), (-1, -8, 4), (1, -10, 3)):
                blade(0, yy, side * L, -2 if side < 0 else -1,
                      FL[2] if side < 0 else FO[3], FL[4])
                p(side * (L - 1), yy + 1, FO[2]); p(side * 2, yy + 2, FO[1])
            p(0, -h, FL[4]); p(-1, -h + 1, FL[3]); p(1, -h + 1, FL[3])
            p(-1, -h - 1, FL[3]); p(1, -h - 1, FL[3]); p(0, -h - 2, FL[4])
            return
        h = 17
        for k in range(h):
            p(0, -k, FO[3] if k % 3 == 0 else FO[2])
        for side, yy, L in ((-1, -4, 6), (1, -7, 6), (-1, -10, 5), (1, -13, 4), (-1, -15, 4)):
            blade(0, yy, side * L, -2 if side < 0 else -1,
                  FL[2] if side < 0 else FO[3], FL[4])
            p(side * (L - 1), yy + 1, FO[2])
        for dx, dy, col in ((0, -h - 1, FL[4]), (-1, -h, FL[3]), (1, -h, FL[3]),
                            (-2, -h + 1, ramp[3]), (2, -h + 1, ramp[3]), (0, -h - 2, FL[3])):
            p(dx, dy, col)
        for side, yy in ((1, -9), (-1, -11)):
            p(side, yy, ramp[2]); p(side * 2, yy, ramp[3]); p(side * 2, yy - 1, ramp[4])
            p(side, yy - 1, ramp[3]); p(side * 2, yy + 1, ramp[2]); p(side * 2, yy - 2, ramp[4])
            p(side, yy + 2, FO[3]); p(side * 2, yy - 2, FO[3])
        return

    # ---- carrots ----------------------------------------------------------
    if crop == "carrots":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for dx, h in ((-2, 4), (0, 6), (2, 4)):
                p(dx, 0, FO[2])
                for k in range(1, h):
                    p(dx, -k, FL[3] if k % 2 else FO[3])
                p(dx - 1 if dx <= 0 else dx + 1, -(h - 1), FL[4])
                p(dx + 1 if dx <= 0 else dx - 1, -(h - 2), FO[3])
            return
        tall = 8 if stage == 2 else 10
        for dx, hh in ((-2, tall - 2), (0, tall), (2, tall - 2), (-4, tall - 4), (4, tall - 4)):
            for k in range(hh):
                p(dx, -k, FL[3] if k >= hh - 3 else (FO[3] if dx < 0 else FO[2]))
            for yy in range(2, hh, 2):
                p(dx - 1, -yy, FL[2] if dx <= 0 else FO[3])
                p(dx + 1, -yy - 1, FL[2])
            p(dx, -hh, FL[4])
        if stage == 3:
            for dx, dy, col in ((-2, 0, ramp[1]), (-1, 0, ramp[3]), (0, 0, ramp[3]), (1, 0, ramp[2]),
                                (-1, 1, ramp[2]), (0, 1, ramp[1]), (1, 1, ramp[1]), (-2, -1, ramp[2]),
                                (0, -1, ramp[3]), (1, -1, ramp[2])):
                p(dx, dy, col)
        else:
            p(-3, 0, FO[2]); p(3, 0, FO[2]); p(0, -1, FL[3])
        return

    # ---- cabbage / lettuce ------------------------------------------------
    if crop in ("cabbage", "lettuce"):
        cols = ramp if crop == "cabbage" else CR["lettuce"]
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for dx, dy, col in ((-2, 0, FO[2]), (-1, -1, cols[2]), (0, -2, cols[3]),
                                (1, -1, cols[2]), (2, 0, FO[2]), (-1, 0, cols[2]),
                                (0, -1, cols[3]), (1, 0, cols[2]), (0, 0, FO[1])):
                p(dx, dy, col)
            return
        if stage == 2:
            rx, ry = (4.6, 3.8) if crop == "cabbage" else (4.2, 3.4)
            for py in range(-9, 2):
                for px in range(-6, 7):
                    nx, ny = px / rx, (py + 4.2) / ry
                    if nx * nx + ny * ny > 1.0:
                        continue
                    light = -0.55 * nx - 0.75 * ny
                    if light > 0.4:
                        col = cols[4]
                    elif light > 0.05:
                        col = cols[3]
                    elif light > -0.35:
                        col = cols[2]
                    else:
                        col = cols[1]
                    if abs(abs(nx) - 0.55) < 0.12 and ny > -0.6:
                        col = shade(col, 0.88)
                    if ny > 0.55:
                        col = cols[1] if px > 0 else cols[2]
                    p(px, py, col)
            for dx, dy, col in ((-5, 0, cols[2]), (-6, -1, cols[3]), (5, 0, cols[1]),
                                (6, -1, cols[2]), (0, -8, cols[4])):
                p(dx, dy, col)
            return
        if crop == "cabbage":
            rx, ry = 5.2, 4.4
            for py in range(-10, 2):
                for px in range(-7, 8):
                    nx, ny = px / rx, (py + 4.8) / ry
                    if nx * nx + ny * ny > 1.0:
                        continue
                    light = -0.58 * nx - 0.78 * ny
                    if light > 0.5:
                        col = cols[4]
                    elif light > 0.18:
                        col = cols[3]
                    elif light > -0.22:
                        col = cols[2]
                    elif light > -0.55:
                        col = cols[1]
                    else:
                        col = cols[0]
                    seam = math.sin(nx * 2.4 + ny * 1.4) * 0.4 + nx
                    if abs(seam) < 0.12 and ny < 0.4:
                        col = shade(col, 0.86)
                    if abs(abs(nx) - 0.62) < 0.09 and ny > -0.2:
                        col = shade(col, 0.84)
                    p(px, py, col)
            for dx, dy, col in ((-6, 0, cols[2]), (-7, 1, cols[1]), (-5, 1, cols[2]),
                                (6, 0, cols[1]), (7, 1, cols[0]), (5, 1, cols[1]),
                                (-3, 2, cols[1]), (3, 2, cols[0]), (0, 2, cols[1])):
                p(dx, dy, col)
        else:
            for py in range(-10, 2):
                for px in range(-7, 8):
                    nx, ny = px / 5.0, (py + 4.6) / 3.9
                    ang = math.atan2(ny, nx)
                    ruffle = 1.0 + 0.12 * math.sin(ang * 7.0)
                    if nx * nx + ny * ny > ruffle * ruffle:
                        continue
                    light = -0.55 * nx - 0.8 * ny
                    if light > 0.45:
                        col = cols[4]
                    elif light > 0.1:
                        col = cols[3]
                    elif light > -0.28:
                        col = cols[2]
                    else:
                        col = cols[1]
                    if abs(math.sin(ang * 5.0 + math.hypot(nx, ny) * 3.0)) < 0.16:
                        col = shade(col, 0.9)
                    p(px, py, col)
            for dx, dy, col in ((-6, 1, cols[2]), (6, 1, cols[1]), (0, -9, cols[4]),
                                (-3, -8, cols[4]), (3, -8, cols[3])):
                p(dx, dy, col)
        return

    # ---- pumpkins ---------------------------------------------------------
    if crop == "pumpkins":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for dx, dy, col in ((-2, -1, FO[2]), (-3, -2, FO[3]), (-1, -2, FO[3]),
                                (1, -1, FO[2]), (2, -2, FL[3]), (0, -3, FL[3])):
                p(dx, dy, col)
            p(0, 0, FO[1]); p(1, 0, FO[2]); p(3, 0, FO[2]); p(3, -1, FO[3])
            return
        if stage == 2:
            for dx, dy, col in ((-4, -1, FO[2]), (-5, -2, FO[3]), (-3, -3, FL[3]),
                                (4, -2, FO[2]), (5, -3, FO[3]), (3, -4, FL[2]),
                                (0, -5, FO[2]), (-1, -6, FL[3])):
                p(dx, dy, col)
            for dx in range(-5, 6):
                p(dx, 0, FO[1] if dx % 2 else FO[2])
            p(5, -1, FO[2]); p(6, -2, FO[3])
            for dx, dy, col in ((0, -4, AC["yellow"]), (-1, -4, AC["yellow_light"]),
                                (1, -4, AC["yellow"]), (0, -3, AC["orange"])):
                p(dx, dy, col)
            for dx, dy, col in ((-1, -1, ramp[1]), (0, -2, ramp[3]), (1, -2, ramp[2]),
                                (2, -1, ramp[2]), (-1, 0, ramp[1]), (0, -1, ramp[2]),
                                (1, -1, ramp[1]), (0, 0, ramp[1])):
                p(dx, dy, col)
            return
        rx, ry, cyy = 5.6, 4.1, -4.6
        for py in range(-9, 2):
            for px in range(-7, 8):
                nx, ny = px / rx, (py - cyy) / ry
                if nx * nx + ny * ny > 1.0:
                    continue
                u = nx * 2.7
                rib = abs(u - round(u))
                light = -0.5 * nx - 0.68 * ny
                if rib > 0.37:
                    col = ramp[1] if light < 0.2 else ramp[2]
                elif light > 0.42:
                    col = ramp[4]
                elif light > 0.08:
                    col = ramp[3]
                elif light > -0.32:
                    col = ramp[2]
                else:
                    col = ramp[1]
                p(px, py, col)
        for dx, dy, col in ((0, -9, FO[1]), (-1, -9, FO[2]), (-1, -10, FO[2]),
                            (0, -10, FO[3]), (1, -10, FO[3])):
            p(dx, dy, col)
        for dx, dy, col in ((4, -8, FO[2]), (5, -9, FO[3]), (6, -9, FO[4]), (7, -8, FO[3]),
                            (6, -7, FO[2]), (5, -7, FO[1]), (-5, -4, FO[2]), (-6, -5, FO[3]),
                            (-7, -5, FO[4]), (-6, -4, FO[3]), (-5, -3, FO[1])):
            p(dx, dy, col)
        for dx, dy in ((7, -5), (8, -4), (8, -3), (7, -2), (6, -2), (6, -3)):
            p(dx, dy, FO[3])
        return

    # ---- potatoes ---------------------------------------------------------
    if crop == "potatoes":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for dx, dy, col in ((-2, 0, FO[2]), (-1, -1, FO[3]), (0, -2, FL[3]),
                                (1, -1, FL[2]), (2, 0, FO[2]), (0, -1, FO[3]), (0, 0, FO[1])):
                p(dx, dy, col)
            return
        size = 4.6 if stage == 2 else 5.6
        for py in range(-int(size * 1.6) - 1, 2):
            for px in range(-int(size) - 2, int(size) + 3):
                nx, ny = px / size, (py + size * 0.8) / (size * 0.78)
                if nx * nx + ny * ny > 1.0:
                    continue
                light = -0.5 * nx - 0.7 * ny
                if light > 0.44:
                    col = FL[4] if stage == 3 else FL[3]
                elif light > 0.08:
                    col = FL[3] if stage == 3 else FO[4]
                elif light > -0.32:
                    col = FO[3]
                else:
                    col = FO[2]
                if (px * 3 + py * 5) % 9 == 0:
                    col = shade(col, 0.86)
                p(px, py, col)
        for dx, dy, col in ((-5, -3, FO[2]), (-6, -2, FO[3]), (5, -4, FO[2]),
                            (6, -3, FO[3]), (-3, -6, FL[2]), (3, -7, FL[2])):
            p(dx, dy, col)
        if stage == 3:
            for dx, dy, col in ((0, -7, AC["white"]), (-1, -7, AC["pink_light"]),
                                (1, -8, AC["white"]), (3, -6, AC["white"]),
                                (4, -7, AC["cream"]), (2, -7, AC["yellow_light"])):
                p(dx, dy, col)
            for tx, ty in ((-5, 0), (4, 0), (0, 1)):
                p(tx, ty, ramp[3]); p(tx - 1, ty, ramp[2]); p(tx + 1, ty, ramp[2])
                p(tx, ty + 1, ramp[1]); p(tx - 1, ty + 1, ramp[1])
        else:
            for dx, dy, col in ((0, -7, AC["white"]), (-1, -7, AC["yellow_light"]),
                                (3, -6, AC["cream"])):
                p(dx, dy, col)
        return

    # ---- tomatoes ---------------------------------------------------------
    if crop == "tomatoes":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for k in range(5):
                p(0, -k, FL[3] if k == 4 else FO[2])
            for dx, dy, col in ((-2, -2, FO[3]), (-3, -3, FL[3]), (2, -3, FL[2]),
                                (3, -4, FL[3]), (-1, -4, FL[3]), (1, -4, FO[3]),
                                (-2, -1, FO[2]), (2, -1, FO[2])):
                p(dx, dy, col)
            return
        h = 11 if stage == 2 else 15
        for k in range(h):
            p(0, -k, FO[3] if k % 4 == 0 else FO[2])
        branches = (((-1, -3, 4), (1, -5, 4), (1, -8, 3)) if stage == 2
                    else ((-1, -3, 4), (-1, -6, 5), (1, -8, 5), (1, -11, 4)))
        for side, yy, L in branches:
            for k in range(1, L + 1):
                p(side * k, yy - k // 2, FO[3] if k % 2 else FO[2])
                p(side * k, yy - k // 2 - 1, FL[3] if k > 1 else FL[4])
            p(side * (L + 1), yy - L // 2 - 1, FL[3])
            p(side * (L + 1), yy - L // 2, FO[2])
        if stage == 2:
            for dx, dy, col in ((-3, -5, AC["yellow"]), (-4, -5, AC["yellow_light"]),
                                (3, -7, AC["yellow"]), (4, -7, AC["yellow_light"]),
                                (1, -11, AC["yellow_light"])):
                p(dx, dy, col)
        else:
            for bx, by in ((-3, -2), (2, -3), (-2, -8), (3, -9), (0, -13)):
                for ox, oy, col, f in ((0, 0, ramp[3], 1.0), (-1, 0, ramp[2], 0.86),
                                       (1, 0, ramp[2], 0.8), (0, 1, ramp[1], 0.9),
                                       (1, 1, ramp[1], 0.8)):
                    p(bx + ox, by + oy, col, f)
                p(bx, by - 1, ramp[4])
                p(bx, by - 2, FO[2]); p(bx - 1, by - 2, FO[3]); p(bx + 1, by - 2, FO[3])
            p(0, -h, FL[4]); p(-1, -h + 1, FL[3]); p(1, -h, FL[3])
        return

    # ---- sunflowers -------------------------------------------------------
    if crop == "sunflowers":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for k in range(5):
                p(0, -k, FL[3] if k == 4 else FO[2])
            for dx, dy, col in ((-2, -2, FO[3]), (-3, -3, FL[3]), (2, -2, FO[3]),
                                (3, -3, FL[2]), (-2, 0, FO[2]), (2, 0, FO[2]),
                                (-1, -5, FL[4]), (1, -5, FL[3])):
                p(dx, dy, col)
            return
        h = 13 if stage == 2 else 19
        for k in range(h):
            p(0, -k, FO[3] if k % 3 == 0 else FO[2])
        for side, yy, L in ((-1, -4, 5), (1, -8, 5), (-1, -13, 4)):
            if stage == 2 and yy < -10:
                continue
            blade(0, yy, side * L, -2, FO[3] if side < 0 else FO[2], FL[4])
            p(side * (L - 1), yy + 1, FO[3])
        if stage == 2:
            for dx, dy, col in ((0, -h, FO[3]), (-1, -h, FO[3]), (1, -h, FO[3]),
                                (0, -h - 1, FL[3]), (-1, -h - 1, FO[2]), (1, -h - 1, FO[2]),
                                (0, -h - 2, AC["yellow"]), (-1, -h - 2, ramp[3]),
                                (1, -h - 2, ramp[2]), (0, -h - 3, ramp[3])):
                p(dx, dy, col)
            return
        fcx, fcy = 0, -(h + 4)
        for py in range(fcy - 7, fcy + 8):
            for px in range(-8, 9):
                dx_, dy_ = px - fcx, py - fcy
                d = math.hypot(dx_, dy_)
                if d <= 3.0:
                    col = ramp[0] if (px + py) % 2 else ramp[1]
                    if (px * 3 + py * 5) % 7 == 0:
                        col = ramp[3]
                    p(px, py, col)
                elif d <= 5.9:
                    ang = math.atan2(dy_, dx_)
                    sector = (ang + math.pi) / (2 * math.pi) * 12
                    frac = abs(sector - round(sector))
                    limit = 0.42 - 0.16 * (d / 5.9)
                    if frac < limit:
                        if (-dx_ * 0.55 - dy_ * 0.8) > 0:
                            col = ramp[4] if d > 4.0 else ramp[3]
                        else:
                            col = ramp[3] if d < 4.9 else ramp[2]
                        p(px, py, col)
        for dx, dy, col in ((-4, fcy + 4, FO[1]), (4, fcy + 4, FO[1]), (0, fcy + 3, FO[2])):
            p(dx, dy, col)
        return

    # ---- beans ------------------------------------------------------------
    if crop == "beans":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for k in range(5):
                p(0, -k, FL[3] if k == 4 else FO[2])
            for dx, dy, col in ((-2, -1, FO[3]), (-3, -2, FL[3]), (2, -2, FO[3]),
                                (3, -3, FL[2]), (1, -4, FL[3]), (-1, -4, FO[3])):
                p(dx, dy, col)
            return
        h = 9 if stage == 2 else 12
        for k in range(h):
            p(0, -k, FO[3] if k % 3 == 0 else FO[2])
        for side, yy, L in ((-1, -2, 4), (-1, -5, 5), (1, -4, 4), (1, -8, 4)):
            if h < 10 and yy < -7:
                continue
            for k in range(1, L + 1):
                p(side * k, yy - k // 2, FO[3] if k % 2 else FO[2])
                p(side * k, yy - k // 2 - 1, FL[3] if k >= 2 else FL[4])
            p(side * L, yy - L // 2 + 1, FO[2])
        if stage == 2:
            p(0, -h - 1, AC["white"]); p(-1, -h - 1, AC["cream"]); p(-3, -7, AC["white"])
        else:
            for dx, dy, col in ((0, -h - 1, AC["white"]), (-1, -h - 1, AC["cream"]),
                                (1, -h - 1, AC["white"]), (0, -h - 2, AC["yellow_light"]),
                                (-3, -7, AC["white"]), (3, -9, AC["cream"])):
                p(dx, dy, col)
            for bx, by in ((-4, -3), (4, -5), (-2, -7), (2, -9)):
                p(bx, by, ramp[3]); p(bx, by + 1, ramp[2]); p(bx, by + 2, ramp[2])
                p(bx, by + 3, ramp[1]); p(bx - 1, by + 1, ramp[3])
        return

    # ---- strawberries -----------------------------------------------------
    if crop == "strawberries":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for dx, dy, col in ((-2, 0, FO[2]), (-1, -1, FO[3]), (0, -2, FL[3]),
                                (1, -1, FL[2]), (2, 0, FO[2]), (0, -1, FO[3]), (0, 0, FO[1])):
                p(dx, dy, col)
            return
        rx, ry = (4.4, 3.2) if stage == 2 else (5.4, 3.8)
        for py in range(-8, 2):
            for px in range(-7, 8):
                nx, ny = px / rx, (py + 3.2) / ry
                if nx * nx + ny * ny > 1.0:
                    continue
                light = -0.5 * nx - 0.75 * ny
                if light > 0.42:
                    col = FL[4] if stage == 3 else FL[3]
                elif light > 0.05:
                    col = FL[3] if stage == 3 else FO[4]
                elif light > -0.36:
                    col = FO[3]
                else:
                    col = FO[2]
                if (px * 5 + py * 3) % 7 == 0:
                    col = shade(col, 0.88)
                p(px, py, col)
        for dx, dy, col in ((-5, -1, FO[2]), (-6, -2, FO[3]), (5, -2, FO[2]),
                            (6, -1, FO[3]), (0, -4, FL[3]), (-3, -4, FL[2]), (3, -4, FL[2])):
            p(dx, dy, col)
        if stage == 2:
            for dx, dy, col in ((-2, -3, AC["white"]), (2, -2, AC["white"]),
                                (-1, -4, AC["cream"]), (3, -3, AC["pink_light"]),
                                (0, -1, AC["white"])):
                p(dx, dy, col)
        else:
            for dx, dy, col in ((1, -5, AC["white"]), (-3, -4, AC["cream"]),
                                (2, -6, AC["pink_light"])):
                p(dx, dy, col)
            for bx, by in ((-4, -1), (0, -2), (4, -1)):
                for ox, oy, col, f in ((0, 0, ramp[3], 1.0), (-1, 0, ramp[2], 0.86),
                                       (1, 0, ramp[2], 0.8), (0, -1, ramp[4], 1.0),
                                       (0, 1, ramp[2], 0.86), (0, 2, ramp[1], 0.9)):
                    p(bx + ox, by + oy, col, f)
                p(bx, by - 2, FO[2]); p(bx - 1, by - 2, FO[3]); p(bx + 1, by - 2, FO[3])
        return

    # ---- lavender ---------------------------------------------------------
    if crop == "lavender":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for dx, h in ((-2, 4), (0, 6), (2, 5)):
                for k in range(h):
                    p(dx, -k, (FO[3] if dx < 0 else FO[2]) if k % 2 else FL[2])
                p(dx, -h, FL[4])
            p(-1, -2, FO[3]); p(1, -3, FO[3]); p(0, 0, FO[1])
            return
        hmax = 8 if stage == 2 else 13
        stems = (((-2, hmax - 2), (0, hmax), (2, hmax - 2)) if stage == 2
                 else ((-3, hmax - 1), (-1, hmax - 3), (1, hmax), (3, hmax - 2),
                       (-5, hmax - 3), (5, hmax - 4)))
        for dx, hh in stems:
            for k in range(hh - 3):
                p(dx, -k, FO[3] if dx < 0 else FO[2])
            if hh > 4:
                p(dx - 1, -2, FL[2]); p(dx + 1, -4, FL[2])
            bud_len = 4 if stage == 3 else 3
            for j in range(bud_len):
                y = -(hh - 3 + j)
                if stage == 3:
                    m = (j + dx) % 3
                    col = ramp[4] if m == 0 else (ramp[3] if m == 1 else ramp[2])
                else:
                    col = ramp[2]
                p(dx, y, col)
                if j % 2 == 0:
                    p(dx - 1, y, ramp[3] if stage == 3 else ramp[1])
                else:
                    p(dx + 1, y, ramp[4] if stage == 3 else ramp[2])
            p(dx, -(hh + 1), ramp[4] if stage == 3 else ramp[2])
        return

    # ---- onions -----------------------------------------------------------
    if crop == "onions":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for dx, h in ((-1, 4), (0, 6), (1, 4)):
                for k in range(h):
                    p(dx, -k, FL[3] if k >= h - 2 else FL[2])
                p(dx, -h, FL[4])
            p(-1, 0, FO[2]); p(1, 0, FO[2])
            return
        tall = 8 if stage == 2 else 10
        for dx, hh, curve in ((-2, tall - 2, -1), (0, tall, 0), (2, tall - 1, 1)):
            for k in range(hh):
                cx_ = dx + (curve if k > hh // 2 else 0)
                p(cx_, -k, FL[3] if k >= hh - 2 else FL[2])
            p(dx + curve, -hh, FL[4])
        p(-4, -5, FL[2]); p(-4, -6, FL[3]); p(4, -6, FO[3]); p(4, -7, FL[3])
        if stage == 3:
            rx, ry = 3.4, 2.0
            for py in range(-3, 2):
                for px in range(-5, 6):
                    nx, ny = px / rx, (py + 0.4) / ry
                    if nx * nx + ny * ny > 1.0:
                        continue
                    light = -0.62 * nx - 0.5 * ny
                    if light > 0.35:
                        col = ramp[4]
                    elif light > 0.0:
                        col = ramp[3]
                    elif light > -0.4:
                        col = ramp[2]
                    else:
                        col = ramp[1]
                    p(px, py, col)
            p(-2, -1, ramp[4]); p(-2, 0, shade(ramp[4], 0.92))
            p(0, 1, ramp[0]); p(-1, 1, ramp[1]); p(1, 1, ramp[1])
        else:
            p(-1, 0, ramp[1]); p(0, 0, ramp[2]); p(1, 0, ramp[1])
        return

    # ---- melons -----------------------------------------------------------
    if crop == "melons":
        if stage == 0:
            sprout(style); return
        if stage == 1:
            for dx, dy, col in ((-2, 0, FO[2]), (-1, -1, FO[3]), (0, -2, FL[3]),
                                (1, -1, FL[2]), (2, 0, FO[2]), (3, -1, FL[3]),
                                (0, 0, FO[1]), (-3, -1, FO[2])):
                p(dx, dy, col)
            return
        if stage == 2:
            leaves = ((-4, -2, FO[2]), (-5, -3, FO[3]), (-3, -4, FL[3]), (3, -2, FO[2]),
                      (4, -3, FO[3]), (2, -4, FL[2]), (0, -4, FO[3]))
        else:
            leaves = ((-4, -3, FO[2]), (-5, -4, FO[3]), (-3, -5, FL[3]), (4, -3, FO[2]),
                      (5, -4, FO[3]), (3, -5, FL[3]), (-6, -2, FO[2]), (6, -2, FO[2]),
                      (0, -5, FO[3]))
        for dx, dy, col in leaves:
            p(dx, dy, col)
        for dx in range(-6, 7):
            p(dx, 0, FO[1] if dx % 2 else FO[2])
        if stage == 2:
            for dx, dy, col in ((-1, -4, AC["yellow"]), (0, -4, AC["yellow_light"]),
                                (1, -3, AC["orange"])):
                p(dx, dy, col)
            for py in range(-5, 1):
                for px in range(-3, 4):
                    nx, ny = px / 2.6, (py + 2.2) / 2.0
                    if nx * nx + ny * ny > 1.0:
                        continue
                    col = ramp[3] if nx + ny < -0.2 else ramp[2]
                    if int((nx + 1) * 2.2) % 2 == 0:
                        col = shade(col, 0.86)
                    p(px, py, col)
            return
        rx, ry, cyy = 5.8, 4.3, -4.4
        for py in range(-9, 1):
            for px in range(-7, 8):
                nx, ny = px / rx, (py - cyy) / ry
                if nx * nx + ny * ny > 1.0:
                    continue
                band = int(math.floor((nx + 1.0) * 3.4 + 0.45 * math.sin(ny * 3.2)))
                light = -0.55 * nx - 0.72 * ny
                if band % 2 == 0:
                    col = ramp[2] if light < 0.35 else ramp[3]
                else:
                    col = ramp[4] if light > 0.3 else (ramp[3] if light > -0.15 else ramp[2])
                if light < -0.55:
                    col = ramp[1]
                p(px, py, col)
        for dx, dy, col in ((0, -9, FO[1]), (-1, -9, FO[2]), (-1, -10, FO[2]),
                            (0, -10, FO[3]), (1, -10, FO[3]), (-2, -9, FO[1])):
            p(dx, dy, col)
        for dx, dy in ((4, -8), (5, -7), (5, -6), (4, -5), (3, -6)):
            p(dx, dy, FO[3])
        for dx, dy in ((-5, -6), (-6, -5), (-6, -4), (-5, -3), (-4, -4)):
            p(dx, dy, FL[3])
        return

    # ---- fallback ---------------------------------------------------------
    if stage == 0:
        sprout(style); return
    for k in range(3 + stage * 2):
        p(0, -k, FO[2] if k % 2 else FO[3])
    for side, yy in ((-1, -2), (1, -4)):
        p(side * 2, yy, FL[3]); p(side * 3, yy - 1, FL[4])
    if stage >= 2:
        for dx, dy, col in ((-1, -3, ramp[2]), (1, -5, ramp[3]), (0, -6, ramp[4])):
            p(dx, dy, col)


SMALL_PLANTS = {"carrots", "cabbage", "lettuce", "beans", "strawberries", "lavender",
                "onions", "potatoes"}


def draw_crop_plot(c: IsoCanvas, crop: str, stage: int = 3, x0: float = 0.0, y0: float = 0.0,
                   size: float = 15.0, seed: int = 0) -> None:
    SO = PALETTE["soil"]
    top_z = 0.9
    c.box(x0, y0, 0, x0 + size, y0 + size, top_z, color=SO[2], pattern="soil", colors=SO,
          seed=seed, opts={"row_h": 1.5})
    # a slightly darker tilled border and a light lip on the sunward edges
    c.line3d(x0, y0, top_z + 0.01, x0, y0 + size, top_z + 0.01, shade(SO[1], FACE_TOP), raw=True)
    c.line3d(x0, y0 + size, top_z + 0.01, x0 + size, y0 + size, top_z + 0.01, shade(SO[3], FACE_TOP), raw=True)
    c.line3d(x0 + size, y0, top_z + 0.01, x0 + size, y0 + size, top_z + 0.01, shade(SO[2], FACE_LEFT), raw=True)
    n = 4 if crop in SMALL_PLANTS else 3
    margin = 1.7 if n == 4 else 2.4
    pts = []
    span = size - 2 * margin
    for iy in range(n):
        for ix in range(n):
            wx = x0 + margin + span * (ix + 0.5) / n + (0.25 if iy % 2 else -0.15)
            wy = y0 + margin + span * (iy + 0.5) / n + (0.2 if ix % 2 else -0.1)
            pts.append((wx, wy, ix * 7 + iy * 11))
    pts.sort(key=lambda t: t[0] + t[1])
    for wx, wy, s in pts:
        draw_crop_plant(c, crop, stage, wx, wy, top_z + 0.08, seed * 31 + s)


def render_crop(crop: str, stage: int = 3, size=(128, 128)) -> Image.Image:
    c = IsoCanvas(128, 128, origin=(32, 43), zoom=2)
    c.fit(0, 0, 15, 15, bottom=57, center_x=32)
    draw_crop_plot(c, crop, stage, 0, 0, 15, seed=CROPS.index(crop) + 1)
    return finish_canvas(c, shadow=False, size=size)


def render_field(crop_layout: Sequence[Sequence[tuple[str, int]]], scale: int = 2) -> Image.Image:
    rows = len(crop_layout)
    cols = len(crop_layout[0]) if rows else 0
    tile = 15
    world_w, world_h = cols * tile, rows * tile
    logical_w, logical_h = 248, 140
    c = IsoCanvas(logical_w, logical_h, origin=(62, 10), zoom=2)
    # centre horizontally in design units, ground near the bottom
    c.ox = int(round((logical_w / c.zoom) / 2 - (world_w - world_h) / 2))
    c.oy = int(round(logical_h / c.zoom - 6 - (world_w + world_h) / 2))
    tiles = []
    for r in range(rows):
        for col in range(cols):
            crop, stage = crop_layout[r][col]
            tiles.append((col * tile + r * tile, r, col, crop, stage))
    tiles.sort(key=lambda t: (t[0], t[1], t[2]))
    for _, r, col, crop, stage in tiles:
        crop_name = crop if crop in CROPS else crop
        draw_crop_plot(c, crop_name, stage, col * tile, r * tile, tile,
                       seed=CROPS.index(crop_name) + col * 3 + r * 5 + 1)
    c.apply_outline()
    return c.img.resize((logical_w * scale, logical_h * scale), resample=Image.NEAREST)


FIELD_LAYOUT = (
    (("wheat", 3), ("corn", 3), ("carrots", 3), ("cabbage", 3)),
    (("pumpkins", 3), ("potatoes", 3), ("tomatoes", 3), ("sunflowers", 3)),
    (("lettuce", 3), ("beans", 3), ("strawberries", 3), ("lavender", 3)),
)


# ---------------------------------------------------------------------------
# Props (30)
# ---------------------------------------------------------------------------


def iso_cylinder(c: IsoCanvas, cx, cy, radius, z0, z1, color=None, *, colors=None,
                 pattern=None, top_pattern=..., seed=0, opts=None, top_opts=None,
                 top_color=None, raw=False):
    """Upright cylinder (bales, barrels, churns) lit from the top-left."""
    cols = ramp_list(colors)
    base = color or (cols[2] if cols else PALETTE["hay"][2])
    fn = _pattern_fn(pattern)
    tp = pattern if top_pattern is ... else top_pattern
    tfn = _pattern_fn(tp)
    opts = opts or {}
    tcx, tcy = c._cont(cx, cy, z1)
    bcx, bcy = c._cont(cx, cy, z0)
    zf = c.zoom
    rx, ry = float(radius) * zf, float(radius) * 0.5 * zf
    for py in range(max(0, int(tcy - ry) - 2), min(c.height, int(bcy + ry) + 3)):
        for px in range(max(0, int(tcx - rx) - 2), min(c.width, int(tcx + rx) + 3)):
            ux, uy = px + 0.5 - tcx, py + 0.5 - tcy
            in_top = (ux / rx) ** 2 + (uy / ry) ** 2 <= 1.0
            in_bot = ((px + 0.5 - bcx) / rx) ** 2 + ((py + 0.5 - bcy) / ry) ** 2 <= 1.0
            in_side = abs(ux) <= rx + 0.25 and tcy <= py + 0.5 <= bcy + 0.5
            if in_side or in_bot:
                side = ux / rx
                factor = 0.86 - 0.20 * max(0.0, side) + 0.07 * max(0.0, -side)
                u = (side * 0.5 + 0.5) * (math.pi * radius)
                v = (py + 0.5 - tcy) / zf
                col = fn(px, py, u, v, base, cols, seed, opts) if fn else base
                c.put(px, py, shade(col, factor))
            if in_top:
                u, v = ux / zf + radius, uy / zf + radius * 0.5
                if top_color is not None:
                    col = top_color
                elif tfn:
                    col = tfn(px, py, u, v, base, cols, seed + 3, top_opts or opts)
                else:
                    col = base
                c.put(px, py, col if raw else shade(col, FACE_TOP))


def iso_cylinder_band(c: IsoCanvas, cx, cy, radius, z, color, thickness=0.26):
    ccx, ccy = c._cont(cx, cy, z)
    zf = c.zoom
    rx, ry = float(radius) * zf, float(radius) * 0.5 * zf
    ox, oy = 0.15 * zf, 0.12 * zf
    for py in range(max(0, int(ccy - ry) - 1), min(c.height, int(ccy + ry) + 2)):
        for px in range(max(0, int(ccx - rx) - 1), min(c.width, int(ccx + rx) + 2)):
            if py + 0.5 < ccy - ry * 0.05:
                continue
            d = ((px + 0.5 - ccx) / (rx + ox)) ** 2 + ((py + 0.5 - ccy) / (ry + oy)) ** 2
            if 1.0 - thickness <= d <= 1.08 and c.at(px, py)[3] > 0:
                c.put(px, py, color)


def iso_top_disc(c: IsoCanvas, cx, cy, radius, z, color=None, colors=None, pattern=None,
                 seed=0, opts=None, raw=False):
    cols = ramp_list(colors)
    base = color or (cols[2] if cols else PALETTE["hay"][2])
    fn = _pattern_fn(pattern)
    opts = opts or {}
    dcx, dcy = c._cont(cx, cy, z)
    zf = c.zoom
    rx, ry = float(radius) * zf, float(radius) * 0.5 * zf
    for py in range(max(0, int(dcy - ry) - 1), min(c.height, int(dcy + ry) + 2)):
        for px in range(max(0, int(dcx - rx) - 1), min(c.width, int(dcx + rx) + 2)):
            ux, uy = px + 0.5 - dcx, py + 0.5 - dcy
            if (ux / rx) ** 2 + (uy / ry) ** 2 <= 1.0:
                u, v = ux / zf + radius, uy / zf + radius * 0.5
                col = fn(px, py, u, v, base, cols, seed, opts) if fn else base
                c.put(px, py, col if raw else shade(col, FACE_TOP))


def draw_wheel(c: IsoCanvas, wx, wy, radius, rim=None, hub=None):
    ME, W = PALETTE["metal"], PALETTE["wood"]
    rim = rim or ME[1]
    hub = hub or W[3]
    zf = c.zoom
    sx, sy = c._cont(wx, wy, radius * 0.95)
    sx, sy = int(round(sx)), int(round(sy))
    rr = radius * 0.95 * zf
    rim_w = max(1.0, 0.55 * zf)
    hub_r = max(1.0, rr * 0.2)
    inner = max(0.0, rr - rim_w)
    # spokes
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
        steps = int(math.ceil(inner))
        for k in range(1, steps + 1):
            px, py = sx + int(round(dx * k)), sy + int(round(dy * k))
            if math.hypot(px - sx, py - sy) <= inner:
                c.put(px, py, shade(W[2], 0.95 if dx + dy <= 0 else 0.8))
    # rim ring
    r_ext = int(math.ceil(rr)) + 1
    for dy in range(-r_ext, r_ext + 1):
        for dx in range(-r_ext, r_ext + 1):
            d = math.hypot(dx, dy)
            if inner - 0.15 <= d <= rr + 0.1:
                c.put(sx + dx, sy + dy, shade(rim, 1.0 if dx + dy < 0 else 0.82))
    # hub
    hr = int(math.ceil(hub_r))
    for dy in range(-hr, hr + 1):
        for dx in range(-hr, hr + 1):
            if math.hypot(dx, dy) <= hub_r:
                c.put(sx + dx, sy + dy, shade(hub, 1.08 if dx + dy < 0 else 0.8))


def draw_pumpkin_2d(c: IsoCanvas, wx, wy, radius, ramp, stem=True, leaves=True):
    FO = PALETTE["foliage"]
    zf = c.zoom
    gx, gy = c._cont(wx, wy, 0.0)
    cx, cy = gx, gy - radius * 0.72 * zf
    rx, ry = radius * zf, radius * 0.72 * zf
    for py in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for px in range(int(cx - rx) - 1, int(cx + rx) + 2):
            nx, ny = (px + 0.5 - cx) / rx, (py + 0.5 - cy) / ry
            if nx * nx + ny * ny > 1.0:
                continue
            u = nx * 2.7
            rib = abs((u - round(u)) if abs(u - round(u)) < 0.5 else 0.0)
            col = ramp[2]
            if rib > 0.34:
                col = ramp[1]
            if nx < -0.15 and ny < 0.15:
                col = ramp[3] if rib < 0.25 else ramp[4]
            elif nx > 0.3 or ny > 0.35:
                col = ramp[1] if rib > 0.15 else ramp[2]
            c.put(px, py, shade(col, 1.0))
    if stem:
        sx, sy = int(round(cx)), int(round(cy - ry))
        sw = max(1, int(round(zf * 0.7)))
        for k in range(sw * 2):
            fx = FO[1] if k < sw else FO[2]
            c.put(sx - sw // 2 + k, sy, fx)
            c.put(sx - sw // 2 + k + (1 if k >= sw else 0), sy - 1, FO[2])
        c.put(sx, sy - 2, FO[3]); c.put(sx + 1, sy - 2, FO[2])
    if leaves:
        lx, ly = int(round(cx + rx * 0.72)), int(round(cy - ry * 0.35))
        lw = max(2, int(round(zf * 1.4)))
        for k in range(lw):
            c.put(lx + k, ly + (k % 2), FO[2])
            c.put(lx + k, ly - 1 + (k % 2), FO[3])
        c.put(lx + lw, ly + 1, FO[2])
        c.put(lx + lw // 2, ly + 1, FO[1])


def draw_sheaf(c: IsoCanvas, sx: int, sy: int, ramp, tall=6):
    """Tied golden sheaf of wheat with flared straw ends and 1px grain."""
    zf = c.zoom
    h = max(5, int(round(tall * zf)))
    base_half = max(2, int(round(zf * 2.0)))
    waist = int(round(h * 0.58))
    rope = PALETTE["accent"]["rope"]
    sd = int((sx * 13 + sy * 7) & 0xFFFF)
    for k in range(h):
        if k < 2:
            half = base_half
        elif k < 4:
            half = max(1, base_half - 1)
        elif k < waist:
            half = max(1, base_half - 2)
        elif k < h - 2:
            half = max(2, base_half - 1)
        else:
            half = max(2, base_half - 1)
        for dx in range(-half, half + 1):
            if k in (waist, waist + 1):
                if dx < 0:
                    col = shade(rope, 1.12)
                elif dx == 0:
                    col = rope
                else:
                    col = shade(rope, 0.8)
                if k == waist + 1 and dx >= 0:
                    col = shade(col, 0.88)
            else:
                strand = _hash(dx, sd, 71)
                if dx < -half * 0.35:
                    col = ramp[4] if strand > 0.5 else ramp[3]
                elif dx < 0:
                    col = ramp[3] if strand > 0.35 else ramp[2]
                elif dx == 0:
                    col = ramp[2] if strand > 0.2 else ramp[3]
                elif dx < half * 0.5:
                    col = ramp[2] if strand > 0.4 else ramp[1]
                else:
                    col = ramp[1] if strand > 0.35 else ramp[0]
                if k >= h - 2:
                    col = shade(col, 1.08)
                elif k < 2:
                    col = shade(col, 0.9)
                elif _hash(dx, k // 2, sd, 73) > 0.88:
                    col = shade(col, 0.88)
            c.put(sx + dx, sy - k, col)
    # wispy straws poking out of the top and base
    for dx, dy, col in ((-base_half, -h, ramp[4]), (-base_half + 2, -h - 1, ramp[4]),
                        (0, -h - 2, ramp[4]), (base_half - 1, -h, ramp[3]),
                        (base_half, -h - 1, ramp[3]), (base_half + 1, 0, ramp[1]),
                        (-base_half - 1, 0, ramp[1]), (base_half - 2, 1, ramp[0])):
        c.put(sx + dx, sy + dy, col)


def draw_corn_shock(c: IsoCanvas, sx: int, sy: int, tall=9):
    """Tied bundle of corn stalks with golden tassels and cobs."""
    CR, FO, AC = PALETTE["crop"]["corn"], PALETTE["foliage"], PALETTE["accent"]
    zf = c.zoom
    h = max(8, int(round(tall * zf)))
    rope = AC["rope"]
    # fan of individual stalks
    base_xs = (-6, -4, -2, 0, 2, 4, 6)
    for i, bx in enumerate(base_xs):
        tx = int(round(bx * 0.32))
        ty = -(h - 4)
        steps = max(abs(tx - bx), abs(ty))
        for s in range(steps + 1):
            t = s / max(1, steps)
            x = int(round(bx + (tx - bx) * t))
            y = int(round(ty * t))
            if y > -h * 0.42:
                col = FO[2] if i % 2 else FO[3]
            else:
                col = CR[2] if i % 2 else CR[3]
            if x < -1:
                col = shade(col, 1.06)
            elif x > 1:
                col = shade(col, 0.86)
            c.put(sx + x, sy + y, col)
        # tassel tufts
        for ox, oy, col in ((0, -2, CR[4]), (-1, -3, CR[3]), (1, -3, CR[3]), (0, -3, CR[4])):
            c.put(sx + tx + ox, sy + ty + oy, col)
    # golden cobs peeking from the bundle
    for cx_off, cy_off in ((-5, -int(h * 0.55)), (5, -int(h * 0.48))):
        for oy in range(4):
            for ox in range(-1, 2):
                col = CR[4] if ox < 0 else (CR[3] if ox == 0 else CR[2])
                if oy == 3 or ox == (1 if cx_off < 0 else -1):
                    col = CR[1]
                c.put(sx + cx_off + ox, sy + cy_off + oy, col)
        # green husk leaf curling off the cob
        side = -1 if cx_off < 0 else 1
        c.put(sx + cx_off + side * 2, sy + cy_off + 2, FO[3])
        c.put(sx + cx_off + side * 3, sy + cy_off + 1, FO[4])
    # broad arching leaves low on the shock
    for side in (-1, 1):
        for k in range(5):
            lx = side * (5 + k)
            ly = -2 - (k // 2) - (1 if side > 0 else 0)
            c.put(sx + lx, sy + ly, FO[4] if side < 0 else FO[3])
            if k < 3:
                c.put(sx + lx, sy + ly + 1, FO[2])
    # rope tie
    ry = -int(round(h * 0.58))
    for dx in range(-4, 5):
        col = rope if abs(dx) < 3 else shade(rope, 0.82)
        c.put(sx + dx, sy + ry, shade(col, 1.1) if dx < 0 else col)
        c.put(sx + dx, sy + ry + 1, shade(col, 0.8))


def draw_sack(c: IsoCanvas, wx, wy, height=5.5, width=2.6, colors=None, seed=0):
    """Plump tied burlap sack at native pixel detail."""
    PL, AC = PALETTE["plaster"], PALETTE["accent"]
    cols = ramp_list(colors or PL)
    rope = AC["rope"]
    zf = c.zoom
    gx, gy = c._cont(wx, wy, 0.0)
    cx, base = int(round(gx)), int(round(gy))
    h = max(7, int(round(height * zf)))
    half_max = max(2, int(round(width * zf)))
    for k in range(h):
        t = k / max(1, h - 1)
        if t < 0.16:
            half = max(1, half_max - 1)
        elif t < 0.80:
            half = half_max
        elif t < 0.88:
            half = max(2, half_max - 2)
        else:
            half = max(1, min(2, half_max - 1))
        for dx in range(-half, half + 1):
            if k in (h - 3, h - 2):
                col = shade(rope, 1.12) if dx < -half * 0.3 else (rope if dx <= 0 else shade(rope, 0.8))
            elif k == 1:
                col = shade(cols[2], 0.82) if dx >= 0 else shade(cols[3], 0.86)
            elif k == 0:
                col = cols[0] if dx >= 0 else cols[1]
            else:
                light = -dx / max(1.0, float(half_max))
                if dx < 0:
                    col = cols[4] if dx < -half * 0.35 else cols[3]
                elif dx == 0:
                    col = cols[3]
                elif dx < half * 0.5:
                    col = cols[2]
                else:
                    col = cols[1]
                col = shade(col, 0.96 + 0.12 * light)
                if _hash(dx + 20, k // 2, seed, 61) > 0.88:
                    col = shade(col, 0.9)
                elif _hash(dx, k, seed, 67) > 0.93:
                    col = shade(col, 1.08)
            c.put(cx + dx, base - k, col)
    # gathered top ears
    top = base - h
    for dx, col in ((-2, cols[4]), (-1, cols[4]), (0, cols[3]), (1, cols[2]), (2, cols[2])):
        c.put(cx + dx, top, col)
    c.put(cx - 2, top - 1, cols[4]); c.put(cx - 1, top - 1, cols[3])
    c.put(cx + 1, top - 1, cols[2]); c.put(cx + 2, top, cols[2])
    c.put(cx, top - 2, cols[3])
    # little stitched patch on some sacks
    if seed % 3 == 0:
        px, py = cx - 2, base - max(4, h // 2)
        for dx in range(-1, 3):
            for dy in range(-1, 3):
                edge = dx in (-1, 2) or dy in (-1, 2)
                col = cols[4] if dx + dy < 0 else cols[3]
                if edge:
                    col = shade(cols[2], 0.88 if (dx + dy) % 2 else 1.0)
                c.put(px + dx, py + dy, col)


def draw_apple_crate(c: IsoCanvas, x0, y0, z0, x1, y1, z1, seed=0, colors=None):
    """Slatted crate topped with a mound of crisp red/yellow apples."""
    W, AC = colors or PALETTE["wood"], PALETTE["accent"]
    c.box(x0, y0, z0, x1, y1, z1, color=W[3], pattern="planks_h", colors=W, seed=seed,
          opts={"width": 1.05, "knots": False})
    # darker rim framing the fruit
    c.line3d(x0, y1, z1 + 0.02, x1, y1, z1 + 0.02, shade(W[1], 0.92), raw=True)
    c.line3d(x1, y0, z1 + 0.02, x1, y1, z1 + 0.02, shade(W[0], 0.95), raw=True)
    cols = max(1, int(round((x1 - x0) * 0.62)))
    rows = max(1, int(round((y1 - y0) * 0.62)))
    for iy in range(rows):
        for ix in range(cols):
            ax = x0 + (x1 - x0) * (ix + 0.5) / cols
            ay = y0 + (y1 - y0) * (iy + 0.5) / rows
            px, py = c._cont(ax, ay, z1 + 0.35)
            px, py = int(round(px)), int(round(py))
            r = _hash(ix, iy, seed, 53)
            col = AC["red_light"] if r > 0.62 else (AC["red"] if r > 0.22 else AC["yellow_light"])
            # 4x4 shaded apple
            for ox, oy, f in ((0, 0, 1.0), (-1, 0, 0.84), (1, 0, 0.8), (0, 1, 0.76),
                              (0, -1, 1.08), (-1, -1, 1.06), (1, 1, 0.66)):
                c.put(px + ox, py + oy, shade(col, f))
            # tiny stem / leaf glint
            c.put(px, py - 2, PALETTE["foliage"][2] if r > 0.4 else shade(col, 0.9))
            if r > 0.72:
                c.put(px - 1, py - 2, PALETTE["foliage"][3])


def draw_prop_round_bale(c: IsoCanvas):
    HA, AC = PALETTE["hay"], PALETTE["accent"]
    c.fit(0, 0, 8, 8, bottom=49)
    iso_cylinder(c, 4, 4, 3.2, 0, 3.8, color=HA[2], colors=HA, pattern="hay", seed=3,
                 opts={"row_h": 0.9, "col_w": 1.35}, top_pattern="hay")
    tcx, tcy = c._cont(4, 4, 3.8)
    # spiral straw swirl on the round top
    for dx, dy, col in ((-1, 0, HA[1]), (0, 0, HA[2]), (1, 0, HA[1]), (0, -1, HA[3]), (-1, -1, HA[4]),
                        (1, -1, HA[2]), (0, 1, HA[2])):
        c.put(int(round(tcx)) + dx, int(round(tcy)) + dy, col)
    c.cast_shadow_box(0.8, 0.8, 7.2, 7.2, 0, 3.6)


def draw_prop_bale_stack(c: IsoCanvas):
    HA, TH, W = PALETTE["hay"], PALETTE["thatch"], PALETTE["wood"]
    c.fit(0, 0, 9, 5, bottom=49)
    bales = ((0.2, 0.4, 0, 4.4, 4.6, 2.5, HA), (4.6, 0.5, 0, 8.8, 4.7, 2.5, TH),
             (2.2, 0.8, 2.5, 6.4, 5.0, 5.0, HA))
    for i, (a, b, z0, cc, d, z1, ramp) in enumerate(bales):
        c.box(a, b, z0, cc, d, z1, color=ramp[2], pattern="hay", colors=ramp, seed=5 + i,
              opts={"row_h": 0.88, "col_w": 1.35})
        c.line3d(cc - 1.0, d + 0.01, z0 + 0.15, cc - 1.0, d + 0.01, z1 - 0.15, shade(ramp[0], 0.95), raw=True)
        c.line3d(cc - 2.7, d + 0.01, z0 + 0.15, cc - 2.7, d + 0.01, z1 - 0.15, shade(ramp[0], 0.95), raw=True)
    c.cast_shadow_box(0.2, 0.4, 8.8, 5.0, 0, 4.8)


def draw_prop_haystack(c: IsoCanvas):
    HA, TH, SO = PALETTE["hay"], PALETTE["thatch"], PALETTE["soil"]
    c.fit(0, 0, 8, 8, bottom=51)
    iso_cylinder(c, 4, 4, 3.7, 0, 4.2, color=HA[2], colors=HA, pattern="hay", seed=3,
                 opts={"row_h": 0.95, "col_w": 1.45}, top_pattern="hay")
    iso_cylinder(c, 4, 4, 2.7, 4.2, 6.8, color=TH[2], colors=TH, pattern="hay", seed=5,
                 opts={"row_h": 0.9, "col_w": 1.3}, top_pattern="hay")
    iso_cylinder(c, 4, 4, 1.25, 6.8, 8.2, color=TH[3], colors=TH, pattern="hay", seed=7,
                 opts={"row_h": 0.8, "col_w": 1.0}, top_pattern="hay")
    # golden straw wisps
    for wx, wy, wz in ((2.2, 5.2, 2.0), (5.9, 3.0, 3.4), (4.2, 6.6, 5.4), (3.0, 3.3, 6.9)):
        px, py = c._cont(wx, wy, wz)
        px, py = int(round(px)), int(round(py))
        c.put(px, py, HA[4]); c.put(px + 1, py - 1, HA[3])
    c.cast_shadow_box(0.4, 0.4, 7.6, 7.6, 0, 7.6)


def draw_prop_stooks(c: IsoCanvas):
    CR = PALETTE["crop"]["wheat"]
    SO = PALETTE["soil"]
    c.fit(0, 0, 9, 9, bottom=51)
    # little stubble patch
    iso_top_disc(c, 4.5, 4.8, 4.2, 0.2, color=SO[3], colors=SO, pattern="noise", seed=2)
    for wx, wy, tall in ((3.0, 4.4, 6), (6.0, 3.8, 7), (4.4, 6.8, 6)):
        sx, sy = c._cont(wx, wy, 0.2)
        draw_sheaf(c, int(round(sx)), int(round(sy)), CR, tall)
    c.cast_shadow_box(0.8, 1.0, 8.2, 8.6, 0, 5.5)


def draw_prop_corn_shocks(c: IsoCanvas):
    CR, FO, AC = PALETTE["crop"]["corn"], PALETTE["crop"]["pumpkin"], PALETTE["accent"]
    c.fit(0, 0, 10, 8, bottom=52)
    for wx, wy, tall in ((3.0, 5.2, 9), (5.6, 3.4, 10), (6.8, 6.0, 8)):
        sx, sy = c._cont(wx, wy, 0.0)
        draw_corn_shock(c, int(round(sx)), int(round(sy)), tall)
    draw_pumpkin_2d(c, 2.0, 7.4, 2.4, FO, stem=True, leaves=True)
    c.cast_shadow_box(0.5, 0.5, 9.2, 7.6, 0, 8.0)


def draw_prop_compost_heap(c: IsoCanvas):
    SO, FO, AC, W = PALETTE["soil"], PALETTE["foliage"], PALETTE["accent"], PALETTE["wood"]
    c.fit(0, 0, 9, 8, bottom=50)
    c.box(0.5, 0.5, 0, 8.5, 7.5, 1.6, color=SO[2], pattern="noise", colors=SO, seed=2, opts={})
    c.box(1.3, 1.1, 1.6, 7.7, 6.9, 3.2, color=SO[3], pattern="noise", colors=SO, seed=4, opts={})
    c.box(2.3, 2.0, 3.2, 6.7, 6.0, 4.6, color=SO[2], pattern="noise", colors=SO, seed=6, opts={})
    # kitchen scraps and sprouting greens on the heap
    for wx, wy, wz, col in ((2.8, 3.2, 4.65, FO[3]), (4.1, 2.8, 4.65, AC["orange"]),
                            (5.6, 3.6, 4.65, FO[4]), (3.5, 4.8, 4.65, AC["yellow_light"]),
                            (5.2, 5.1, 4.65, FO[2]), (4.6, 4.0, 4.65, AC["red_light"]),
                            (2.5, 6.2, 3.25, FO[3]), (6.0, 2.4, 3.25, FO[4])):
        px, py = c._cont(wx, wy, wz)
        c.put(int(round(px)), int(round(py)), col)
        c.put(int(round(px)) + 1, int(round(py)), shade(col, 0.85))
    # pallet slats at the front-left
    for z in (0.6, 1.15):
        c.line3d(0.4, 7.55, z, 8.6, 7.55, z, shade(W[3], 0.95), raw=True)
    c.cast_shadow_box(0.4, 0.4, 8.6, 7.6, 0, 4.5)


def draw_prop_water_butt(c: IsoCanvas):
    W, ME, AC = PALETTE["wood"], PALETTE["metal"], PALETTE["accent"]
    c.fit(0, 0, 9, 9, bottom=51)
    iso_cylinder(c, 4.5, 4.5, 2.9, 0, 5.8, color=W[2], colors=W, pattern="planks_v", seed=4,
                 opts={"width": 1.45, "knots": False}, top_pattern=None)
    for z in (1.3, 4.4, 5.6):
        iso_cylinder_band(c, 4.5, 4.5, 2.9, z, ME[2] if z < 5.0 else ME[3], thickness=0.24)
    iso_top_disc(c, 4.5, 4.5, 2.25, 5.82, color=AC["water"], colors=[AC["glass_dark"], AC["water"], AC["water_light"]], pattern="noise", raw=False)
    tcx, tcy = c._cont(4.5, 4.5, 5.84)
    c.put(int(round(tcx)) - 1, int(round(tcy)), AC["water_light"])
    c.put(int(round(tcx)) + 1, int(round(tcy)), AC["water"])
    c.cast_shadow_box(1.6, 1.6, 7.4, 7.4, 0, 5.5)


def draw_prop_hand_pump(c: IsoCanvas):
    ME, ST, AC, W = PALETTE["metal"], PALETTE["stone"], PALETTE["accent"], PALETTE["wood"]
    c.fit(0, 0, 8, 8, bottom=51)
    c.box(1.2, 1.2, 0, 6.8, 6.8, 1.2, color=ST[2], pattern="stone", colors=ST, seed=2,
          opts={"row_h": 0.9, "col_w": 2.2})
    iso_cylinder(c, 4.0, 4.0, 1.05, 1.2, 7.4, color=ME[2], colors=ME, pattern=None, top_color=ME[3])
    iso_cylinder_band(c, 4.0, 4.0, 1.05, 3.0, ME[1], thickness=0.35)
    iso_cylinder_band(c, 4.0, 4.0, 1.05, 6.7, ME[3], thickness=0.35)
    # curved spout (pixel line) and handle
    c.line3d(4.0, 4.0, 5.4, 1.0, 4.0, 5.4, ME[2], raw=True)
    c.line3d(1.0, 4.0, 5.4, 0.2, 4.0, 4.2, ME[3], raw=True)
    c.line3d(4.8, 4.0, 6.6, 7.2, 4.0, 8.2, ME[2], raw=True)
    c.line3d(7.2, 4.0, 8.2, 8.4, 4.0, 8.2, W[3], raw=True)
    px, py = c._cont(0.2, 4.0, 3.7)
    c.put(int(round(px)), int(round(py)), AC["water_light"])
    c.put(int(round(px)), int(round(py)) + 1, AC["water"])
    c.cast_shadow_box(1.0, 1.0, 7.4, 7.4, 0, 7.0)


def draw_prop_tool_rack(c: IsoCanvas):
    W, ME = PALETTE["wood"], PALETTE["metal"]
    c.fit(0, 0, 9, 5, bottom=52)
    # A-frame trestle
    for yy, col in ((3.8, W[3]), (1.2, W[2])):
        c.line3d(1.2, yy, 0, 1.2, yy, 8.2, shade(col, 0.9), raw=True)
        c.line3d(8.0, yy, 0, 8.0, yy, 8.2, shade(col, 0.9), raw=True)
        c.line3d(1.2, yy, 8.2, 8.0, yy, 8.2, col, raw=True)
    c.line3d(1.2, 1.2, 0, 1.2, 3.8, 6.4, W[2], raw=True)
    c.line3d(8.0, 1.2, 0, 8.0, 3.8, 6.4, W[2], raw=True)
    c.line3d(1.2, 3.8, 6.4, 8.0, 3.8, 6.4, W[3], raw=True)
    c.line3d(1.2, 1.2, 6.4, 8.0, 1.2, 6.4, W[2], raw=True)
    # hanging tools on the front rail
    yp = 4.0
    c.line3d(2.7, yp, 7.5, 2.7, yp, 2.0, W[4], raw=True)
    c.line3d(2.1, yp, 2.0, 3.3, yp, 2.0, ME[3], raw=True)
    for tx in (2.1, 2.5, 2.9, 3.3):
        c.line3d(tx, yp, 2.0, tx, yp, 1.3, ME[3], raw=True)
    c.line3d(4.7, yp, 7.4, 4.7, yp, 3.0, W[4], raw=True)
    c.line3d(4.7, yp, 3.0, 5.4, yp, 3.0, ME[3], raw=True)
    c.line3d(5.4, yp, 3.0, 5.4, yp, 2.3, ME[4], raw=True)
    c.line3d(6.7, yp, 7.4, 6.7, yp, 2.3, W[3], raw=True)
    c.line3d(6.2, yp, 2.3, 7.2, yp, 2.3, ME[3], raw=True)
    c.line3d(7.2, yp, 2.3, 7.2, yp, 1.5, ME[3], raw=True)
    c.cast_shadow_box(1.0, 1.0, 8.2, 4.2, 0, 7.8)


def draw_prop_plough(c: IsoCanvas):
    W, ME = PALETTE["wood"], PALETTE["metal"]
    c.fit(0, 0, 10, 7, bottom=51)
    c.box(2.0, 2.8, 2.7, 8.2, 4.6, 4.0, color=W[2], pattern="planks_h", colors=W, seed=3,
          opts={"width": 1.0, "knots": False})
    # handles sweeping back
    for yy in (3.0, 4.4):
        c.line3d(2.2, yy, 3.6, 0.3, yy, 7.8, W[4], raw=True)
    c.line3d(0.3, 3.0, 7.8, 0.3, 4.4, 7.8, W[3], raw=True)
    # metal share and mould board
    c.box(7.7, 2.4, 1.5, 9.8, 4.8, 3.8, color=ME[2], pattern="noise", colors=ME, seed=7, opts={})
    c.line3d(7.7, 4.8, 3.8, 9.8, 4.8, 2.0, ME[3], raw=True)
    c.line3d(7.7, 2.4, 1.9, 9.8, 2.4, 1.9, ME[3], raw=True)
    # little depth wheel
    draw_wheel(c, 8.2, 2.2, 1.7, rim=ME[2], hub=W[3])
    c.cast_shadow_box(0.5, 1.2, 9.8, 5.6, 0, 4.3)


def draw_prop_harrow(c: IsoCanvas):
    W, ME = PALETTE["wood"], PALETTE["metal"]
    c.fit(0, 0, 11, 8, bottom=49)
    # frame rails
    for yy in (0.8, 7.2):
        c.line3d(0.8, yy, 0.7, 10.2, yy, 0.7, W[3], raw=True)
    for xx in (0.8, 10.2):
        c.line3d(xx, 0.8, 0.7, xx, 7.2, 0.7, W[2], raw=True)
    for xx in (3.1, 5.5, 7.9):
        c.line3d(xx, 0.8, 0.72, xx, 7.2, 0.72, W[3], raw=True)
    for yy in (2.4, 4.0, 5.6):
        c.line3d(0.8, yy, 0.74, 10.2, yy, 0.74, W[2], raw=True)
    # iron teeth
    for ix in range(7):
        for iy in range(5):
            wx, wy = 1.3 + ix * 1.45, 1.5 + iy * 1.25 + (ix % 2) * 0.25
            px, py = c._cont(wx, wy, 1.5)
            c.put(int(round(px)), int(round(py)), ME[3])
            c.put(int(round(px)), int(round(py)) + 1, ME[1])
    c.line3d(0.8, 4.0, 0.8, -0.6, 4.0, 2.8, W[4], raw=True)
    c.cast_shadow_box(0.6, 0.8, 10.3, 7.3, 0, 1.2)


def draw_prop_hay_wagon(c: IsoCanvas):
    """Wooden hay cart with spoked wheels, twin shafts and a heaped hay load."""
    W, WP, HA, ME = (PALETTE[k] for k in ("wood", "wood_pale", "hay", "metal"))
    c.fit(0, 0, 13.6, 6.2, bottom=54)
    # far-side wheels tucked behind the bed
    for wx in (3.3, 8.7):
        draw_wheel(c, wx, 1.3, 4.0, rim=ME[1], hub=WP[4])
    # plank bed with iron-bound corner stakes
    c.box(1.0, 1.2, 2.6, 10.4, 5.2, 3.8, color=W[2], pattern="planks_h", colors=W, seed=5,
          opts={"width": 1.15, "knots": False}, edge=True)
    c.line3d(1.0, 1.2, 3.8, 10.4, 1.2, 3.8, shade(W[4], FACE_TOP), raw=True)
    for px_, py_ in ((1.0, 1.2), (9.85, 1.2)):
        c.box(px_, py_, 3.8, px_ + 0.55, py_ + 0.55, 4.85, color=W[3], pattern="planks_v",
              colors=W, seed=11, opts={"width": 0.8, "knots": False})
    # heaped golden hay load
    c.box(1.55, 1.65, 3.8, 9.85, 4.75, 5.25, color=HA[2], pattern="hay", colors=HA, seed=7,
          opts={"row_h": 0.9, "col_w": 1.3})
    iso_cylinder(c, 5.7, 3.2, 2.55, 5.2, 6.9, color=HA[2], colors=HA, pattern="hay", seed=9,
                 opts={"row_h": 0.9, "col_w": 1.25}, top_pattern="hay")
    # loose straw wisps escaping the load
    for wx, wy, wz in ((2.6, 4.9, 5.4), (8.8, 4.8, 5.2), (4.2, 2.1, 5.9), (7.3, 3.0, 7.0)):
        px, py = c._cont(wx, wy, wz)
        px, py = int(round(px)), int(round(py))
        c.put(px, py, HA[4]); c.put(px + 1, py - 1, HA[3]); c.put(px + 2, py, HA[2])
    # near-side stakes and long shafts reaching forward
    for px_, py_ in ((1.0, 4.65), (9.85, 4.65)):
        c.box(px_, py_, 3.8, px_ + 0.55, py_ + 0.55, 4.85, color=W[3], pattern="planks_v",
              colors=W, seed=13, opts={"width": 0.8, "knots": False})
    for yy in (1.9, 4.3):
        c.line3d(10.4, yy, 2.95, 14.7, yy, 2.0, W[4], raw=True)
        c.line3d(10.4, yy, 2.55, 14.7, yy, 1.6, W[1], raw=True)
        px, py = c._cont(14.7, yy, 2.0)
        c.put(int(round(px)), int(round(py)), WP[4])
    c.line3d(14.5, 1.9, 2.05, 14.5, 4.3, 2.05, WP[3], raw=True)
    c.line3d(14.5, 1.9, 1.65, 14.5, 4.3, 1.65, W[1], raw=True)
    # near-side spoked wheels in front of the bed
    for wx in (3.3, 8.7):
        draw_wheel(c, wx, 5.55, 4.0, rim=ME[2], hub=WP[4])
    c.cast_shadow_box(0.6, 0.9, 14.8, 6.3, 0, 6.0)


def draw_prop_milk_churns(c: IsoCanvas):
    """Three tall metal milk churns grouped on a flagstone slab."""
    ST, ME, AC, W = (PALETTE[k] for k in ("stone", "metal", "accent", "wood"))
    c.fit(0, 0, 9.6, 7.4, bottom=55)
    c.box(1.0, 1.2, 0, 8.8, 6.4, 0.85, color=ST[2], pattern="stone", colors=ST, seed=2,
          opts={"row_h": 1.0, "col_w": 2.6}, edge=True)
    # a folded cream cloth resting on the slab corner
    for k in range(3):
        c.line3d(1.5 + k * 0.28, 5.7 - k * 0.15, 0.9, 2.7 + k * 0.28, 5.7 - k * 0.15, 0.9,
                 AC["cream"] if k < 2 else AC["white"], raw=True)
    churns = ((4.9, 2.7, 1.65, 5.0, 0), (2.5, 4.55, 1.75, 5.4, 1), (7.05, 4.35, 1.65, 4.8, 2))
    for cx, cy, rr, hh, k in churns:
        body_top = 0.85 + hh * 0.72
        shoulder_top = 0.85 + hh * 0.9
        neck_top = 0.85 + hh
        iso_cylinder(c, cx, cy, rr, 0.85, body_top, color=ME[2], colors=ME,
                     top_pattern=None)
        iso_cylinder_band(c, cx, cy, rr, 1.35, shade(ME[1], 0.95), thickness=0.34)
        iso_cylinder_band(c, cx, cy, rr, body_top - 0.32, ME[1], thickness=0.34)
        # tapered shoulder, neck and lid
        iso_cylinder(c, cx, cy, rr * 0.74, body_top, shoulder_top, color=ME[2], colors=ME,
                     top_pattern=None)
        iso_cylinder(c, cx, cy, rr * 0.78, shoulder_top, shoulder_top + 0.26, color=ME[3],
                     colors=ME, top_pattern=None)
        iso_cylinder(c, cx, cy, rr * 0.5, shoulder_top, neck_top, color=ME[2], colors=ME,
                     top_pattern=None)
        iso_top_disc(c, cx, cy, rr * 0.56, neck_top + 0.04, color=ME[4] if k != 1 else ME[3])
        # little lid loop and side lug handles
        lx, ly = c._cont(cx, cy, neck_top + 0.04)
        lx, ly = int(round(lx)), int(round(ly))
        c.put(lx - 1, ly - 1, ME[1]); c.put(lx, ly - 2, ME[3]); c.put(lx + 1, ly - 1, ME[1])
        c.put(lx, ly - 2, ME[2])
        for side in (-1, 1):
            sx = int(round(lx + side * (rr * c.zoom + 0.4)))
            sy = ly + int(round(rr * c.zoom * 0.45))
            for ox, oy, col in ((0, 0, ME[1]), (side, 1, ME[0]), (side, 2, ME[1]),
                                (0, 3, ME[2])):
                c.put(sx + ox, sy + oy, col)
        # crisp specular strip down the sunlit side
        ang = math.radians(205)
        hx = cx + rr * math.cos(ang)
        hy = cy + rr * math.sin(ang)
        for z in (1.55, 2.35, body_top - 1.1, body_top - 0.55):
            if z <= body_top:
                px, py = c._cont(hx, hy, z)
                c.put(int(round(px)), int(round(py)), ME[4])
        # painted cream band on the middle churn
        if k == 1:
            iso_cylinder_band(c, cx, cy, rr, 3.45, AC["cream"], thickness=0.26)
    # a couple of tiny milk droplets on the slab
    for wx, wy in ((3.3, 5.9), (4.0, 6.1)):
        px, py = c._cont(wx, wy, 0.88)
        c.put(int(round(px)), int(round(py)), AC["white"])
    c.cast_shadow_box(0.9, 1.1, 9.0, 6.6, 0, 5.8)


def draw_prop_milking_stool(c: IsoCanvas):
    """Splayed three-leg milking stool beside a wooden pail of warm milk."""
    W, WP, ME, AC = (PALETTE[k] for k in ("wood", "wood_pale", "metal", "accent"))
    c.fit(0, 0, 8.4, 6.8, bottom=55)
    # pail of milk
    iso_cylinder(c, 2.3, 4.4, 1.9, 0, 2.55, color=WP[2], colors=WP, pattern="planks_v",
                 seed=3, opts={"width": 0.9, "knots": False}, top_pattern=None)
    iso_cylinder_band(c, 2.3, 4.4, 1.9, 0.55, ME[1], thickness=0.36)
    iso_cylinder_band(c, 2.3, 4.4, 1.9, 2.3, ME[2], thickness=0.32)
    iso_top_disc(c, 2.3, 4.4, 1.6, 2.58, color=AC["white"])
    tx, ty = c._cont(2.3, 4.4, 2.6)
    tx, ty = int(round(tx)), int(round(ty))
    # milk swirl and highlight
    c.put(tx - 2, ty, AC["cream"]); c.put(tx, ty - 1, AC["cream"])
    c.put(tx + 1, ty, AC["cream"]); c.put(tx - 1, ty + 1, shade(AC["cream"], 0.96))
    # arched pail handle
    half_w = int(round(1.9 * c.zoom))
    for dx in range(-half_w, half_w + 1):
        t = dx / max(1.0, float(half_w))
        h = int(round(4.2 * math.sqrt(max(0.0, 1.0 - t * t))))
        yy = int(round(ty - h))
        c.put(tx + dx, yy, ME[3] if dx <= 0 else ME[2])
        if abs(dx) < half_w - 0:
            c.put(tx + dx, yy + 1, ME[1])
    # three splayed stool legs
    for (ax, ay), (bx, by) in (((4.75, 1.35), (3.95, 0.8)), ((6.85, 1.35), (7.7, 0.8)),
                               ((5.8, 3.2), (5.8, 4.15))):
        c.line3d(ax, ay, 2.85, bx, by, 0.0, W[3], raw=True)
        c.line3d(ax + 0.22, ay + 0.08, 2.85, bx + 0.22, by + 0.08, 0.0, W[1], raw=True)
    # rustic seat board with a rope grip
    c.box(4.55, 1.15, 2.85, 7.05, 3.4, 3.32, color=W[3], pattern="planks_h", colors=W,
          seed=7, opts={"width": 0.9, "knots": False}, edge=True)
    c.line3d(4.85, 2.5, 3.35, 6.75, 2.5, 3.35, AC["rope"], raw=True)
    c.line3d(4.85, 2.78, 3.35, 6.75, 2.78, 3.35, shade(AC["rope"], 0.82), raw=True)
    c.line3d(4.85, 2.5, 3.35, 4.85, 2.78, 3.35, AC["rope"], raw=True)
    c.line3d(6.75, 2.5, 3.35, 6.75, 2.78, 3.35, shade(AC["rope"], 0.85), raw=True)
    c.cast_shadow_box(0.5, 2.4, 4.3, 6.3, 0, 2.6)
    c.cast_shadow_box(4.0, 0.7, 7.7, 4.3, 0, 3.2)


def draw_prop_butter_churn(c: IsoCanvas):
    """Barrel butter churn with iron hoops, dasher plunger and side crank."""
    W, WP, ME, AC = (PALETTE[k] for k in ("wood", "wood_pale", "metal", "accent"))
    c.fit(0, 0, 7.4, 7.2, bottom=54)
    # three little splayed feet
    for fx, fy, bx, by in ((2.2, 2.5, 1.8, 1.9), (4.9, 2.4, 5.2, 1.8), (3.5, 5.5, 3.5, 6.2)):
        c.line3d(fx, fy, 0.9, bx, by, 0.0, W[2], raw=True)
        c.line3d(fx + 0.22, fy, 0.9, bx + 0.22, by, 0.0, W[0], raw=True)
    # coopered barrel body
    iso_cylinder(c, 3.5, 3.5, 2.35, 0.8, 6.2, color=W[2], colors=W, pattern="planks_v",
                 seed=4, opts={"width": 1.25, "knots": False}, top_pattern=None)
    for z in (1.25, 4.15, 5.95):
        iso_cylinder_band(c, 3.5, 3.5, 2.35, z, ME[1] if z < 5.0 else ME[2], thickness=0.34)
    iso_top_disc(c, 3.5, 3.5, 2.05, 6.26, color=W[3], colors=W, pattern="planks_h", seed=6,
                 opts={"width": 1.0, "knots": False})
    # dasher rod rising from the lid with a T-grip
    for ox, col in ((-0.16, W[4]), (0.16, W[1])):
        c.line3d(3.5 + ox, 3.5, 6.25, 3.5 + ox, 3.5, 9.1, col, raw=True)
    c.line3d(2.25, 3.5, 8.95, 4.75, 3.5, 8.95, WP[4], raw=True)
    c.line3d(2.25, 3.5, 8.62, 4.75, 3.5, 8.62, WP[1], raw=True)
    kx, ky = c._cont(4.75, 3.5, 8.95)
    c.put(int(round(kx)), int(round(ky)), WP[4])
    # side crank on the sunlit face
    c.line3d(4.95, 2.0, 4.2, 5.9, 1.5, 4.2, ME[2], raw=True)
    c.line3d(5.9, 1.5, 4.2, 5.9, 1.5, 5.6, ME[3], raw=True)
    c.line3d(5.9, 1.5, 5.6, 5.9, 1.9, 5.6, WP[4], raw=True)
    c.line3d(5.9, 1.9, 5.6, 5.9, 1.9, 5.0, WP[3], raw=True)
    cx, cy = c._cont(4.9, 2.04, 4.2)
    c.put(int(round(cx)), int(round(cy)), ME[0])
    # little butter mould with a golden pat beside the churn
    c.box(5.35, 4.35, 0.0, 6.55, 5.55, 0.55, color=WP[3], pattern="planks_h", colors=WP,
          seed=15, opts={"width": 0.8, "knots": False})
    bx, by = c._cont(5.95, 4.95, 0.65)
    bx, by = int(round(bx)), int(round(by))
    for ox in (-1, 0, 1):
        c.put(bx + ox, by, AC["yellow_light"])
        c.put(bx + ox, by - 1, AC["yellow"] if ox else AC["white"])
    c.cast_shadow_box(0.8, 1.0, 6.3, 6.4, 0, 6.4)
    c.cast_shadow_box(5.2, 4.2, 6.7, 5.7, 0, 1.0)


def draw_prop_cider_press(c: IsoCanvas):
    """Timber screw press with apple basket, juice barrel and a few loose apples."""
    W, WV, WP, ME, ST, AC, FO = (PALETTE[k] for k in ("wood", "wood_weathered", "wood_pale",
                                                      "metal", "stone", "accent", "foliage"))
    c.fit(0, 0, 10.6, 9.0, bottom=54)
    # weathered grey plank deck so the warm timber frame and basket stand out
    c.box(0.4, 0.5, 0.0, 9.5, 8.5, 0.75, color=WV[2], pattern="planks_h", colors=WV, seed=3,
          opts={"width": 1.15, "knots": False}, edge=True)
    # dark timber frame: back post
    c.box(2.7, 0.8, 0.75, 3.7, 1.8, 7.7, color=W[1], pattern="planks_v", colors=W, seed=6,
          opts={"width": 1.2, "knots": False}, edge=True)
    # pale staved apple basket with iron hoops
    iso_cylinder(c, 3.2, 4.1, 2.3, 0.75, 3.9, color=WP[2], colors=WP, pattern="planks_v",
                 seed=8, opts={"width": 0.95, "knots": False}, top_pattern=None)
    iso_cylinder_band(c, 3.2, 4.1, 2.3, 1.15, ME[1], thickness=0.34)
    iso_cylinder_band(c, 3.2, 4.1, 2.3, 3.5, ME[2], thickness=0.32)
    mash = (AC["red"], AC["red_light"], AC["yellow_light"], AC["orange"])
    iso_top_disc(c, 3.2, 4.1, 2.15, 3.94, color=AC["red"], pattern="noise", colors=mash,
                 seed=10)
    for wx, wy, col in ((1.6, 4.6, AC["yellow_light"]), (2.2, 5.9, AC["red_light"]),
                        (4.6, 5.3, AC["orange"]), (4.4, 3.2, AC["yellow_light"]),
                        (2.2, 3.0, AC["red_light"])):
        px, py = c._cont(wx, wy, 3.98)
        c.put(int(round(px)), int(round(py)), col)
    # bright pressing plate sitting on the mash
    iso_top_disc(c, 3.2, 4.1, 1.5, 4.12, color=WP[4], colors=WP, pattern="planks_h", seed=12,
                 opts={"width": 0.85, "knots": False})
    # front post and pale crossbeam
    c.box(2.7, 6.5, 0.75, 3.7, 7.5, 7.7, color=W[1], pattern="planks_v", colors=W, seed=7,
          opts={"width": 1.2, "knots": False}, edge=True)
    c.box(2.2, 0.4, 7.7, 4.2, 8.0, 8.95, color=WP[2], pattern="planks_h", colors=WP, seed=9,
          opts={"width": 1.15, "knots": False}, edge=True)
    # iron bolts on the beam ends
    for bx_, by_, bz_ in ((2.55, 7.05, 8.35), (3.85, 1.35, 8.35)):
        px, py = c._cont(bx_, by_, bz_)
        c.put(int(round(px)), int(round(py)), ME[1])
        c.put(int(round(px)), int(round(py)) - 1, ME[3])
    # angled braces under the beam
    c.line3d(3.2, 1.82, 7.05, 2.95, 1.2, 7.72, WP[4], raw=True)
    c.line3d(3.2, 6.48, 7.05, 2.95, 7.1, 7.72, WP[2], raw=True)
    # threaded screw rod descending onto the pressing plate
    sx, sy_top = c._cont(3.2, 4.1, 9.75)
    _, sy_bot = c._cont(3.2, 4.1, 4.1)
    sx, sy_top, sy_bot = int(round(sx)), int(round(sy_top)), int(round(sy_bot))
    for py in range(sy_top, sy_bot + 1):
        k = py - sy_top
        col = ME[3] if (k // 2) % 2 == 0 else ME[1]
        c.put(sx - 1, py, shade(col, 1.1))
        c.put(sx, py, col)
        c.put(sx + 1, py, shade(ME[0], 0.92))
    # long pale turning lever through the top of the screw
    c.line3d(0.8, 4.1, 9.55, 5.6, 4.1, 9.55, WP[4], raw=True)
    c.line3d(0.8, 4.1, 9.15, 5.6, 4.1, 9.15, WP[1], raw=True)
    for lx in (0.8, 5.6):
        px, py = c._cont(lx, 4.1, 9.55)
        c.put(int(round(px)), int(round(py)) - 1, WP[4])
        c.put(int(round(px)), int(round(py)), WP[2])
    px, py = c._cont(3.2, 4.1, 9.55)
    px, py = int(round(px)), int(round(py))
    c.put(px - 1, py, ME[1]); c.put(px, py - 1, ME[4]); c.put(px + 1, py, ME[1])
    # pale juice barrel at the right, brimming with golden cider
    iso_cylinder(c, 8.2, 5.6, 2.05, 0.75, 4.0, color=WP[2], colors=WP, pattern="planks_v",
                 seed=14, opts={"width": 1.0, "knots": False}, top_pattern=None)
    iso_cylinder_band(c, 8.2, 5.6, 2.05, 1.15, ME[1], thickness=0.34)
    iso_cylinder_band(c, 8.2, 5.6, 2.05, 3.65, ME[2], thickness=0.32)
    iso_top_disc(c, 8.2, 5.6, 1.72, 4.05, color=AC["orange"],
                 pattern="noise", colors=(AC["orange"], AC["orange_light"],
                                          AC["yellow_light"], AC["yellow"]), seed=16)
    jx, jy = c._cont(7.8, 5.35, 4.1)
    c.put(int(round(jx)), int(round(jy)), AC["white"])
    c.put(int(round(jx)) + 1, int(round(jy)), AC["yellow_light"])
    # pale runoff gutter from the basket, with a little amber stream
    c.line3d(4.9, 4.9, 1.55, 6.75, 5.3, 4.15, WP[4], raw=True)
    c.line3d(4.9, 4.9, 1.15, 6.75, 5.3, 3.75, WP[1], raw=True)
    gx, gy = c._cont(6.8, 5.32, 4.1)
    gx, gy = int(round(gx)), int(round(gy))
    c.put(gx, gy + 1, AC["yellow_light"]); c.put(gx, gy + 2, AC["orange_light"])
    c.put(gx, gy + 3, AC["orange"])
    # loose fresh apples on the deck
    for ax, ay, r in ((4.5, 7.55, 0.95), (5.45, 7.9, 0.1), (6.25, 7.35, 0.55)):
        px, py = c._cont(ax, ay, 1.15)
        px, py = int(round(px)), int(round(py))
        col = AC["red_light"] if r > 0.75 else (AC["yellow_light"] if r > 0.3 else AC["red"])
        for ox, oy, f in ((0, 0, 1.0), (-1, 0, 0.84), (1, 0, 0.8), (0, 1, 0.76),
                          (0, -1, 1.08), (-1, -1, 1.06), (1, 1, 0.66)):
            c.put(px + ox, py + oy, shade(col, f))
        c.put(px, py - 2, FO[2])
        c.put(px + 1, py - 2, FO[4])
    c.cast_shadow_box(0.3, 0.5, 9.7, 8.6, 0, 8.7)


def draw_prop_pumpkin_pile(c: IsoCanvas):
    """A cosy heap of ripe pumpkins and one green squash on a straw bed."""
    HA, SO, FO, AC = (PALETTE[k] for k in ("hay", "soil", "foliage", "accent"))
    CR = PALETTE["crop"]
    c.fit(0, 0, 9.0, 8.2, bottom=55)
    iso_ground_disc(c, 4.7, 4.4, 4.35, 0.35, HA, SO, seed=3)
    # scatter straw wisps on the bed
    for wx, wy in ((1.4, 5.8), (2.6, 2.4), (7.3, 2.6), (7.8, 6.4), (4.2, 7.5)):
        px, py = c._cont(wx, wy, 0.38)
        px, py = int(round(px)), int(round(py))
        c.put(px, py, HA[4]); c.put(px + 1, py, HA[3]); c.put(px + 2, py + 1, HA[2])
        c.put(px - 1, py + 1, HA[2])
    pumpkins = (
        (3.2, 2.8, 2.55, CR["pumpkin"], 1),
        (2.0, 5.9, 1.85, CR["carrot"], 5),
        (5.9, 3.6, 2.15, CR["pumpkin"], 9),
        (6.0, 6.4, 2.0, CR["melon"], 13),
    )
    for wx, wy, rr, ramp_, sd in sorted(pumpkins, key=lambda p: p[0] + p[1]):
        draw_pumpkin_2d(c, wx, wy, rr, ramp_, stem=True, leaves=True)
        # tiny pale highlight fleck on the sunlit shoulder
        px, py = c._cont(wx - rr * 0.35, wy + rr * 0.15, rr * 1.05)
        c.put(int(round(px)), int(round(py)), ramp_[4])
    # an autumn leaf tucked at the front edge
    lx, ly = c._cont(4.0, 7.6, 0.55)
    lx, ly = int(round(lx)), int(round(ly))
    for ox, oy, col in ((0, 0, AC["orange"]), (1, 0, AC["orange_light"]), (2, 1, AC["orange"]),
                        (3, 1, AC["red_light"]), (1, 1, AC["red"])):
        c.put(lx + ox, ly + oy, col)
    c.cast_shadow_box(0.6, 0.8, 8.8, 8.0, 0, 2.4)


def draw_prop_apple_crates(c: IsoCanvas):
    """Stacked slatted apple crates with a couple of loose windfalls."""
    W, WP, AC, FO = (PALETTE[k] for k in ("wood", "wood_pale", "accent", "foliage"))
    c.fit(0, 0, 9.4, 8.4, bottom=54)
    # back crate, a smaller crate perched on top, then the front crate
    draw_apple_crate(c, 4.2, 0.8, 0.0, 8.8, 4.2, 2.4, seed=3)
    draw_apple_crate(c, 4.55, 1.15, 2.4, 8.45, 3.85, 4.35, seed=7, colors=WP)
    draw_apple_crate(c, 0.7, 3.8, 0.0, 5.1, 7.2, 2.4, seed=5)
    # loose apples resting on the ground at front-right
    for ax, ay, r in ((6.2, 6.9, 0.72), (7.1, 7.35, 0.15), (5.6, 8.0, 0.45)):
        px, py = c._cont(ax, ay, 0.75)
        px, py = int(round(px)), int(round(py))
        col = AC["yellow_light"] if r > 0.6 else (AC["red_light"] if r > 0.3 else AC["red"])
        for ox, oy, f in ((0, 0, 1.0), (-1, 0, 0.84), (1, 0, 0.8), (0, 1, 0.76),
                          (0, -1, 1.08), (-1, -1, 1.06), (1, 1, 0.66)):
            c.put(px + ox, py + oy, shade(col, f))
        c.put(px, py - 2, FO[2])
        if r > 0.3:
            c.put(px - 1, py - 2, FO[4])
    c.cast_shadow_box(0.3, 0.5, 9.0, 8.4, 0, 4.2)


def draw_prop_seed_sacks(c: IsoCanvas):
    """Plump burlap seed sacks with a spilled scoop of golden grain."""
    PL, WP, SO, ME, AC = (PALETTE[k] for k in ("plaster", "wood_pale", "soil", "metal", "accent"))
    c.fit(0, 0, 9.0, 8.8, bottom=54)
    sacks = (
        (2.8, 2.6, 5.4, 2.7, PL, 0),
        (6.0, 2.2, 5.8, 2.8, WP, 1),
        (2.0, 6.4, 4.6, 2.3, PL, 2),
        (4.2, 5.1, 5.1, 2.6, PL, 3),
        (7.3, 4.8, 4.9, 2.4, WP, 4),
    )
    for wx, wy, hh, ww, cols, sd in sorted(sacks, key=lambda s: s[0] + s[1]):
        draw_sack(c, wx, wy, height=hh, width=ww, colors=cols, seed=sd)
    # spilled grain and a small tin scoop on the ground at front
    iso_top_disc(c, 5.2, 7.8, 1.65, 0.06, color=SO[3], colors=SO, pattern="noise", seed=9)
    for gx, gy, col in ((4.5, 7.5, AC["yellow"]), (5.0, 7.6, AC["yellow_light"]),
                        (5.5, 7.4, AC["yellow_light"]), (5.8, 7.8, AC["yellow"]),
                        (4.9, 8.0, AC["cream"]), (5.3, 8.1, AC["yellow"]),
                        (6.0, 8.2, AC["yellow_light"])):
        px, py = c._cont(gx, gy, 0.1)
        c.put(int(round(px)), int(round(py)), col)
    # tin scoop lying beside the spill
    c.line3d(3.3, 7.5, 0.25, 4.2, 7.9, 0.25, WP[4], raw=True)
    sx, sy = c._cont(4.35, 7.95, 0.35)
    sx, sy = int(round(sx)), int(round(sy))
    for ox, oy, col in ((-1, 0, ME[3]), (0, 0, ME[4]), (1, 0, ME[2]), (0, -1, ME[4]),
                        (-1, 1, ME[1]), (0, 1, ME[1]), (1, 1, ME[0])):
        c.put(sx + ox, sy + oy, col)
    c.cast_shadow_box(0.6, 0.8, 8.6, 8.6, 0, 5.6)


def draw_prop_feed_trough(c: IsoCanvas):
    """Long timber feed trough piled with grain and chopped greens."""
    W, HA, SO, FO, AC, ME = (PALETTE[k] for k in ("wood", "hay", "soil", "foliage", "accent", "metal"))
    c.fit(0, 0, 11.0, 5.2, bottom=55)
    # splayed legs under each corner
    for lx, ly in ((1.35, 1.5), (8.75, 1.5), (1.35, 3.3), (8.75, 3.3)):
        c.box(lx, ly, 0.0, lx + 0.85, ly + 0.8, 1.1, color=W[1], pattern="planks_v", colors=W,
              seed=int(lx * 7 + ly * 3), opts={"width": 0.9, "knots": False}, edge=True)
    # raised end boards
    c.box(0.82, 1.15, 1.0, 1.22, 4.1, 3.3, color=W[3], pattern="planks_v", colors=W, seed=13,
          opts={"width": 0.9, "knots": False}, edge=True)
    c.box(9.78, 1.15, 1.0, 10.18, 4.1, 3.3, color=W[2], pattern="planks_v", colors=W, seed=14,
          opts={"width": 0.9, "knots": False}, edge=True)
    # trough body
    c.box(0.9, 1.2, 1.0, 10.1, 4.1, 2.85, color=W[2], pattern="planks_h", colors=W, seed=3,
          opts={"width": 1.1, "knots": False}, edge=True)
    # dark hollow, grain heap and scattered fodder flecks
    c.fill_top(1.3, 1.55, 9.7, 3.75, 2.87, color=SO[1], pattern="noise", colors=SO, seed=5, raw=True)
    c.fill_top(1.55, 1.78, 9.45, 3.52, 2.92, color=HA[2], pattern="noise", colors=HA, seed=7, raw=True)
    for wx, wy, col in ((2.2, 2.4, HA[4]), (3.4, 2.9, FO[3]), (4.6, 2.2, AC["orange"]),
                        (5.5, 3.0, HA[4]), (6.2, 2.5, FO[4]), (7.1, 2.9, AC["red_light"]),
                        (8.0, 2.3, HA[3]), (8.7, 3.0, FO[3]), (3.9, 3.3, HA[3]),
                        (6.8, 3.3, AC["yellow_light"])):
        px, py = c._cont(wx, wy, 2.96)
        c.put(int(round(px)), int(round(py)), col)
    # bright top rims and a centre iron strap
    c.line3d(0.9, 4.1, 2.88, 10.1, 4.1, 2.88, W[4], raw=True)
    c.line3d(0.9, 4.1, 2.45, 10.1, 4.1, 2.45, shade(W[1], 0.95), raw=True)
    c.line3d(10.1, 1.2, 2.88, 10.1, 4.1, 2.88, W[2], raw=True)
    mx, my = 5.5, 4.11
    c.line3d(mx, my, 1.05, mx, my, 2.8, ME[1], raw=True)
    c.line3d(mx + 0.25, my, 1.05, mx + 0.25, my, 2.8, shade(ME[3], 0.95), raw=True)
    c.cast_shadow_box(0.8, 1.0, 10.3, 5.1, 0, 3.2)


def draw_prop_hay_rack(c: IsoCanvas):
    """Slatted timber hay feeder with a golden heap of hay inside."""
    W, HA, FO = PALETTE["wood"], PALETTE["hay"], PALETTE["foliage"]
    c.fit(0, 0, 10.4, 5.4, bottom=52)
    # far posts and back slats
    for px_ in (1.2, 8.5):
        c.box(px_, 0.8, 0.0, px_ + 0.85, 1.65, 4.5, color=W[2], pattern="planks_v", colors=W,
              seed=int(px_ * 3), opts={"width": 1.0, "knots": False}, edge=True)
    for z in (1.35, 2.7, 4.05):
        c.line3d(1.25, 1.66, z, 9.3, 1.66, z, W[3], raw=True)
        c.line3d(1.25, 1.66, z - 0.5, 9.3, 1.66, z - 0.5, W[1], raw=True)
    # hay packed into the rack
    c.box(1.55, 1.5, 0.45, 8.75, 3.7, 4.4, color=HA[2], pattern="hay", colors=HA, seed=7,
          opts={"row_h": 0.9, "col_w": 1.3})
    iso_cylinder(c, 5.1, 2.6, 2.35, 4.35, 6.05, color=HA[2], colors=HA, pattern="hay", seed=9,
                 opts={"row_h": 0.9, "col_w": 1.25}, top_pattern="hay")
    for wx, wy, wz in ((2.6, 3.9, 2.9), (7.8, 3.7, 2.1), (4.0, 3.8, 3.6), (6.1, 2.2, 6.15),
                       (7.3, 3.9, 1.2)):
        px, py = c._cont(wx, wy, wz)
        px, py = int(round(px)), int(round(py))
        c.put(px, py, HA[4]); c.put(px + 1, py + 1, HA[3]); c.put(px - 1, py, HA[3])
    # near posts and rails framing the hay
    for px_ in (1.2, 8.5):
        c.box(px_, 4.05, 0.0, px_ + 0.85, 4.9, 4.5, color=W[3], pattern="planks_v", colors=W,
              seed=int(px_ * 5 + 2), opts={"width": 1.0, "knots": False}, edge=True)
    for z in (1.35, 2.7, 4.05):
        c.line3d(1.25, 4.92, z, 9.3, 4.92, z, W[4], raw=True)
        c.line3d(1.25, 4.92, z - 0.5, 9.3, 4.92, z - 0.5, W[1], raw=True)
    c.cast_shadow_box(0.8, 0.8, 9.5, 5.0, 0, 5.0)


def draw_prop_chicken_feeder(c: IsoCanvas):
    """Round wooden grain dish with a galvanised poultry hopper and red band."""
    W, WP, ME, HA, SO, AC = (PALETTE[k] for k in ("wood", "wood_pale", "metal", "hay", "soil", "accent"))
    RED = (shade(AC["red"], 0.55), shade(AC["red"], 0.78), AC["red"], AC["red_light"],
           shade(AC["red_light"], 1.12))
    c.fit(0, 0, 6.8, 6.8, bottom=55)
    # low wooden trough dish
    iso_cylinder(c, 3.4, 3.4, 2.95, 0.0, 1.3, color=W[2], colors=W, pattern="planks_v",
                 seed=3, opts={"width": 1.15, "knots": False}, top_pattern=None)
    iso_cylinder_band(c, 3.4, 3.4, 2.95, 1.26, WP[4], thickness=0.3)
    iso_top_disc(c, 3.4, 3.4, 2.68, 1.32, color=SO[1])
    # generous golden grain ring
    iso_top_disc(c, 3.4, 3.4, 2.42, 1.36, color=HA[2], pattern="noise", colors=HA, seed=5)
    for wx, wy, col in ((1.5, 3.2, HA[4]), (2.2, 4.7, AC["yellow_light"]), (3.4, 5.3, HA[4]),
                        (4.8, 4.8, HA[3]), (5.1, 3.1, AC["yellow_light"]), (3.0, 2.2, HA[4]),
                        (1.8, 4.7, HA[3]), (4.2, 2.3, HA[4])):
        px, py = c._cont(wx, wy, 1.38)
        c.put(int(round(px)), int(round(py)), col)
    # central hopper: lower drum, bright red painted band, upper drum and domed cap
    iso_cylinder(c, 3.4, 3.4, 1.3, 1.3, 2.25, color=ME[2], colors=ME, top_pattern=None)
    iso_cylinder(c, 3.4, 3.4, 1.38, 2.2, 2.85, color=RED[2], colors=RED, top_pattern=None)
    iso_cylinder(c, 3.4, 3.4, 1.15, 2.82, 3.75, color=ME[2], colors=ME, top_pattern=None)
    iso_cylinder(c, 3.4, 3.4, 0.95, 3.75, 4.35, color=ME[3], colors=ME, top_pattern=None)
    iso_top_disc(c, 3.4, 3.4, 0.98, 4.4, color=ME[4])
    # little carry knob
    tx, ty = c._cont(3.4, 3.4, 4.4)
    tx, ty = int(round(tx)), int(round(ty))
    for ox, oy, col in ((-1, -1, ME[2]), (0, -2, ME[3]), (1, -1, ME[1]), (0, -1, ME[1])):
        c.put(tx + ox, ty + oy, col)
    # specular strips on the drums and the red band
    ang = math.radians(205)
    for rad, zs, col in ((1.3, (1.6, 2.0), ME[4]), (1.38, (2.35, 2.6, 2.78), RED[4]),
                         (1.15, (3.05, 3.4, 3.7), ME[4])):
        hx, hy = 3.4 + rad * math.cos(ang), 3.4 + rad * math.sin(ang)
        for z in zs:
            px, py = c._cont(hx, hy, z)
            c.put(int(round(px)), int(round(py)), col)
    # a few spilled kernels around the foot
    for wx, wy in ((1.6, 5.9), (2.3, 6.1), (5.1, 5.6)):
        px, py = c._cont(wx, wy, 0.05)
        c.put(int(round(px)), int(round(py)), HA[4])
    c.cast_shadow_box(0.5, 0.5, 6.9, 6.9, 0, 4.3)


def draw_prop_egg_baskets(c: IsoCanvas):
    """Two woven wicker baskets brimming with straw and fresh farm eggs."""
    W, WP, SO, HA, AC = (PALETTE[k] for k in ("wood", "wood_pale", "soil", "hay", "accent"))
    c.fit(0, 0, 9.4, 7.6, bottom=54)

    def egg(px, py, col):
        rows = ((1, 2, "light"), (0, 4, "light"), (0, 4, "mid"), (0, 4, "mid"),
                (1, 2, "dark"))
        for yy, (x_start, x_end, tone) in enumerate(rows):
            for xx in range(x_start, x_end):
                if tone == "light":
                    c0 = AC["white"] if xx < 2 else col
                elif tone == "mid":
                    c0 = col
                else:
                    c0 = shade(col, 0.76)
                if xx == 3:
                    c0 = shade(c0, 0.86)
                c.put(px + xx - 2, py + yy - 2, c0)

    def basket(cx, cy, r, h, ramp, seed, eggs, handle_h):
        iso_cylinder(c, cx, cy, r, 0.0, h, color=ramp[2], colors=ramp, pattern="weave",
                     seed=seed, opts={"row_h": 0.75, "col_w": 1.15}, top_pattern=None)
        iso_cylinder_band(c, cx, cy, r, h - 0.08, ramp[4], thickness=0.3)
        iso_top_disc(c, cx, cy, r * 0.84, h + 0.06, color=shade(SO[0], 0.9))
        # straw nest
        for k in range(8):
            a = k * math.pi / 4.0 + seed * 0.3
            wx = cx + math.cos(a) * r * 0.66
            wy = cy + math.sin(a) * r * 0.66
            px, py = c._cont(wx, wy, h + 0.12)
            px, py = int(round(px)), int(round(py))
            c.put(px, py, HA[4] if k % 2 == 0 else HA[3])
            c.put(px + 1, py, HA[2])
        # eggs resting in the straw, sorted back to front
        placed = sorted(eggs, key=lambda e: e[0] + e[1])
        for dx, dy, col in placed:
            px, py = c._cont(cx + dx, cy + dy, h + 0.42)
            egg(int(round(px)), int(round(py)), col)
        # arched wicker handle
        tx, ty = c._cont(cx, cy, h + 0.15)
        tx, ty = int(round(tx)), int(round(ty))
        half_w = int(round(r * c.zoom))
        for dx in range(-half_w, half_w + 1):
            t = dx / max(1.0, float(half_w))
            hh_ = int(round(handle_h * math.sqrt(max(0.0, 1.0 - t * t))))
            yy = int(round(ty - hh_))
            c.put(tx + dx, yy, ramp[4] if dx <= 0 else ramp[3])
            c.put(tx + dx, yy + 1, ramp[2] if dx <= 0 else ramp[1])

    # deep walnut-brown basket with three cream eggs
    basket(2.9, 4.5, 2.7, 3.0, W, 3,
           ((-1.0, -0.5, AC["cream"]), (0.55, -0.7, AC["white"]),
            (-0.1, 0.62, AC["cream"])), 5.8)
    # paler round basket with fresh white eggs
    basket(7.1, 3.15, 2.15, 2.25, WP, 5,
           ((-0.65, -0.3, AC["white"]), (0.55, 0.12, AC["cream"]),
            (-0.1, 0.55, AC["white"])), 4.4)
    # a single windfall egg in the straw at front-left
    px, py = c._cont(1.45, 6.9, 0.55)
    egg(int(round(px)), int(round(py)), AC["cream"])
    px, py = c._cont(1.05, 6.55, 0.1)
    px, py = int(round(px)), int(round(py))
    for ox in range(-2, 4):
        c.put(px + ox, py, HA[3] if ox % 2 else HA[4])
    c.cast_shadow_box(0.2, 1.5, 5.1, 6.5, 0, 3.2)
    c.cast_shadow_box(5.0, 1.3, 9.2, 5.1, 0, 2.5)


def draw_prop_cold_frame(c: IsoCanvas):
    """Low timber cold frame with rows of seedlings and a propped glass lid."""
    W, WP, SO, FO, FL, AC = (PALETTE[k] for k in ("wood", "wood_pale", "soil", "foliage",
                                                  "foliage_light", "accent"))
    c.fit(0, 0, 8.8, 6.2, bottom=55)
    # propped glazed lid leaning up behind the frame
    ha, hb = (1.05, 1.35, 1.95), (8.15, 1.35, 1.95)
    ta, tb = (1.05, -0.25, 4.55), (8.15, -0.25, 4.55)
    pts = [c._cont(*p) for p in (ha, hb, tb, ta)]
    glass = AC["glass_light"]
    for px, py in c._pixels_in_convex(pts):
        span = int((px * 3 + py * 2) % 13)
        col = shade(glass, 0.9) if span == 0 else glass
        if 2 <= int((px + py * 0.6)) % 11 <= 3:
            col = AC["white"]
        if px > max(p[0] for p in pts) - 2:
            col = AC["glass"]
        c.put(px, py, col)

    def bar(x0, y0, z0, x1, y1, z1, col=WP[4]):
        c.line3d(x0, y0, z0, x1, y1, z1, col, raw=True)
        c.line3d(x0, y0, z0 - 0.45, x1, y1, z1 - 0.45, shade(W[1], 0.95), raw=True)

    # lid frame and glazing bars
    bar(*ha, *hb)
    bar(*ta, *tb)
    bar(*ha, *ta)
    bar(*hb, *tb)
    for xx in (3.4, 5.8):
        c.line3d(xx, 1.35, 1.95, xx, -0.25, 4.55, WP[3], raw=True)
        c.line3d(xx + 0.28, 1.35, 1.95, xx + 0.28, -0.25, 4.55, shade(W[1], 0.95), raw=True)
    c.line3d(1.05, 0.55, 3.25, 8.15, 0.55, 3.25, WP[3], raw=True)
    c.line3d(1.05, 0.55, 2.85, 8.15, 0.55, 2.85, shade(W[1], 0.95), raw=True)
    # little wooden lid prop on the left
    c.line3d(0.75, 3.0, 1.6, 0.85, 1.5, 3.55, WP[3], raw=True)
    # timber base frame
    c.box(0.8, 1.2, 0.0, 8.2, 5.2, 1.6, color=W[2], pattern="planks_h", colors=W, seed=5,
          opts={"width": 1.0, "knots": False}, edge=True)
    c.line3d(0.8, 5.2, 1.62, 8.2, 5.2, 1.62, W[4], raw=True)
    c.line3d(8.2, 1.2, 1.62, 8.2, 5.2, 1.62, W[2], raw=True)
    c.line3d(0.8, 1.2, 1.62, 0.8, 5.2, 1.62, W[3], raw=True)
    # dark soil bed and sunny inner rim
    c.fill_top(1.15, 1.55, 7.85, 4.85, 1.63, color=SO[2], pattern="soil", colors=SO,
               seed=7, raw=True)
    c.line3d(1.15, 4.85, 1.66, 7.85, 4.85, 1.66, shade(W[1], 0.9), raw=True)
    c.line3d(1.15, 4.85, 2.0, 7.85, 4.85, 2.0, shade(W[3], 0.95), raw=True)
    c.line3d(1.15, 4.85, 1.7, 1.15, 1.55, 1.7, shade(W[1], 0.9), raw=True)
    # rows of leafy seedlings
    sprouts = []
    for iy, wy in enumerate((2.0, 3.2, 4.35)):
        for ix, wx in enumerate((2.1, 3.85, 5.6, 7.0)):
            sprouts.append((wx, wy, (ix + iy) % 3, ix * 5 + iy * 11))
    for wx, wy, st, sd in sorted(sprouts, key=lambda s: s[0] + s[1]):
        px, py = c._cont(wx, wy, 1.68)
        px, py = int(round(px)), int(round(py))
        c.put(px, py, FO[2]); c.put(px, py - 1, FO[3]); c.put(px, py - 2, FL[3])
        c.put(px - 1, py - 2, FL[4]); c.put(px - 2, py - 3, FL[3] if st else FL[4])
        c.put(px + 1, py - 2, FL[3]); c.put(px + 2, py - 3, FL[4] if st != 1 else FL[3])
        if st == 2:
            c.put(px, py - 3, FL[4]); c.put(px + 1, py - 4, FL[3])
        elif st == 1:
            c.put(px - 1, py - 1, FO[3]); c.put(px + 2, py - 2, FL[4])
        # tiny damp soil mound
        c.put(px, py + 1, shade(SO[1], 0.9))
    # plant label stuck in the corner
    c.line3d(7.2, 4.55, 1.65, 7.2, 4.55, 3.1, WP[3], raw=True)
    lx, ly = c._cont(7.2, 4.55, 3.1)
    lx, ly = int(round(lx)), int(round(ly))
    c.put(lx - 1, ly, AC["cream"]); c.put(lx - 1, ly - 1, AC["cream"])
    c.put(lx, ly, AC["red_light"])
    c.cast_shadow_box(0.6, 0.9, 8.4, 5.4, 0, 3.6)


def draw_prop_watering_cans(c: IsoCanvas):
    """Two metal watering cans with roses, handles and sparkling water drops."""
    ME, WP, AC = PALETTE["metal"], PALETTE["wood_pale"], PALETTE["accent"]
    TEAL = tuple(shade(AC["glass"], f) for f in (0.55, 0.78, 1.0, 1.18, 1.42))
    c.fit(0, 0, 11.2, 8.4, bottom=55)

    def thick(a, b, col):
        c.line3d(*a, *b, col, raw=True)
        c.line3d(a[0], a[1], a[2] - 0.5, b[0], b[1], b[2] - 0.5, shade(col, 0.72), raw=True)

    def arc_handle(tx, ty, half_w, height, light, dark):
        for dx in range(-half_w, half_w + 1):
            t = dx / max(1.0, float(half_w))
            hh_ = int(round(height * math.sqrt(max(0.0, 1.0 - t * t))))
            yy = int(round(ty - hh_))
            c.put(tx + dx, yy, light if dx <= 0 else dark)
            c.put(tx + dx, yy + 1, dark if dx <= 0 else shade(dark, 0.84))

    def rose(px, py):
        for ox, oy, col in ((-2, -1, ME[3]), (-1, -1, ME[4]), (0, -1, ME[4]), (1, -1, ME[3]),
                            (2, -1, ME[2]), (-3, 0, ME[3]), (-2, 0, ME[2]), (-1, 0, ME[0]),
                            (0, 0, ME[3]), (1, 0, ME[0]), (2, 0, ME[2]), (3, 0, ME[1]),
                            (-2, 1, ME[1]), (-1, 1, ME[2]), (0, 1, ME[1]), (1, 1, ME[0]),
                            (2, 1, ME[0])):
            c.put(px + ox, py + oy, col)

    # large galvanised can on the left
    cx, cy, r = 4.5, 3.6, 2.25
    iso_cylinder(c, cx, cy, r, 0.0, 3.8, color=ME[2], colors=ME, pattern=None, top_pattern=None)
    iso_cylinder_band(c, cx, cy, r, 0.35, ME[1], thickness=0.32)
    iso_cylinder_band(c, cx, cy, r, 3.55, ME[3], thickness=0.3)
    iso_cylinder_band(c, cx, cy, r, 2.0, shade(ME[1], 1.05), thickness=0.22)
    iso_top_disc(c, cx, cy, 1.92, 3.86, color=ME[0])
    iso_top_disc(c, cx, cy, 1.38, 3.9, color=AC["water"])
    tx, ty = c._cont(cx, cy, 3.92)
    tx, ty = int(round(tx)), int(round(ty))
    c.put(tx - 2, ty, AC["water_light"]); c.put(tx - 1, ty - 1, AC["water_light"])
    arc_handle(tx, ty, int(round(r * c.zoom * 0.85)), 6.5, ME[4], ME[2])
    # long spout sweeping forward-left with a rose
    thick((2.7, 4.45, 0.8), (-0.7, 5.1, 3.45), ME[3])
    c.line3d(2.7, 4.45, 0.78, -0.7, 5.1, 3.43, ME[1], raw=True)
    rx, ry = c._cont(-0.75, 5.1, 3.5)
    rose(int(round(rx)), int(round(ry)))
    # side loop handle on the right
    thick((6.3, 3.0, 2.9), (7.9, 2.5, 2.6), ME[3])
    thick((7.9, 2.5, 2.6), (7.9, 2.5, 1.15), ME[2])
    thick((7.9, 2.5, 1.15), (6.25, 3.0, 0.95), ME[1])
    # painted teal can on the right, spout pointing right
    cx2, cy2, r2 = 7.7, 6.1, 1.65
    iso_cylinder(c, cx2, cy2, r2, 0.0, 2.9, color=TEAL[2], colors=TEAL, pattern=None, top_pattern=None)
    iso_cylinder_band(c, cx2, cy2, r2, 0.3, ME[1], thickness=0.3)
    iso_cylinder_band(c, cx2, cy2, r2, 2.68, ME[3], thickness=0.28)
    iso_top_disc(c, cx2, cy2, 1.38, 2.95, color=AC["glass_dark"])
    iso_top_disc(c, cx2, cy2, 0.98, 2.99, color=AC["water"])
    tx2, ty2 = c._cont(cx2, cy2, 3.0)
    tx2, ty2 = int(round(tx2)), int(round(ty2))
    c.put(tx2 - 1, ty2, AC["water_light"])
    arc_handle(tx2, ty2, int(round(r2 * c.zoom * 0.85)), 4.6, ME[4], ME[2])
    thick((8.7, 6.35, 0.65), (10.55, 6.75, 2.4), ME[3])
    c.line3d(8.7, 6.35, 0.63, 10.55, 6.75, 2.38, ME[1], raw=True)
    rx2, ry2 = c._cont(10.6, 6.76, 2.45)
    rose(int(round(rx2)), int(round(ry2)))
    # sparkling droplets falling from both roses
    for (rx_, ry_), ground_px, steps, drift in (((rx, ry), -1.15, 4, -0.35), ((rx2, ry2), 0.45, 3, 0.3)):
        _, gy = c._cont(ground_px, 5.1 if ground_px < 0 else 6.9, 0.05)
        for k in range(1, steps + 1):
            t = k / (steps + 0.35)
            px = int(round(rx_ + 2.0 + drift * k))
            py = int(round((ry_ + 3.0) + (gy - (ry_ + 3.0)) * t))
            c.put(px, py, AC["water_light"] if k % 2 == 0 else AC["water"])
            if k == steps:
                c.put(px, py - 1, AC["white"])
    for wx, wy in ((-1.4, 5.6), (11.2, 7.3)):
        px, py = c._cont(wx, wy, 0.02)
        px, py = int(round(px)), int(round(py))
        for ox, col in ((-2, AC["water"]), (-1, AC["water_light"]), (0, AC["water_light"]),
                        (1, AC["water"]), (2, AC["water"])):
            c.put(px + ox, py, col)
    c.cast_shadow_box(1.8, 1.0, 7.2, 6.4, 0, 3.8)
    c.cast_shadow_box(5.8, 4.1, 9.7, 8.1, 0, 3.0)


def draw_prop_vine_trellis(c: IsoCanvas):
    """Rustic timber trellis draped with leafy grape vines and purple bunches."""
    W, WP, FO, FL, AC = (PALETTE[k] for k in ("wood", "wood_pale", "foliage", "foliage_light", "accent"))
    PUR = (shade(AC["purple"], 0.55), shade(AC["purple"], 0.78), AC["purple"],
           AC["purple_light"], shade(AC["purple_light"], 1.12))
    c.fit(0, 0, 9.4, 4.6, bottom=53)
    # end posts with little caps
    for px_ in (0.8, 7.95):
        c.box(px_, 2.05, 0.0, px_ + 0.85, 2.9, 7.6, color=W[2], pattern="planks_v", colors=W,
              seed=int(px_ * 5), opts={"width": 1.0, "knots": False}, edge=True)
        c.box(px_ - 0.05, 2.0, 7.6, px_ + 0.9, 2.95, 8.0, color=W[3], pattern="planks_h",
              colors=W, seed=9, opts={"width": 0.8, "knots": False}, edge=True)
    # lattice slats
    for xx in (2.5, 4.1, 5.7, 7.3):
        c.line3d(xx, 2.82, 0.8, xx, 2.82, 7.1, WP[4], raw=True)
        c.line3d(xx + 0.32, 2.82, 0.8, xx + 0.32, 2.82, 7.1, shade(WP[1], 0.95), raw=True)
    for z in (1.55, 3.1, 4.65, 6.2):
        c.line3d(1.65, 2.86, z, 8.0, 2.86, z, WP[4], raw=True)
        c.line3d(1.65, 2.86, z - 0.42, 8.0, 2.86, z - 0.42, shade(WP[1], 0.95), raw=True)
    # climbing stems
    stems = (
        ((1.25, 2.7, 0.2), (2.0, 2.7, 1.8)), ((2.0, 2.7, 1.8), (1.6, 2.7, 3.3)),
        ((1.6, 2.7, 3.3), (2.9, 2.7, 4.2)), ((2.9, 2.7, 4.2), (2.5, 2.7, 5.7)),
        ((2.5, 2.7, 5.7), (3.5, 2.7, 6.9)), ((3.5, 2.7, 6.9), (4.6, 2.7, 7.3)),
        ((8.55, 2.7, 0.3), (7.5, 2.7, 2.0)), ((7.5, 2.7, 2.0), (8.1, 2.7, 3.5)),
        ((8.1, 2.7, 3.5), (6.5, 2.7, 4.6)), ((6.5, 2.7, 4.6), (6.9, 2.7, 6.0)),
        ((6.9, 2.7, 6.0), (5.7, 2.7, 7.15)), ((4.6, 2.7, 7.3), (5.7, 2.7, 7.15)),
        ((3.5, 2.7, 6.9), (4.9, 2.7, 5.9)), ((4.9, 2.7, 5.9), (6.5, 2.7, 4.6)),
    )
    for a, b in stems:
        c.line3d(*a, *b, FO[2], raw=True)
        c.line3d(a[0], a[1] + 0.15, a[2] + 0.2, b[0], b[1] + 0.15, b[2] + 0.2, FO[3], raw=True)

    def leaf(wx, wy, wz, facing=1):
        px, py = c._cont(wx, wy, wz)
        px, py = int(round(px)), int(round(py))
        f = facing
        for ox, oy, col in ((0, 0, FO[2]), (f, 0, FO[3]), (2 * f, -1, FL[4]),
                            (2 * f, 0, FL[3]), (3 * f, -1, FO[4]), (f, -1, FO[3]),
                            (2 * f, 1, FO[2]), (f, 1, FO[1])):
            c.put(px + ox, py + oy, col)

    leaves = ((1.7, 2.65, 2.3, -1), (2.4, 2.65, 3.9, 1), (1.9, 2.65, 5.1, -1),
              (3.0, 2.65, 6.4, 1), (4.3, 2.65, 7.5, 1), (5.2, 2.65, 7.1, -1),
              (6.3, 2.65, 6.4, 1), (7.3, 2.65, 4.8, -1), (8.2, 2.65, 3.4, 1),
              (7.8, 2.65, 1.9, -1), (4.6, 2.65, 5.2, 1), (5.9, 2.65, 5.7, -1),
              (3.2, 2.65, 2.7, 1), (6.8, 2.65, 2.8, -1))
    for wx, wy, wz, f in leaves:
        leaf(wx, wy, wz, f)

    def grape_cluster(wx, wy, wz):
        px, py = c._cont(wx, wy, wz)
        px, py = int(round(px)), int(round(py))
        # short stem above the bunch
        c.put(px, py - 2, FO[2]); c.put(px, py - 1, FO[3])
        centers = ((0, -1, 0), (-2, 0, 1), (1, 0, 0), (3, 0, 1), (-1, 2, 1),
                   (2, 2, 0), (0, 4, 1), (1, 6, 0))
        for ox, oy, tone in centers:
            for gx, gy in ((-1, 0), (0, -1), (0, 0), (1, 0), (0, 1)):
                if gy == 0 and gx == 0:
                    col = PUR[3] if tone == 0 else PUR[2]
                elif gy == -1 or gx == -1:
                    col = PUR[4] if tone == 0 else PUR[3]
                else:
                    col = PUR[2] if tone == 0 else PUR[1]
                c.put(px + ox + gx, py + oy + gy, col)

    for wx, wy, wz in ((2.6, 2.55, 4.7), (5.1, 2.55, 5.3), (7.4, 2.55, 3.8),
                       (4.3, 2.55, 2.4), (6.4, 2.55, 1.9)):
        grape_cluster(wx, wy, wz)
    c.cast_shadow_box(0.6, 1.8, 9.0, 3.1, 0, 7.2)


def draw_prop_weathervane(c: IsoCanvas):
    """Timber post on a stone plinth with an iron rooster weathervane."""
    ST, W, ME, FO, AC = (PALETTE[k] for k in ("stone", "wood", "metal", "foliage", "accent"))
    c.fit(0, 0, 6.2, 6.2, bottom=55)
    # stone plinth with grass tufts at the corners
    c.box(1.7, 1.7, 0.0, 4.3, 4.3, 1.15, color=ST[2], pattern="stone", colors=ST, seed=2,
          opts={"row_h": 0.95, "col_w": 2.2}, edge=True)
    for wx, wy in ((1.25, 4.35), (4.55, 1.55), (3.9, 4.6)):
        px, py = c._cont(wx, wy, 0.15)
        px, py = int(round(px)), int(round(py))
        for ox, oy, col in ((0, 0, FO[1]), (-1, -1, FO[3]), (0, -2, FO[4]), (1, -1, FO[2])):
            c.put(px + ox, py + oy, col)
    # tall timber post with a moulded cap
    c.box(2.55, 2.55, 1.15, 3.45, 3.45, 10.9, color=W[2], pattern="planks_v", colors=W,
          seed=4, opts={"width": 1.0, "knots": False}, edge=True)
    c.line3d(2.6, 3.46, 6.3, 3.4, 3.46, 6.3, shade(W[1], 0.92), raw=True)
    c.line3d(3.46, 2.6, 6.75, 3.46, 3.4, 6.75, shade(W[0], 0.9), raw=True)
    c.box(2.3, 2.3, 10.85, 3.7, 3.7, 11.4, color=W[3], pattern="planks_h", colors=W,
          seed=6, opts={"width": 0.85, "knots": False}, edge=True)
    iso_cylinder(c, 3.0, 3.0, 0.48, 11.4, 12.0, color=ME[2], colors=ME, top_pattern=None)
    # compass cross bars with bright finial knobs
    c.line3d(1.1, 3.0, 12.15, 4.9, 3.0, 12.15, ME[2], raw=True)
    c.line3d(3.0, 1.1, 12.15, 3.0, 4.9, 12.15, ME[1], raw=True)
    for wx, wy in ((1.1, 3.0), (4.9, 3.0), (3.0, 1.1), (3.0, 4.9)):
        px, py = c._cont(wx, wy, 12.15)
        px, py = int(round(px)), int(round(py))
        c.put(px, py, ME[4]); c.put(px, py + 1, ME[1]); c.put(px - 1, py, ME[3])
    # long arrow above the compass
    c.line3d(0.2, 3.0, 13.45, 5.6, 3.0, 13.45, ME[2], raw=True)
    c.line3d(0.2, 3.0, 13.0, 5.6, 3.0, 13.0, ME[1], raw=True)
    c.line3d(5.6, 3.0, 13.45, 4.35, 3.0, 14.1, ME[3], raw=True)
    c.line3d(5.6, 3.0, 13.0, 4.35, 3.0, 12.4, ME[2], raw=True)
    c.line3d(0.2, 3.0, 13.45, 1.3, 3.0, 14.05, ME[3], raw=True)
    c.line3d(0.2, 3.0, 13.0, 1.3, 3.0, 12.4, ME[2], raw=True)
    # iron rooster silhouette perched on the arrow
    rcx, rcy = c._cont(2.85, 3.0, 14.75)
    cx, cy = int(round(rcx)), int(round(rcy))
    D, M_, L_ = ME[1], ME[2], ME[3]
    rooster = (
        # tail plumes sweeping up and back
        (5, -3, D), (6, -4, L_), (7, -5, L_), (8, -5, D), (7, -4, L_), (8, -4, M_),
        (9, -4, D), (6, -3, L_), (7, -3, L_), (8, -3, M_), (5, -2, D), (6, -2, L_),
        (7, -2, M_), (4, -1, D), (5, -1, L_), (6, -1, M_),
        # plump body
        (0, -2, D), (1, -2, L_), (2, -2, L_), (3, -2, L_), (4, -2, M_),
        (-1, -1, D), (0, -1, L_), (1, -1, M_), (2, -1, L_), (3, -1, M_), (4, -1, D),
        (-1, 0, D), (0, 0, L_), (1, 0, D), (2, 0, M_), (3, 0, D), (4, 0, M_),
        (0, 1, D), (1, 1, M_), (2, 1, D), (3, 1, D),
        # neck and head
        (-2, -1, D), (-3, -1, L_), (-4, -1, D), (-3, 0, M_),
        (-4, -2, D), (-5, -2, L_), (-6, -2, D),
        # comb and wattle
        (-4, -3, D), (-3, -4, D), (-2, -3, D), (-4, 0, D),
        # legs standing on the arrow
        (0, 2, D), (0, 3, D), (-1, 3, D), (2, 2, D), (2, 3, D), (3, 3, D),
    )
    for dx, dy, tone in rooster:
        c.put(cx + dx, cy + dy, tone)
    # tiny sun glint on the bird's back
    c.put(cx + 1, cy - 2, ME[4])
    c.cast_shadow_box(1.4, 1.4, 4.6, 4.6, 0, 11.6)


def draw_prop_farm_sign(c: IsoCanvas):
    """Sturdy signpost with a heart-and-pumpkin painted board and a smaller plank."""
    W, WP, ST, FO, FL, AC, ME = (PALETTE[k] for k in ("wood", "wood_pale", "stone", "foliage",
                                                      "foliage_light", "accent", "metal"))
    c.fit(0, 0, 8.6, 7.2, bottom=55)
    # rocks and grass at the base
    c.box(2.3, 4.35, 0.0, 3.05, 5.05, 0.65, color=ST[2], pattern="stone", colors=ST, seed=3,
          opts={"row_h": 0.9, "col_w": 1.8})
    c.box(4.85, 3.55, 0.0, 5.45, 4.15, 0.52, color=ST[1], pattern="stone", colors=ST, seed=5,
          opts={"row_h": 0.9, "col_w": 1.8})
    for wx, wy in ((2.2, 4.2), (3.6, 5.2), (5.25, 3.35)):
        px, py = c._cont(wx, wy, 0.12)
        px, py = int(round(px)), int(round(py))
        for ox, oy, col in ((0, 0, FO[1]), (-1, -1, FO[3]), (0, -2, FO[4]), (1, -1, FO[2])):
            c.put(px + ox, py + oy, col)
    # main post
    c.box(3.75, 3.3, 0.0, 4.65, 4.2, 9.3, color=W[2], pattern="planks_v", colors=W, seed=6,
          opts={"width": 1.05, "knots": False}, edge=True)
    c.box(3.65, 3.2, 9.3, 4.75, 4.3, 9.75, color=W[3], pattern="planks_h", colors=W, seed=8,
          opts={"width": 0.8, "knots": False}, edge=True)
    # main painted board
    bx0, bx1, bz0, bz1 = -0.2, 8.6, 5.3, 9.1
    c.box(bx0, 3.95, bz0, bx1, 4.45, bz1, color=WP[2], pattern="planks_h", colors=WP,
          seed=11, opts={"width": 1.15, "knots": False}, edge=True)
    # darker frame rails top and bottom
    c.line3d(bx0, 4.47, bz1, bx1, 4.47, bz1, shade(W[1], 0.9), raw=True)
    c.line3d(bx0, 4.47, bz0, bx1, 4.47, bz0, shade(W[1], 0.85), raw=True)
    # painted heart on the left side of the board (u = x - bx0, v = z - bz0)
    heart = (
        ".##.##.",
        "#######",
        "#######",
        ".#####.",
        "..###..",
        "...#...",
    )

    def heart_clip(u, v):
        ci = int((u - 0.7) / 0.5)
        ri = int((v - 0.7) / 0.5)
        if 0 <= ci < 7 and 0 <= ri < 6:
            return heart[5 - ri][ci] == "#"
        return False

    c.fill_left(bx0, 3.95, bx1, 4.47, bz0, bz1, color=AC["cream"], raw=True, clip=heart_clip)
    c.fill_left(bx0, 3.95, bx1, 4.47, bz0, bz1, color=shade(AC["pink_light"], 0.95), raw=True,
                clip=lambda u, v: heart_clip(u, v) and u > 2.7)
    # tiny painted pumpkin on the right side
    pumpkin = (
        "...g...",
        "..gg...",
        ".xxxxx.",
        "xxxxxxx",
        "xxxxxxx",
        ".xxxxx.",
    )

    def pumpkin_clip(u, v):
        ci = int((u - 5.35) / 0.5)
        ri = int((v - 0.85) / 0.5)
        if 0 <= ci < 7 and 0 <= ri < 6:
            ch = pumpkin[5 - ri][ci]
            if ch == "x":
                return True
            if ch == "g":
                return True
        return False

    c.fill_left(bx0, 3.95, bx1, 4.47, bz0, bz1, color=AC["orange"], raw=True, clip=pumpkin_clip)
    c.fill_left(bx0, 3.95, bx1, 4.47, bz0, bz1, color=AC["orange_light"], raw=True,
                clip=lambda u, v: pumpkin_clip(u, v) and u < 6.6 and 2.5 < v < 3.6)
    c.fill_left(bx0, 3.95, bx1, 4.47, bz0, bz1, color=FO[3], raw=True,
                clip=lambda u, v: pumpkin_clip(u, v) and 1.55 < v < 1.95 and 5.7 < u < 6.2)
    # nails at the corners of the board
    for nx, nz in ((0.3, 8.55), (8.15, 5.65)):
        px, py = c._cont(nx, 4.47, nz)
        c.put(int(round(px)), int(round(py)), ME[2])
    # small lower hanging plank with dashes of lettering
    c.box(4.3, 4.0, 3.45, 8.5, 4.45, 4.45, color=W[2], pattern="planks_h", colors=W, seed=13,
          opts={"width": 0.95, "knots": False}, edge=True)
    for k in range(3):
        c.line3d(5.0 + k * 1.05, 4.47, 3.95, 5.75 + k * 1.05, 4.47, 3.95, AC["cream"], raw=True)
    px, py = c._cont(4.55, 4.47, 4.25)
    c.put(int(round(px)), int(round(py)), ME[2])
    px, py = c._cont(8.25, 4.47, 3.65)
    c.put(int(round(px)), int(round(py)), ME[2])
    c.cast_shadow_box(1.6, 1.8, 6.6, 5.0, 0, 9.4)


def draw_prop_sheep_hurdles(c: IsoCanvas):
    """Three woven wattle hurdles arranged as a little sheep pen corner."""
    W, WP, TH, HA, AC, FO = (PALETTE[k] for k in ("wood", "wood_pale", "thatch", "hay", "accent", "foliage"))
    c.fit(0, 0, 8.4, 7.2, bottom=54)

    def post(px_, py_, h=3.5, col=W[2], ws=3):
        c.box(px_, py_, 0.0, px_ + 0.5, py_ + 0.5, h, color=col, pattern="planks_v", colors=W,
              seed=ws, opts={"width": 0.9, "knots": False}, edge=True)

    def panel_x(x0, x1, y, z0, z1, ramp, seed):
        # slanted face at plane y, posts at both ends and a middle stake
        post(x0 - 0.25, y - 0.25, z1 + 0.55, W[2], seed)
        post(x1 - 0.25, y - 0.25, z1 + 0.55, W[3], seed + 1)
        c.fill_left(x0, 0.0, x1, y, z0, z1, color=ramp[2], pattern="weave", colors=ramp,
                    seed=seed, opts={"row_h": 0.68, "col_w": 1.2})
        c.line3d(x0, y + 0.02, z1, x1, y + 0.02, z1, ramp[4], raw=True)
        c.line3d(x0, y + 0.02, z1 - 0.35, x1, y + 0.02, z1 - 0.35, shade(ramp[1], 0.9), raw=True)
        c.line3d(x0, y + 0.02, z0, x1, y + 0.02, z0, ramp[0], raw=True)

    def panel_y(x, y0, y1, z0, z1, ramp, seed):
        post(x - 0.25, y0 - 0.25, z1 + 0.55, W[2], seed)
        post(x - 0.25, y1 - 0.25, z1 + 0.55, W[3], seed + 1)
        c.fill_right(x, 0.0, x, y1, z0, z1, color=ramp[2], pattern="weave", colors=ramp,
                     seed=seed, opts={"row_h": 0.68, "col_w": 1.2})
        c.line3d(x + 0.02, y0, z1, x + 0.02, y1, z1, ramp[4], raw=True)
        c.line3d(x + 0.02, y0, z0, x + 0.02, y1, z0, ramp[0], raw=True)

    # back hurdle along x
    panel_x(1.0, 7.6, 2.0, 0.3, 2.85, WP, 3)
    # side hurdle along y at the right
    panel_y(7.6, 2.0, 5.8, 0.3, 2.85, TH, 7)
    # front-left hurdle completing the fold corner
    panel_x(0.8, 4.6, 6.0, 0.3, 2.7, WP, 11)
    # little woolly tufts caught on the wattle
    for wx, wy, wz in ((2.6, 2.15, 2.15), (5.4, 2.15, 1.2), (7.72, 4.2, 2.3),
                       (2.1, 6.15, 1.5)):
        px, py = c._cont(wx, wy, wz)
        px, py = int(round(px)), int(round(py))
        c.put(px, py, AC["cream"]); c.put(px + 1, py, AC["white"])
        c.put(px, py + 1, shade(AC["cream"], 0.9))
    # grass tufts at the stakes
    for wx, wy in ((2.8, 5.6), (6.4, 4.0), (0.5, 3.2)):
        px, py = c._cont(wx, wy, 0.12)
        px, py = int(round(px)), int(round(py))
        for ox, oy, col in ((0, 0, FO[1]), (-1, -1, FO[3]), (0, -2, FO[4]), (1, -1, FO[2])):
            c.put(px + ox, py + oy, col)
    c.cast_shadow_box(0.6, 1.6, 8.0, 2.8, 0, 3.0)
    c.cast_shadow_box(7.0, 1.6, 8.0, 6.3, 0, 3.0)
    c.cast_shadow_box(0.4, 5.6, 5.0, 6.8, 0, 2.8)


def draw_prop_rabbit_hutch(c: IsoCanvas):
    """Small timber rabbit hutch with wire mesh, hay doorway and a white bunny."""
    W, WV, WP, HA, ME, AC, FO = (PALETTE[k] for k in ("wood", "wood_weathered", "wood_pale",
                                                       "hay", "metal", "accent", "foliage"))
    c.fit(0, 0, 9.2, 7.8, bottom=55)
    # short corner legs
    for lx, ly in ((0.95, 1.55), (7.1, 1.55), (0.95, 4.5), (7.1, 4.5)):
        c.box(lx, ly, 0.0, lx + 0.7, ly + 0.7, 1.0, color=W[1], pattern="planks_v", colors=W,
              seed=int(lx * 3 + ly), opts={"width": 0.85, "knots": False}, edge=True)
    # hutch body
    c.box(0.6, 1.2, 0.9, 8.2, 5.2, 4.6, color=W[2], pattern="planks_h", colors=W, seed=3,
          opts={"width": 1.05, "knots": False}, edge=True)
    # doorway with dark interior and spilling hay on the front-left face (y=5.2)
    c.fill_left(0.95, 1.2, 3.9, 5.2, 1.5, 4.15, color=WP[4], raw=True)
    c.fill_left(1.2, 1.2, 3.65, 5.22, 1.75, 3.9, color=shade(AC["dark"], 0.82), raw=True)
    for wx, wy, wz in ((1.7, 5.24, 1.86), (2.2, 5.24, 1.9), (2.8, 5.24, 1.82), (3.2, 5.24, 1.9),
                       (2.45, 5.24, 2.1)):
        px, py = c._cont(wx, wy, wz)
        c.put(int(round(px)), int(round(py)), HA[3] if wz < 1.9 else HA[4])
    # wire mesh panel on the right half of the front-left face
    c.fill_left(4.4, 1.2, 7.8, 5.2, 1.55, 4.1, color=WP[3], raw=True)
    c.fill_left(4.62, 1.2, 7.58, 5.22, 1.78, 3.88, color=shade(AC["dark"], 0.78), raw=True)
    for mx in (5.35, 6.1, 6.85):
        c.line3d(mx, 5.23, 1.78, mx, 5.23, 3.88, ME[3], raw=True)
        c.line3d(mx + 0.22, 5.23, 1.78, mx + 0.22, 5.23, 3.88, ME[1], raw=True)
    for mz in (2.45, 3.12):
        c.line3d(4.62, 5.23, mz, 7.58, 5.23, mz, ME[2], raw=True)
    # tiny latch on the mesh door
    c.line3d(4.36, 5.23, 3.05, 4.36, 5.23, 3.65, ME[4], raw=True)
    # weathered timber shingle roof
    c.roof_slope(0.6, 1.2, 8.2, 5.2, 4.6, 1.9, color=WV[2], pattern="shingles", colors=WV,
                 seed=31, overhang=0.55, x_overhang=0.55, opts={"row_h": 1.0, "col_w": 1.5},
                 cap_color=WV[4], trim_color=WV[0])
    # hay spilling out of the open doorway
    for wx, wy, col in ((1.5, 5.7, HA[3]), (2.1, 5.95, HA[4]), (2.7, 5.75, HA[3]),
                        (3.1, 6.1, HA[4]), (1.9, 6.3, HA[3]), (2.5, 6.45, HA[4]),
                        (2.2, 6.65, HA[2]), (3.4, 5.9, HA[3])):
        px, py = c._cont(wx, wy, 0.3 if wy > 6.1 else 0.95)
        c.put(int(round(px)), int(round(py)), col)
    # white rabbit sitting by the doorway
    rabbit = (
        "...WW.WW...",
        "...WP.WP...",
        "...WP.WP...",
        "..WWWWWWW..",
        "..WWWWWWWW.",
        "PWDWWWWWWW.",
        "..WWWWWWWW.",
        "...CCWWWWW.",
        "..CCWWWWCC.",
        ".CCCWWWCCC.",
    )
    rx, ry = c._cont(2.15, 6.8, 0.1)
    rx, ry = int(round(rx)) - 5, int(round(ry)) - 9
    for row, line in enumerate(rabbit):
        for col_i, ch in enumerate(line):
            if ch == "W":
                color = AC["white"] if col_i < 7 else AC["cream"]
            elif ch == "C":
                color = AC["cream"]
            elif ch == "P":
                color = AC["pink_light"]
            elif ch == "D":
                color = AC["dark"]
            else:
                continue
            c.put(rx + col_i, ry + row, color)
    # pink inner ear touch and eye glint
    c.put(rx + 3, ry + 1, AC["pink"])
    c.put(rx + 1, ry + 5, AC["white"])
    # grass tufts around the feet
    for wx, wy in ((0.4, 4.7), (8.35, 2.3), (5.4, 7.0)):
        px, py = c._cont(wx, wy, 0.12)
        px, py = int(round(px)), int(round(py))
        for ox, oy, col in ((0, 0, FO[1]), (-1, -1, FO[3]), (0, -2, FO[4]), (1, -1, FO[2])):
            c.put(px + ox, py + oy, col)
    c.cast_shadow_box(0.3, 0.9, 8.5, 5.4, 0, 4.8)
    c.cast_shadow_box(1.1, 5.5, 3.6, 7.4, 0, 1.6)


PROP_DRAWERS: dict[str, Callable[[IsoCanvas], None]] = {
    "round_bale": draw_prop_round_bale,
    "bale_stack": draw_prop_bale_stack,
    "haystack": draw_prop_haystack,
    "stooks": draw_prop_stooks,
    "corn_shocks": draw_prop_corn_shocks,
    "hay_wagon": draw_prop_hay_wagon,
    "milk_churns": draw_prop_milk_churns,
    "milking_stool": draw_prop_milking_stool,
    "butter_churn": draw_prop_butter_churn,
    "cider_press": draw_prop_cider_press,
    "pumpkin_pile": draw_prop_pumpkin_pile,
    "apple_crates": draw_prop_apple_crates,
    "seed_sacks": draw_prop_seed_sacks,
    "feed_trough": draw_prop_feed_trough,
    "hay_rack": draw_prop_hay_rack,
    "chicken_feeder": draw_prop_chicken_feeder,
    "egg_baskets": draw_prop_egg_baskets,
    "cold_frame": draw_prop_cold_frame,
    "watering_cans": draw_prop_watering_cans,
    "vine_trellis": draw_prop_vine_trellis,
    "weathervane": draw_prop_weathervane,
    "farm_sign": draw_prop_farm_sign,
    "sheep_hurdles": draw_prop_sheep_hurdles,
    "rabbit_hutch": draw_prop_rabbit_hutch,
    "compost_heap": draw_prop_compost_heap,
    "water_butt": draw_prop_water_butt,
    "hand_pump": draw_prop_hand_pump,
    "tool_rack": draw_prop_tool_rack,
    "plough": draw_prop_plough,
    "harrow": draw_prop_harrow,
}
PROP_LABELS = {name: name.replace("_", " ").upper() for name in PROP_DRAWERS}


def render_prop(name: str, size=(128, 128)) -> Image.Image:
    c = IsoCanvas(128, 128, origin=(32, 54), zoom=2)
    PROP_DRAWERS[name](c)
    return finish_canvas(c, size=size)


# ---------------------------------------------------------------------------
# Isometric terrain tileset
#   * 16x16 design-unit footprint -> 32x16 logical / 64x32 px at zoom=2
#   * every tile is a 64x96 RGBA canvas; the top vertex of the base diamond
#     sits at pixel (32, 40) (design origin 16, 20) so all flat tiles,
#     transitions, cliffs, bridges, stairs and fences share one anchor.
# ---------------------------------------------------------------------------

T_TILE = 16
T_ZOOM = 2
T_W, T_H = 64, 96
T_ANCHOR = (32, 40)
T_ORIGIN = (16, 20)

T_GRASS = PALETTE["grass"]
T_HEDGE = PALETTE["hedge"]
T_EARTH = PALETTE["earth"]
T_SOIL_DRY = PALETTE["soil_dry"]
T_SOIL_WET = PALETTE["soil_wet"]
T_SAND = PALETTE["sand"]
T_PATH = PALETTE["path_dirt"]
T_GRAVEL = PALETTE["gravel"]
T_COBBLE = PALETTE["cobble"]
T_FLAG = PALETTE["flagstone"]
T_WATER_DEEP = PALETTE["water_deep"]
T_WATER_SHALLOW = PALETTE["water_shallow"]
T_FOAM = PALETTE["foam"]
T_WOOD = PALETTE["wood"]
T_WOOD_PALE = PALETTE["wood_pale"]
T_WOOD_WEATHERED = PALETTE["wood_weathered"]
T_STONE = PALETTE["stone"]
T_ACCENT = PALETTE["accent"]

# Blob-47 bit order (standard clockwise)
BLOB_N, BLOB_NE, BLOB_E, BLOB_SE = 1, 2, 4, 8
BLOB_S, BLOB_SW, BLOB_W, BLOB_NW = 16, 32, 64, 128
BLOB_BITS = (
    ("N", BLOB_N), ("NE", BLOB_NE), ("E", BLOB_E), ("SE", BLOB_SE),
    ("S", BLOB_S), ("SW", BLOB_SW), ("W", BLOB_W), ("NW", BLOB_NW),
)
# Fence 4-bit cardinal order: N=-y, E=+x, S=+y, W=-x
FENCE_N, FENCE_E, FENCE_S, FENCE_W = 1, 2, 4, 8


def terrain_canvas() -> IsoCanvas:
    return IsoCanvas(T_W, T_H, origin=T_ORIGIN, zoom=T_ZOOM)


def _thash(ix: int, iy: int, seed: int = 0, salt: int = 0) -> float:
    return _hash(int(ix), int(iy), int(seed), int(salt))


def _cell_hash(x: float, y: float, nx: int, ny: int, seed: int = 0, salt: int = 0) -> float:
    ix = int(math.floor(x * nx / 16.0)) % nx
    iy = int(math.floor(y * ny / 16.0)) % ny
    return _thash(ix, iy, seed, salt)


def _periodic_hash(x: float, y: float, cells: int, seed: int = 0, salt: int = 0) -> float:
    return _cell_hash(x, y, cells, cells, seed, salt)


def _periodic_noise(x: float, y: float, cell: float, seed: int = 0) -> float:
    n = max(1, int(round(16.0 / cell)))
    fx = x / (16.0 / n)
    fy = y / (16.0 / n)
    ix, iy = math.floor(fx), math.floor(fy)
    tx, ty = fx - ix, fy - iy
    tx = tx * tx * (3.0 - 2.0 * tx)
    ty = ty * ty * (3.0 - 2.0 * ty)

    def h(i, j):
        return _thash(i % n, j % n, seed, 91)

    a, b = h(ix, iy), h(ix + 1, iy)
    c2, d = h(ix, iy + 1), h(ix + 1, iy + 1)
    return (a * (1.0 - tx) + b * tx) * (1.0 - ty) + (c2 * (1.0 - tx) + d * tx) * ty


def _world_on_plane(px: int, py: int, z: float = 0.0) -> tuple[float, float]:
    """Inverse 2:1 projection for a pixel centre on horizontal plane z."""
    sxr = (px + 0.5) / T_ZOOM - T_ORIGIN[0]
    syr = (py + 0.5) / T_ZOOM - T_ORIGIN[1]
    y = syr - sxr * 0.5 + z
    return sxr + y, y


def _in_base_domain(x: float, y: float) -> bool:
    return 0.0 <= x < float(T_TILE) and 0.0 <= y < float(T_TILE)


def _build_base_coords():
    out = []
    for py in range(T_H):
        for px in range(T_W):
            x, y = _world_on_plane(px, py, 0.0)
            if _in_base_domain(x, y):
                out.append((px, py, x, y))
    return tuple(out)


_BASE_COORDS: tuple[tuple[int, int, float, float], ...] | None = None


def _base_coords():
    global _BASE_COORDS
    if _BASE_COORDS is None:
        _BASE_COORDS = _build_base_coords()
    return _BASE_COORDS


def _terrain_tex_grass(x, y, seed=0, frame=0):
    n1 = _periodic_noise(x, y, 4.0, seed + 1)
    n2 = _periodic_noise(x, y, 2.0, seed + 2)
    h = _periodic_hash(x, y, 26, seed, 3)
    t = 0.55 * n1 + 0.45 * n2
    if h > 0.965:
        idx = 4
    elif h > 0.82:
        idx = 3
    elif h > 0.34:
        idx = 2
    elif h > 0.10:
        idx = 1
    else:
        idx = 0
    if t > 0.62 and idx < 3:
        idx += 1
    elif t < 0.36 and idx > 1:
        idx -= 1
    col = T_GRASS[idx]
    if h > 0.986:
        col = shade(T_GRASS[4], 1.05)
    return col


def _terrain_tex_sand(x, y, seed=0, frame=0):
    ripple = math.sin(2.0 * math.pi * (2.0 * x + y) / 16.0 + _periodic_noise(x, y, 8.0, seed + 4) * 3.0)
    h = _periodic_hash(x, y, 28, seed, 5)
    n = _periodic_noise(x, y, 4.0, seed + 2)
    t = 0.5 + 0.26 * ripple + 0.24 * (n - 0.5)
    if h > 0.965:
        return T_SAND[4]
    if t > 0.63:
        idx = 3
    elif t > 0.37:
        idx = 2
    elif t > 0.20:
        idx = 1
    else:
        idx = 0
    return T_SAND[idx]


def _terrain_tex_soil(x, y, wet=False, furrowed=True, fallow=False, seed=0, frame=0):
    ramp = T_SOIL_WET if wet else T_SOIL_DRY
    if furrowed:
        period = 16.0 / 5.0
        ph = (x / period) % 1.0
        if ph < 0.15 or ph > 0.85:
            idx = 0
        elif ph < 0.29 or ph > 0.71:
            idx = 1
        elif ph < 0.42 or ph > 0.58:
            idx = 2
        else:
            idx = 3 if not wet else 2
        n = _periodic_noise(x, y, 2.0, seed + 3)
        if n > 0.76 and idx < 3:
            idx += 1
        elif n < 0.24 and idx > 0:
            idx -= 1
        if wet:
            h = _periodic_hash(x, y, 28, seed, 7)
            if idx >= 2 and h > 0.93:
                return shade(ramp[4], 0.94)
    else:
        n = _periodic_noise(x, y, 2.0, seed + 3)
        h = _periodic_hash(x, y, 22, seed, 9)
        if h > 0.93:
            idx = 4 if not wet else 3
        elif n > 0.62:
            idx = 3
        elif n > 0.35:
            idx = 2
        elif n > 0.14:
            idx = 1
        else:
            idx = 0
        if wet and h > 0.985:
            idx = 4
        if h < 0.06:
            idx = max(0, idx - 2)
    col = ramp[idx]
    if fallow:
        wh = _periodic_hash(x, y, 12, seed + 11, 13)
        w2 = _periodic_hash(x, y, 12, seed + 11, 17)
        if wh > 0.84 and w2 > 0.42:
            return T_GRASS[3] if w2 > 0.62 else T_GRASS[2]
        if wh < 0.08 and w2 > 0.5:
            return T_GRASS[4]
    return col


def _terrain_tex_path_dirt(x, y, seed=0, frame=0):
    n = _periodic_noise(x, y, 4.0, seed + 1)
    h = _periodic_hash(x, y, 24, seed, 3)
    if h > 0.94:
        return T_PATH[4]
    if n > 0.62:
        idx = 3
    elif n > 0.34:
        idx = 2
    elif n > 0.16:
        idx = 1
    else:
        idx = 0
    if h < 0.06:
        idx = max(0, idx - 1)
    return T_PATH[idx]


def _terrain_tex_gravel(x, y, seed=0, frame=0):
    cells = 10
    cw = 16.0 / cells
    row = math.floor(y / cw)
    off = (row & 1) * cw * 0.5
    col = math.floor((x + off) / cw)
    fx = (x + off) / cw - col
    fy = y / cw - row
    rnd = _thash(int(col) % cells, int(row) % cells, seed, 5)
    dx = (fx - 0.5) / 0.47
    dy = (fy - 0.5) / 0.41
    d = dx * dx + dy * dy
    if d <= 1.0:
        ramp = T_STONE if rnd > 0.72 else T_GRAVEL
        if d < 0.36 and rnd > 0.35:
            return ramp[3]
        if d < 0.70:
            return ramp[2]
        return ramp[1]
    if rnd < 0.15:
        return T_GRAVEL[1]
    return shade(T_GRAVEL[0], 0.88)


def _terrain_tex_cobble(x, y, seed=0, frame=0):
    rows, cols = 8, 6
    ch, cw = 16.0 / rows, 16.0 / cols
    row = int(math.floor(y / ch))
    off = (row & 1) * cw * 0.5
    col = int(math.floor((x + off) / cw))
    fx = (x + off) / cw - col
    fy = y / ch - row
    rnd = _thash(col % cols, row % rows, seed, 7)
    dx = (fx - 0.5) / 0.46
    dy = (fy - 0.5) / 0.40
    d = dx * dx + dy * dy
    if d <= 1.0:
        ramp = T_STONE if rnd > 0.42 else T_COBBLE
        if d < 0.38:
            colr = ramp[3]
        elif d < 0.72:
            colr = ramp[2]
        else:
            colr = ramp[1]
        if rnd > 0.85 and d < 0.55:
            colr = ramp[4]
        return colr
    return shade(T_COBBLE[0], 0.82)


def _terrain_tex_flagstone(x, y, seed=0, frame=0):
    rows, cols = 4, 3
    ch, cw = 4.0, 16.0 / cols
    row = int(math.floor(y / ch))
    off = (row & 1) * cw * 0.45
    col = int(math.floor((x + off) / cw))
    fx = (x + off) / cw - col
    fy = y / ch - row
    if fx < 0.05 or fx > 0.95 or fy < 0.085 or fy > 0.915:
        return shade(T_FLAG[0], 0.83)
    rnd = _thash(col % cols, row % rows, seed, 9)
    ramp = T_STONE if rnd > 0.55 else T_FLAG
    if fx < 0.13 or fy < 0.19:
        return ramp[3]
    if fx > 0.87 or fy > 0.81:
        return ramp[1]
    n = _periodic_noise(x, y, 2.0, seed + 3)
    if n > 0.66:
        return ramp[3]
    if n < 0.32:
        return ramp[1]
    return ramp[2]


def _terrain_tex_wood_deck(x, y, seed=0, frame=0):
    planks = 8
    ph = 16.0 / planks
    pi = int(math.floor(y / ph))
    fy = y / ph - pi
    if fy < 0.11 or fy > 0.89:
        return shade(T_WOOD[0], 0.88)
    jx = _thash(pi, 1, seed, 5) * 16.0
    bx = (x - jx) % 16.0
    if bx < 0.28:
        return shade(T_WOOD[0], 0.84)
    rnd = _thash(pi, 0, seed, 3)
    ramp = T_WOOD_WEATHERED if rnd < 0.28 else T_WOOD
    g = _cell_hash(x, y, 3, 22, seed + pi, 7)
    if g < 0.10:
        col = ramp[1]
    elif g > 0.90:
        col = ramp[3]
    elif g > 0.55:
        col = ramp[3]
    else:
        col = ramp[2]
    if fy < 0.22:
        col = ramp[3] if g > 0.35 else ramp[2]
    elif fy > 0.80:
        col = ramp[1]
    return col


def _terrain_tex_barn_floor(x, y, seed=0, frame=0):
    planks = 8
    ph = 16.0 / planks
    pi = int(math.floor(y / ph))
    fy = y / ph - pi
    if fy < 0.09 or fy > 0.91:
        return shade(T_WOOD[1], 0.78)
    jx = _thash(pi, 2, seed, 5) * 16.0
    bx = (x - jx) % 16.0
    if bx < 0.25:
        return shade(T_WOOD[1], 0.80)
    rnd = _thash(pi, 0, seed + 4, 3)
    use_pale = rnd > 0.35
    ramp = T_WOOD_PALE if use_pale else T_WOOD
    g = _cell_hash(x, y, 2, 24, seed + pi, 7)
    if g < 0.08:
        col = ramp[1]
    elif g > 0.86:
        col = ramp[4] if use_pale else ramp[3]
    elif g > 0.50:
        col = ramp[3]
    else:
        col = ramp[2]
    if fy < 0.20:
        col = ramp[3]
    elif fy > 0.82:
        col = ramp[1]
    # nails near board ends
    if (bx < 0.55 or bx > 15.0) and 0.25 < fy < 0.55:
        col = shade(T_STONE[2], 0.8)
    return col


def _terrain_tex_water(x, y, frame=0, shallow=False, seed=0):
    ramp = T_WATER_SHALLOW if shallow else T_WATER_DEEP
    ph = frame * (2.0 * math.pi / 3.0)
    w1 = math.sin(2.0 * math.pi * (2.0 * x + y) / 16.0 + ph)
    w2 = math.sin(2.0 * math.pi * (3.0 * x - 2.0 * y) / 16.0 + ph * 2.0 + 1.3)
    n = _periodic_noise(x, y, 4.0, seed + 5)
    t = 0.5 + 0.24 * w1 + 0.20 * w2 + 0.22 * (n - 0.5)
    h = _periodic_hash(x, y, 24, seed, 11)
    idx = int(max(0, min(4, round(t * 4.0))))
    col = ramp[idx]
    if w1 > 0.84 and h > 0.52:
        col = ramp[4] if shallow else shade(ramp[4], 1.06)
    elif w1 < -0.86:
        col = ramp[0]
    return col


GROUND_TEXTURES = {
    "grass": _terrain_tex_grass,
    "sand": _terrain_tex_sand,
    "soil_dry_tilled": lambda x, y, seed=0, frame=0: _terrain_tex_soil(x, y, False, False, False, seed, frame),
    "soil_watered_dark": lambda x, y, seed=0, frame=0: _terrain_tex_soil(x, y, True, False, False, seed, frame),
    "soil_dry_furrowed": lambda x, y, seed=0, frame=0: _terrain_tex_soil(x, y, False, True, False, seed, frame),
    "soil_watered_furrowed": lambda x, y, seed=0, frame=0: _terrain_tex_soil(x, y, True, True, False, seed, frame),
    "soil_fallow_weedy": lambda x, y, seed=0, frame=0: _terrain_tex_soil(x, y, False, False, True, seed, frame),
    "path_dirt": _terrain_tex_path_dirt,
    "gravel": _terrain_tex_gravel,
    "cobble": _terrain_tex_cobble,
    "flagstone": _terrain_tex_flagstone,
    "wood_deck": _terrain_tex_wood_deck,
    "barn_floor": _terrain_tex_barn_floor,
}


def _terrain_tex_grass_variant(kind: str, x, y, seed=0, frame=0):
    base = _terrain_tex_grass(x, y, seed, frame)
    if kind == "worn":
        dx, dy = x - 8.2, y - 7.8
        d = math.sqrt(dx * dx + dy * dy * 1.15)
        edge = 5.4 + (_periodic_noise(x, y, 4.0, seed + 7) - 0.5) * 3.2
        if d < edge:
            h = _periodic_hash(x, y, 26, seed, 13)
            if h < 0.11:
                return base
            n = _periodic_noise(x, y, 2.0, seed + 9)
            ramp = T_PATH if n > 0.48 else T_SOIL_DRY
            if n > 0.70:
                idx = 3
            elif n > 0.40:
                idx = 2
            elif n > 0.18:
                idx = 1
            else:
                idx = 0
            if h > 0.90:
                idx = min(4, idx + 1)
            return ramp[idx]
    return base


def _terrain_base_pixels(c: IsoCanvas, tex_fn, frame: int = 0, seed: int = 0, decor=None,
                         x0=0, y0=0, x1=T_TILE, y1=T_TILE):
    """Fill top-plane [x0,x1)x[y0,y1) of the tile with tex_fn(world_x, world_y)."""
    px_data = c._px
    for px, py, x, y in _base_coords():
        if not (x0 <= x < x1 and y0 <= y < y1):
            continue
        col = tex_fn(x, y, seed, frame)
        px_data[px, py] = (col[0], col[1], col[2], 255)
    if decor is not None:
        decor(c)


def _decor_pebble_ellipse(c: IsoCanvas, cx: int, cy: int, rx: int, ry: int, ramp,
                          outline=None, notch=False):
    edge = outline if outline is not None else shade(ramp[0], 0.72)
    for dy in range(-ry - 1, ry + 2):
        for dx in range(-rx - 1, rx + 2):
            u = dx / (rx + 1.0)
            v = dy / (ry + 1.0)
            if u * u + v * v > 1.0:
                continue
            if notch and dx + dy < -(rx + ry) * 0.35 and dx * dx + dy * dy <= (rx * 0.9) ** 2:
                # little pie-slice notch for lily pads
                if dy <= 0 and dx <= 1:
                    continue
            if (dx / float(rx)) ** 2 + (dy / float(ry)) ** 2 > 1.0:
                c.put(cx + dx, cy + dy, edge)
    for dy in range(-ry, ry + 1):
        for dx in range(-rx, rx + 1):
            if (dx / float(rx)) ** 2 + (dy / float(ry)) ** 2 > 1.0:
                continue
            if notch and dx <= 0 and dy <= 0 and (dx + dy) <= -(rx * 0.45):
                continue
            if dy <= -max(1, ry - 1) or (dx <= -rx + 1 and dy <= 0):
                col = ramp[4] if not notch else ramp[3]
            elif dy >= ry - 0:
                col = ramp[1]
            else:
                col = ramp[2]
            c.put(cx + dx, cy + dy, col)


def _world_to_screen(c: IsoCanvas, wx: float, wy: float, z: float = 0.0) -> tuple[int, int]:
    sx, sy = c._cont(wx, wy, z)
    return int(round(sx - 0.5)), int(round(sy - 0.5))


def _decor_pebbles(c: IsoCanvas):
    spots = [(3.4, 4.2, 2, 1), (9.6, 2.8, 2, 1), (12.6, 7.0, 3, 1), (6.2, 9.4, 2, 1),
             (10.8, 11.8, 2, 1), (4.4, 12.2, 1, 1)]
    for i, (wx, wy, rx, ry) in enumerate(spots):
        sx, sy = _world_to_screen(c, wx, wy)
        ramp = T_STONE if i % 3 else T_GRAVEL
        _decor_pebble_ellipse(c, sx, sy, rx, ry, ramp)
        c.put(sx - max(1, rx - 1), sy - max(0, ry - 1), shade(ramp[4], 1.04))


def _decor_clover(c: IsoCanvas):
    spots = [(3.6, 5.0), (7.4, 3.2), (11.8, 5.4), (5.4, 10.6), (10.2, 9.8), (12.4, 12.4)]
    for i, (wx, wy) in enumerate(spots):
        sx, sy = _world_to_screen(c, wx, wy)
        # dark grounding tuft
        c.put(sx, sy + 1, shade(T_GRASS[0], 0.9))
        c.put(sx - 1, sy + 1, T_GRASS[1])
        c.put(sx + 1, sy + 1, T_GRASS[1])
        # three rounded leaves
        for dx, dy, ci in ((-1, 0, 2), (1, 0, 3), (0, -1, 3), (0, 0, 4)):
            c.put(sx + dx, sy + dy, T_GRASS[ci] if i % 2 == 0 else PALETTE["foliage_light"][ci])
        if i == 1:
            c.put(sx, sy - 2, T_ACCENT["white"])
            c.put(sx + 1, sy - 2, T_ACCENT["pink_light"])


def _decor_wildflowers(c: IsoCanvas):
    palette = [T_ACCENT["white"], T_ACCENT["yellow_light"], T_ACCENT["pink_light"],
               T_ACCENT["white"], T_ACCENT["purple_light"], T_ACCENT["orange_light"]]
    spots = [(3.2, 6.6, 0), (6.4, 3.0, 1), (9.8, 4.6, 2), (12.4, 8.2, 3),
             (5.0, 11.2, 4), (9.2, 12.0, 5), (11.6, 10.8, 1)]
    for wx, wy, ci in spots:
        sx, sy = _world_to_screen(c, wx, wy)
        col = palette[ci]
        c.put(sx, sy, T_GRASS[0])
        c.put(sx, sy - 1, T_GRASS[2])
        c.put(sx - 1, sy - 1, T_GRASS[1])
        c.put(sx + 1, sy - 2, T_GRASS[1])
        # 3px blossom cross
        c.put(sx, sy - 4, col)
        c.put(sx - 1, sy - 3, shade(col, 0.88))
        c.put(sx + 1, sy - 3, shade(col, 0.88))
        c.put(sx, sy - 2, shade(col, 0.82))
        c.put(sx, sy - 3, T_ACCENT["yellow"] if ci != 1 else T_ACCENT["orange"])


def _decor_tufts(c: IsoCanvas):
    tufts = [(3.0, 4.4, 0), (8.8, 2.8, 1), (12.2, 6.2, 2), (5.4, 9.0, 3),
             (10.4, 9.6, 4), (7.0, 12.4, 5), (13.0, 11.6, 6)]
    for wx, wy, k in tufts:
        sx, sy = _world_to_screen(c, wx, wy)
        h = 3 + (k % 3)
        c.put(sx, sy + 1, shade(T_GRASS[0], 0.86))
        c.put(sx - 1, sy + 1, T_GRASS[1])
        c.put(sx + 1, sy + 1, T_GRASS[1])
        c.put(sx - 2, sy - 1, T_GRASS[1])
        c.put(sx - 2, sy - 2, T_GRASS[2])
        c.put(sx - 1, sy, T_GRASS[2])
        c.put(sx - 1, sy - 1, T_GRASS[3])
        c.put(sx, sy, T_GRASS[2])
        c.put(sx, sy - 1, T_GRASS[3])
        c.put(sx, sy - h, T_GRASS[4])
        if h >= 4:
            c.put(sx, sy - h + 1, T_GRASS[4])
        c.put(sx, sy - h + 2, T_GRASS[3]) if h >= 3 else None
        c.put(sx + 1, sy, T_GRASS[2])
        c.put(sx + 1, sy - 1, T_GRASS[3])
        c.put(sx + 2, sy - 1, T_GRASS[2])
        if k % 2:
            c.put(sx + 2, sy - 2, T_GRASS[3])


def _decor_lilypads(c: IsoCanvas):
    # flat lily pads with notches, plus a small water lily blossom
    pads = [(20, 57, 5, 3, 0), (39, 62, 6, 3, 1), (48, 54, 4, 2, 0), (27, 65, 4, 2, 1)]
    for cx, cy, rx, ry, k in pads:
        # ripple ring
        c.put(cx - rx - 1, cy + 1, T_WATER_SHALLOW[4])
        c.put(cx + rx + 1, cy, T_WATER_SHALLOW[4])
        c.put(cx + 2, cy - ry - 1, T_WATER_SHALLOW[4])
        ramp = PALETTE["foliage_light"] if k == 0 else PALETTE["grass"]
        _decor_pebble_ellipse(c, cx, cy, rx, ry, ramp, outline=shade(ramp[0], 0.82), notch=True)
        c.put(cx - 2, cy - 1, shade(ramp[4], 1.05))
        # veins
        for dx in range(-rx + 2, rx - 1, 2):
            if c.at(cx + dx, cy)[3]:
                c.put(cx + dx, cy, shade(ramp[1], 0.96))
    # water lily flower
    fx, fy = 39, 59
    for dx, dy, col in ((-2, 0, T_ACCENT["pink"]), (2, 0, T_ACCENT["pink"]),
                        (-1, -1, T_ACCENT["pink_light"]), (1, -1, T_ACCENT["pink_light"]),
                        (0, -2, T_ACCENT["pink_light"]), (0, 0, T_ACCENT["yellow_light"]),
                        (0, 1, T_ACCENT["pink"])):
        c.put(fx + dx, fy + dy, col)


def _decor_reeds(c: IsoCanvas):
    clusters = [(17, 62, 1), (44, 65, -1), (31, 66, 1), (50, 57, -1)]
    for cx, cy, facing in clusters:
        c.put(cx - 2, cy + 1, T_WATER_SHALLOW[4])
        c.put(cx + 3, cy + 1, T_WATER_SHALLOW[4])
        stalks = [(-3, 8, True), (0, 10, False), (2, 7, True), (4, 9, True)]
        for dx, h, cattail in stalks:
            bx = cx + dx
            c.put(bx, cy, T_GRASS[1])
            for j in range(1, h):
                col = T_GRASS[2] if j % 3 else T_GRASS[3]
                if dx < 0 and j > h - 3:
                    bx2 = bx - 1 if j == h - 2 else bx
                else:
                    bx2 = bx
                c.put(bx2, cy - j, col)
            if cattail:
                top = cy - h
                col = T_WOOD[2] if dx % 2 == 0 else T_WOOD[3]
                c.put(bx, top - 1, shade(T_WOOD[1], 0.95))
                c.put(bx, top, col)
                c.put(bx, top + 1, shade(col, 0.9))
                c.put(bx, top - 2, T_GRASS[4])
            # blade leaf
            c.put(bx + facing, cy - 2, T_GRASS[3])
            c.put(bx + facing * 2, cy - 3, T_GRASS[2])


def render_terrain_base(name: str, size=None) -> Image.Image:
    """Render one of the flat 2:1 base ground tiles (64x96 canvas)."""
    c = terrain_canvas()
    if name == "grass_base":
        _terrain_base_pixels(c, _terrain_tex_grass)
    elif name == "grass_clover":
        _terrain_base_pixels(c, _terrain_tex_grass, decor=_decor_clover)
    elif name == "grass_wildflowers":
        _terrain_base_pixels(c, _terrain_tex_grass, decor=_decor_wildflowers)
    elif name == "grass_pebbles":
        _terrain_base_pixels(c, _terrain_tex_grass, decor=_decor_pebbles)
    elif name == "grass_tufts":
        _terrain_base_pixels(c, _terrain_tex_grass, decor=_decor_tufts)
    elif name == "grass_worn":
        _terrain_base_pixels(c, lambda x, y, seed=0, frame=0: _terrain_tex_grass_variant("worn", x, y, seed, frame))
    elif name == "sand":
        _terrain_base_pixels(c, _terrain_tex_sand)
    elif name in BASE_NAME_MAP or name in GROUND_TEXTURES:
        _terrain_base_pixels(c, GROUND_TEXTURES[BASE_NAME_MAP.get(name, name)])
    elif name.startswith("water_deep_"):
        frame = int(name.rsplit("_", 1)[1])
        _terrain_base_pixels(c, lambda x, y, seed=0, fr=0: _terrain_tex_water(x, y, frame, False))
    elif name.startswith("water_shallow_"):
        frame = int(name.rsplit("_", 1)[1])
        _terrain_base_pixels(c, lambda x, y, seed=0, fr=0: _terrain_tex_water(x, y, frame, True))
    elif name == "water_lilypads":
        _terrain_base_pixels(c, lambda x, y, seed=0, frame=0: _terrain_tex_water(x, y, 0, True), decor=_decor_lilypads)
    elif name == "water_reeds":
        _terrain_base_pixels(c, lambda x, y, seed=0, frame=0: _terrain_tex_water(x, y, 1, True), decor=_decor_reeds)
    else:
        raise KeyError(f"Unknown base terrain tile: {name!r}")
    return c.img if size is None else c.img.resize(size, resample=Image.NEAREST)


BASE_TERRAIN_TILES = (
    # (name, category)
    ("grass_base", "ground_grass"),
    ("grass_clover", "ground_grass"),
    ("grass_wildflowers", "ground_grass"),
    ("grass_pebbles", "ground_grass"),
    ("grass_tufts", "ground_grass"),
    ("grass_worn", "ground_grass"),
    ("soil_dry_tilled", "ground_soil"),
    ("soil_watered_dark", "ground_soil"),
    ("soil_dry_furrowed", "ground_soil"),
    ("soil_watered_furrowed", "ground_soil"),
    ("soil_fallow_weedy", "ground_soil"),
    ("sand", "ground_soil"),
    ("path_dirt", "ground_path"),
    ("path_gravel", "ground_path"),
    ("path_cobblestone", "ground_cobble"),
    ("path_flagstone", "ground_flagstone"),
    ("floor_wood_deck", "ground_floor"),
    ("floor_barn_wood", "ground_floor"),
    ("water_deep_0", "ground_water"),
    ("water_deep_1", "ground_water"),
    ("water_deep_2", "ground_water"),
    ("water_shallow_0", "ground_water"),
    ("water_shallow_1", "ground_water"),
    ("water_shallow_2", "ground_water"),
    ("water_lilypads", "ground_water"),
    ("water_reeds", "ground_water"),
)
BASE_NAME_MAP = {
    "path_cobblestone": "cobble",
    "path_flagstone": "flagstone",
    "floor_wood_deck": "wood_deck",
    "floor_barn_wood": "barn_floor",
    "path_dirt": "path_dirt",
    "path_gravel": "gravel",
}


# ---------------------------------------------------------------------------
# 47-tile blob auto-tile transitions
# ---------------------------------------------------------------------------


def _blob47_masks() -> tuple[int, ...]:
    """The canonical 47 reduced 8-bit blob masks (clockwise from N)."""
    out = set()
    for raw in range(256):
        n, e, s, w = bool(raw & 1), bool(raw & 4), bool(raw & 16), bool(raw & 64)
        red = raw & (BLOB_N | BLOB_E | BLOB_S | BLOB_W)
        if n and e and (raw & BLOB_NE):
            red |= BLOB_NE
        if e and s and (raw & BLOB_SE):
            red |= BLOB_SE
        if s and w and (raw & BLOB_SW):
            red |= BLOB_SW
        if w and n and (raw & BLOB_NW):
            red |= BLOB_NW
        out.add(red)
    return tuple(sorted(out))


BLOB47_MASKS = _blob47_masks()
assert len(BLOB47_MASKS) == 47, len(BLOB47_MASKS)


def blob_mask_for_neighbors(neighbors: Iterable[bool]) -> int:
    """Reduce an 8-neighbour occupancy pattern (N,NE,E,SE,S,SW,W,NW) to 47 blob."""
    raw = 0
    for bit, (_, value) in zip(neighbors, BLOB_BITS):
        if bit:
            raw |= value
    n, e, s, w = bool(raw & 1), bool(raw & 4), bool(raw & 16), bool(raw & 64)
    red = raw & (BLOB_N | BLOB_E | BLOB_S | BLOB_W)
    if n and e and (raw & BLOB_NE):
        red |= BLOB_NE
    if e and s and (raw & BLOB_SE):
        red |= BLOB_SE
    if s and w and (raw & BLOB_SW):
        red |= BLOB_SW
    if w and n and (raw & BLOB_NW):
        red |= BLOB_NW
    return red


def _blob_contains(x: float, y: float, mask: int, inset: float,
                   r_out: float = 1.6, r_in: float = 1.8) -> bool:
    """Overlay coverage in tile-local world coords for a reduced blob mask."""
    if x < 8.0:
        if y < 8.0:
            side_a, side_b, diag = bool(mask & BLOB_W), bool(mask & BLOB_N), bool(mask & BLOB_NW)
            a, b = x, y
        else:
            side_a, side_b, diag = bool(mask & BLOB_W), bool(mask & BLOB_S), bool(mask & BLOB_SW)
            a, b = x, 16.0 - y
    else:
        if y < 8.0:
            side_a, side_b, diag = bool(mask & BLOB_E), bool(mask & BLOB_N), bool(mask & BLOB_NE)
            a, b = 16.0 - x, y
        else:
            side_a, side_b, diag = bool(mask & BLOB_E), bool(mask & BLOB_S), bool(mask & BLOB_SE)
            a, b = 16.0 - x, 16.0 - y
    if side_a and side_b:
        if diag:
            return True
        return a * a + b * b >= r_in * r_in
    if side_a:  # connected across edge a=0; straight inset from edge b=0
        return b >= inset
    if side_b:  # connected across edge b=0; straight inset from edge a=0
        return a >= inset
    if a < inset or b < inset:
        return False
    if a >= inset + r_out or b >= inset + r_out:
        return True
    return (a - (inset + r_out)) ** 2 + (b - (inset + r_out)) ** 2 <= r_out * r_out


BLOB_SETS = {
    "dirt_path_over_grass": {
        "base": "grass", "overlay": "path_dirt", "water": False,
        "inset": 2.2, "r_out": 5.0, "r_in": 4.2,
    },
    "cobblestone_over_grass": {
        "base": "grass", "overlay": "cobble", "water": False,
        "inset": 2.2, "r_out": 5.0, "r_in": 4.2,
    },
    "plowed_soil_over_grass": {
        "base": "grass", "overlay": "soil_dry_furrowed", "water": False,
        "inset": 2.3, "r_out": 5.0, "r_in": 4.2,
    },
    "sand_shore_over_grass": {
        "base": "grass", "overlay": "sand", "water": False,
        "inset": 2.2, "r_out": 5.0, "r_in": 4.2,
    },
    "water_shore_over_sand": {
        "base": "sand", "overlay": "water_shallow", "water": True,
        "inset": 1.8, "r_out": 4.6, "r_in": 3.8,
    },
    "water_shore_over_grass": {
        "base": "grass", "overlay": "water_shallow", "water": True,
        "inset": 1.8, "r_out": 4.6, "r_in": 3.8,
    },
}


def _blob_tile_texture(kind: str, x, y, seed=0, frame=0):
    if kind == "water_shallow":
        return _terrain_tex_water(x, y, 0, True)
    if kind == "soil_dry_furrowed":
        return _terrain_tex_soil(x, y, False, True, False, 0, 0)
    if kind == "path_dirt":
        return _terrain_tex_path_dirt(x, y, 0, 0)
    if kind == "sand":
        return _terrain_tex_sand(x, y, 0, 0)
    if kind == "grass":
        return _terrain_tex_grass(x, y, 0, 0)
    return GROUND_TEXTURES[kind](x, y, 0, 0)


def render_terrain_blob(tileset: str, mask: int, size=None) -> Image.Image:
    """Render one tile of a 47-blob transition set."""
    spec = BLOB_SETS[tileset]
    c = terrain_canvas()
    base_kind = spec["base"]
    overlay_kind = spec["overlay"]
    inset = spec["inset"]
    r_out = spec["r_out"]
    r_in = spec["r_in"]
    is_water = spec["water"]

    cov: dict[tuple[int, int], tuple[bool, tuple[int, int, int]]] = {}
    overlay_px: set[tuple[int, int]] = set()
    for px, py, x, y in _base_coords():
        bcol = _blob_tile_texture(base_kind, x, y)
        over = _blob_contains(x, y, mask, inset, r_out, r_in)
        if over:
            ocol = _blob_tile_texture(overlay_kind, x, y)
            cov[(px, py)] = (True, ocol)
            overlay_px.add((px, py))
        else:
            cov[(px, py)] = (False, bcol)

    # boundary detection on 4-neighbours inside the tile footprint
    nbrs = ((1, 0), (-1, 0), (0, 1), (0, -1))
    boundary = set()
    for px, py in overlay_px:
        for dx, dy in nbrs:
            n = (px + dx, py + dy)
            if n in cov and not cov[n][0]:
                boundary.add((px, py))
                break

    for (px, py), (over, col) in cov.items():
        if over:
            if is_water:
                if (px, py) in boundary:
                    # subtle broken white shoreline foam
                    h = _thash(px, py, 7, 3)
                    wave = (px + 2 * py) % 7
                    if h > 0.18:
                        col = T_FOAM[4] if wave in (0, 1, 4) else T_FOAM[3]
                    else:
                        col = shade(col, 1.10)
                else:
                    # occasional second inner foam speck / shimmer
                    near = False
                    for dx, dy in nbrs:
                        if (px + dx, py + dy) in boundary:
                            near = True
                            break
                    if near and (px * 3 + py * 5) % 11 in (0, 1):
                        col = T_FOAM[3]
            c.put(px, py, col)
        else:
            if is_water:
                # dark damp edge on land, plus faint shadow
                if any((px + dx, py + dy) in overlay_px for dx, dy in nbrs):
                    col = shade(col, 0.76)
                else:
                    inner_wet = False
                    for dx, dy in nbrs:
                        if (px + dx, py + dy) in cov and not cov[(px + dx, py + dy)][0]:
                            for dx2, dy2 in nbrs:
                                if (px + dx + dx2, py + dy + dy2) in overlay_px:
                                    inner_wet = True
                                    break
                        if inner_wet:
                            break
                    if inner_wet:
                        col = shade(col, 0.88)
            else:
                if any((px + dx, py + dy) in overlay_px for dx, dy in nbrs):
                    col = OUTLINE
            c.put(px, py, col)
    return c.img if size is None else c.img.resize(size, resample=Image.NEAREST)


BLOB_SHEET_LABELS = {
    "dirt_path_over_grass": "DIRT PATH OVER GRASS",
    "cobblestone_over_grass": "COBBLESTONE OVER GRASS",
    "plowed_soil_over_grass": "PLOWED SOIL OVER GRASS",
    "sand_shore_over_grass": "SAND SHORE OVER GRASS",
    "water_shore_over_sand": "WATER SHORE OVER SAND",
    "water_shore_over_grass": "WATER SHORE OVER GRASS",
}


# ---------------------------------------------------------------------------
# Terrain geometry helpers (faces, planes, outlines)
# ---------------------------------------------------------------------------

CLIFF_LEVELS = {1: 8.0, 2: 16.0}
CLIFF_EDGE_OUTLINE = OUTLINE


def _proj_bbox(c: IsoCanvas, pts3d: Sequence[tuple[float, float, float]]) -> tuple[int, int, int, int]:
    xs, ys = [], []
    for p in pts3d:
        sx, sy = c._cont(*p)
        xs.append(sx)
        ys.append(sy)
    x0 = max(0, int(math.floor(min(xs))) - 1)
    x1 = min(c.width - 1, int(math.ceil(max(xs))) + 1)
    y0 = max(0, int(math.floor(min(ys))) - 1)
    y1 = min(c.height - 1, int(math.ceil(max(ys))) + 1)
    return x0, x1, y0, y1


def _draw_left_face(c: IsoCanvas, y: float, x0: float, x1: float, z0: float, z1: float,
                    color_fn, factor: float = FACE_LEFT):
    ex0, ex1, ey0, ey1 = _proj_bbox(c, [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)])
    for py in range(ey0, ey1 + 1):
        syr = (py + 0.5) / T_ZOOM - T_ORIGIN[1]
        for px in range(ex0, ex1 + 1):
            sxr = (px + 0.5) / T_ZOOM - T_ORIGIN[0]
            x = sxr + y
            z = (x + y) * 0.5 - syr
            if x0 - 1e-6 <= x <= x1 + 1e-6 and z0 - 1e-6 <= z <= z1 + 1e-6:
                col = color_fn(x, z)
                if col is not None:
                    c.put(px, py, shade(col, factor) if factor != 1.0 else col)


def _draw_right_face(c: IsoCanvas, x: float, y0: float, y1: float, z0: float, z1: float,
                     color_fn, factor: float = FACE_RIGHT):
    ex0, ex1, ey0, ey1 = _proj_bbox(c, [(x, y0, z0), (x, y1, z0), (x, y1, z1), (x, y0, z1)])
    for py in range(ey0, ey1 + 1):
        syr = (py + 0.5) / T_ZOOM - T_ORIGIN[1]
        for px in range(ex0, ex1 + 1):
            sxr = (px + 0.5) / T_ZOOM - T_ORIGIN[0]
            y = x - sxr
            z = (x + y) * 0.5 - syr
            if y0 - 1e-6 <= y <= y1 + 1e-6 and z0 - 1e-6 <= z <= z1 + 1e-6:
                col = color_fn(y, z)
                if col is not None:
                    c.put(px, py, shade(col, factor) if factor != 1.0 else col)


def _draw_top_rect(c: IsoCanvas, x0: float, y0: float, x1: float, y1: float, z: float,
                   color_fn, factor: float = 1.0, wrap: bool = True):
    ex0, ex1, ey0, ey1 = _proj_bbox(c, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)])
    for py in range(ey0, ey1 + 1):
        for px in range(ex0, ex1 + 1):
            x, y = _world_on_plane(px, py, z)
            if x0 - 1e-6 <= x <= x1 + 1e-6 and y0 - 1e-6 <= y <= y1 + 1e-6:
                tx, ty = (x % T_TILE, y % T_TILE) if wrap else (x, y)
                col = color_fn(tx, ty)
                if col is not None:
                    c.put(px, py, shade(col, factor) if factor != 1.0 else col)


def _draw_top_plane(c: IsoCanvas, z: float, tex_fn, clip_fn=None, factor: float = 1.0):
    for py in range(T_H):
        for px in range(T_W):
            x, y = _world_on_plane(px, py, z)
            if not _in_base_domain(x, y):
                continue
            if clip_fn is not None and not clip_fn(x, y):
                continue
            col = tex_fn(x % T_TILE, y % T_TILE)
            if col is not None:
                c.put(px, py, shade(col, factor) if factor != 1.0 else col)


def _draw_face_line(c: IsoCanvas, p0, p1, color=CLIFF_EDGE_OUTLINE):
    c.line3d(*p0, *p1, color, raw=True)


def _draw_box_faces(c: IsoCanvas, x0, y0, x1, y1, z0, z1,
                    top_fn, left_fn, right_fn, *,
                    top_factor=1.0, left_factor=FACE_LEFT, right_factor=FACE_RIGHT,
                    top_wrap=False):
    _draw_left_face(c, y1, x0, x1, z0, z1, left_fn, left_factor)
    _draw_right_face(c, x1, y0, y1, z0, z1, right_fn, right_factor)
    _draw_top_rect(c, x0, y0, x1, y1, z1, top_fn, top_factor, wrap=top_wrap)


# ---------------------------------------------------------------------------
# Grass-topped earth cliffs
# ---------------------------------------------------------------------------


def _cliff_grass_lip_depth(u: float, seed: int = 0) -> float:
    """Jagged world-space depth of the overhanging turf lip (2-3 px at zoom=2)."""
    clump = _periodic_noise(u, 0.5, 2.0, 61 + seed)
    jag = _periodic_hash(u, 0.0, 32, 63 + seed, 5)
    lip = 0.90 + 0.36 * clump + (0.34 if jag > 0.64 else 0.0)
    if jag > 0.92:
        lip += 0.18
    return lip


def _cliff_face_color(x, z, top_z=8.0, wet=False, fringe=True, seed=0):
    """Natural rocky earth cliff face with turf lip and embedded fieldstones.

    Horizontal coordinate is ``x`` (u) and vertical height is ``z``; faces are
    periodic over x=0..16 so neighbouring cliff cells line up cleanly.
    """
    E = T_EARTH
    ST = T_STONE
    depth = top_z - z

    # Overhanging jagged grass turf lip + 1px dark shadow beneath it.
    if fringe:
        lip = _cliff_grass_lip_depth(x, seed)
        if depth <= lip + 1e-6:
            hh = _periodic_hash(x, depth * 0.9, 32, seed + 97, 3)
            if depth < lip * 0.42:
                colr = T_GRASS[4] if hh > 0.80 else (T_GRASS[3] if hh > 0.24 else T_GRASS[2])
            elif depth < lip - 0.28:
                colr = T_GRASS[3] if hh > 0.34 else T_GRASS[2]
            else:
                colr = T_GRASS[1] if hh > 0.30 else shade(T_GRASS[1], 0.80)
            return colr
        if depth <= lip + 0.52:
            return shade(E[0], 0.54)
        # sparse hanging grass strands / roots below the shadow line
        if depth <= lip + 1.05 and _periodic_hash(x, 0.0, 32, seed + 99, 5) > 0.885:
            return shade(T_GRASS[1], 0.94)
    else:
        if depth <= 0.52:
            return shade(E[0], 0.55)

    # Mottled organic soil / rock clusters (no uniform horizontal stripes).
    n1 = _periodic_noise(x, z * 1.35, 4.0, 31 + seed)
    n2 = _periodic_noise(x, z * 2.65, 2.0, 37 + seed)
    hf = _periodic_hash(x, z, 32, seed + 39, 7)
    t = 0.55 * n1 + 0.31 * n2 + 0.14 * hf
    if t > 0.66:
        colr = E[3]
    elif t > 0.49:
        colr = E[3] if hf > 0.72 else E[2]
    elif t > 0.32:
        colr = E[2] if hf > 0.32 else E[1]
    elif t > 0.20:
        colr = E[1] if hf > 0.25 else E[0]
    else:
        colr = E[0]
    if t > 0.77 and hf > 0.82:
        colr = E[4]
    if hf < 0.055:
        colr = shade(E[0], 0.82)

    # Subtle vertical / wandering crevices broken into short segments.
    for k in range(8):
        cx = k * 2.0 + 0.45 + _thash(k % 8, 3, seed + 41, 7) * 1.1
        du = ((x - cx + 8.0) % 16.0) - 8.0
        du -= 0.17 * math.sin(z * 1.85 + k * 1.3 + seed)
        if abs(du) < 0.105:
            zlo = _thash(k % 8, 5, seed + 43, 7) * max(0.0, top_z - 2.8) + 0.30
            zspan = 1.5 + _thash(k % 8, 7, seed + 45, 5) * 2.3
            zhi = min(top_z - 0.75, zlo + zspan)
            if zlo <= z <= zhi and _thash(k % 8, int(z * 2.0) % 8, seed + 47, 3) > 0.22:
                colr = shade(E[0], 0.66)

    # Rounded embedded rocks / fieldstone clusters (periodic across tile seams).
    rows = max(1, int(math.ceil(top_z / 3.0)))
    ci0 = int(math.floor(x / 4.0))
    ri0 = int(math.floor(z / 3.0))
    for dc in (-1, 0, 1):
        ci = (ci0 + dc) % 4
        for dr in (-1, 0, 1):
            ri = ri0 + dr
            if ri < 0 or ri >= rows:
                continue
            rnd = _thash(ci, ri, seed + 131, 9)
            if rnd < 0.50:
                continue
            cx = ci * 4.0 + 0.72 + _thash(ci, ri, seed + 133, 2) * 2.55
            cz = ri * 3.0 + 1.5 + (_thash(ci, ri, seed + 135, 3) - 0.5) * 0.85
            rx = 0.52 + 0.62 * _thash(ci, ri, seed + 137, 4)
            rz = 0.38 + 0.36 * _thash(ci, ri, seed + 139, 5)
            du = ((x - cx + 8.0) % 16.0) - 8.0
            dz = z - cz
            d2 = (du / rx) ** 2 + (dz / rz) ** 2
            if d2 <= 1.0:
                if d2 > 0.72:
                    colr = shade(E[0], 0.60)
                else:
                    hl = (-du / rx) * 0.35 + (dz / rz) * 0.55
                    if hl > 0.34:
                        colr = ST[3] if rnd < 0.72 else ST[4]
                    elif hl > -0.22:
                        colr = ST[2]
                    else:
                        colr = ST[1]
                break

    # Damp sea-wall base and mossy patches.
    if wet:
        if z < 3.2:
            colr = shade(colr, 0.66 + 0.10 * (z / 3.2))
            if z < 1.3 and (int(x * 2.0) + int(z * 3.0)) % 3 == 0:
                colr = shade(T_SOIL_WET[1], 0.88)
        else:
            colr = shade(colr, 0.92)
        if z < 3.4 and _periodic_hash(x, z, 16, 41 + seed, 5) > 0.845:
            colr = T_GRASS[2] if _thash(int(x * 2), int(z * 2), 5, 9) > 0.45 else T_GRASS[1]
    else:
        # gentle bottom grounding / top light gradient
        colr = shade(colr, 0.88 + 0.12 * min(1.0, max(0.0, z) / max(top_z, 1e-6)))
    return colr


def _water_plane_rect(c: IsoCanvas, x0, x1, y0, y1, *, foam_edges=(), frame=0, shallow=True):
    ex0, ex1, ey0, ey1 = _proj_bbox(c, [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)])
    edge = 0.85
    for py in range(ey0, ey1 + 1):
        for px in range(ex0, ex1 + 1):
            x, y = _world_on_plane(px, py, 0.0)
            if not (x0 - 1e-6 <= x < x1 and y0 - 1e-6 <= y < y1):
                continue
            col = _terrain_tex_water(x % T_TILE, y % T_TILE, frame, shallow)
            is_foam = False
            for e in foam_edges:
                if e == "S" and y < y0 + 0.0 + edge and y >= y0 - 1e-6:
                    is_foam = True
                elif e == "E" and x < x0 + edge and x >= x0 - 1e-6:
                    is_foam = True
            if is_foam:
                h = _thash(px, py, 17, 3)
                if h > 0.22:
                    col = T_FOAM[4] if (px + 2 * py) % 5 in (0, 1, 3) else T_FOAM[3]
            c.put(px, py, col)


def _seawall_apron(c: IsoCanvas, kind: str, frame: int = 0):
    if kind in ("seawall_SW", "seawall_S"):
        _water_plane_rect(c, -0.5, 16.0, 16.0, 20.0, foam_edges=("S",), frame=frame)
    if kind in ("seawall_SE", "seawall_S"):
        _water_plane_rect(c, 16.0, 20.5, -0.5, 16.0, foam_edges=("E",), frame=frame)


def render_terrain_cliff(kind: str, level: int = 1, size=None) -> Image.Image:
    """Render an elevated grass-topped cliff / sea-wall tile.

    Every raised tile includes its grass top diamond shifted up by the cliff
    height (z = H, projected to 2*H pixels at zoom=2) directly above its
    vertical earth face, so pieces form solid multi-level plateaus.
    """
    h = CLIFF_LEVELS[level]
    c = terrain_canvas()
    grass_fn = lambda x, y: _terrain_tex_grass(x, y)
    wet = kind.startswith("seawall")

    def face(u, z):
        return _cliff_face_color(u, z, h, wet=wet, fringe=True, seed=level)

    if kind.startswith("seawall_"):
        _seawall_apron(c, kind, frame=0)

    if kind.startswith("inner_"):
        corner = kind.split("_", 1)[1]

        def is_notch(x, y):
            if corner == "S":
                return x >= 8.0 and y >= 8.0
            if corner == "E":
                return x >= 8.0 and y < 8.0
            if corner == "W":
                return x < 8.0 and y >= 8.0
            return x < 8.0 and y < 8.0

        # low ground is only visible inside the cut-out quadrant
        _draw_top_plane(c, 0.0, grass_fn, clip_fn=is_notch)

        # walls around the sunken corner notch
        if corner in ("S", "W"):
            _draw_left_face(c, 8.0, 8.0 if corner == "S" else 0.0, 16.0 if corner == "S" else 8.0, 0.0, h, face)
        if corner in ("S", "E"):
            y0, y1 = (8.0, 16.0) if corner == "S" else (0.0, 8.0)
            _draw_right_face(c, 8.0, y0, y1, 0.0, h, face)
        # elevated grass plateau top at z = H (cut away at the notch)
        _draw_top_plane(c, h, grass_fn, clip_fn=lambda x, y: not is_notch(x, y))
        # crisp outlines along notch top edge, wall bases and notch corner
        if corner == "S":
            _draw_face_line(c, (8, 8, h), (16, 8, h))
            _draw_face_line(c, (8, 8, h), (8, 16, h))
            _draw_face_line(c, (8, 8, 0), (8, 8, h))
            _draw_face_line(c, (8, 8, 0), (16, 8, 0))
            _draw_face_line(c, (8, 8, 0), (8, 16, 0))
        elif corner == "E":
            _draw_face_line(c, (8, 8, h), (8, 0, h))
            _draw_face_line(c, (8, 8, h), (16, 8, h))
            _draw_face_line(c, (8, 0, 0), (8, 0, h))
            _draw_face_line(c, (8, 0, 0), (16, 0, 0))
            _draw_face_line(c, (16, 8, h), (16, 8, 0))
        elif corner == "W":
            _draw_face_line(c, (8, 8, h), (0, 8, h))
            _draw_face_line(c, (8, 8, h), (8, 16, h))
            _draw_face_line(c, (0, 8, 0), (0, 8, h))
            _draw_face_line(c, (0, 8, 0), (0, 16, 0))
            _draw_face_line(c, (8, 16, h), (8, 16, 0))
        else:  # N
            _draw_face_line(c, (8, 0, h), (8, 8, h))
            _draw_face_line(c, (0, 8, h), (8, 8, h))
            _draw_face_line(c, (8, 0, 0), (8, 8, 0))
            _draw_face_line(c, (0, 8, 0), (0, 8, h))
        return c.img if size is None else c.img.resize(size, resample=Image.NEAREST)

    # high plateau tiles: exposed front cliff faces + far-edge top rims
    wall_sw = False
    wall_se = False
    rim_ne = False
    rim_nw = False
    if kind == "top":
        pass
    elif kind == "straight_SW":
        wall_sw = True
    elif kind == "straight_SE":
        wall_se = True
    elif kind == "straight_NE":
        rim_ne = True
    elif kind == "straight_NW":
        rim_nw = True
    elif kind in ("outer_S", "seawall_S"):
        wall_sw = wall_se = True
    elif kind in ("outer_W", "seawall_SW"):
        wall_sw = True
        if kind == "outer_W":
            rim_nw = True
    elif kind in ("outer_E", "seawall_SE"):
        wall_se = True
        if kind == "outer_E":
            rim_ne = True
    elif kind == "outer_N":
        rim_ne = rim_nw = True
    else:
        raise KeyError(f"Unknown cliff kind: {kind!r}")

    # vertical cliff faces (0..H) under the raised top edges
    if wall_sw:
        _draw_left_face(c, 16.0, 0.0, 16.0, 0.0, h, face)
    if wall_se:
        _draw_right_face(c, 16.0, 0.0, 16.0, 0.0, h, face)
    # elevated grass top diamond at z = H
    _draw_top_plane(c, h, grass_fn)
    # crisp outlines around faces and back-edge rims
    if wall_sw:
        _draw_face_line(c, (0, 16, h), (16, 16, h))
        _draw_face_line(c, (0, 16, 0), (16, 16, 0))
        _draw_face_line(c, (0, 16, 0), (0, 16, h))
    if wall_se:
        _draw_face_line(c, (16, 0, h), (16, 16, h))
        _draw_face_line(c, (16, 0, 0), (16, 16, 0))
        _draw_face_line(c, (16, 0, 0), (16, 0, h))
    if wall_sw or wall_se:
        _draw_face_line(c, (16, 16, 0), (16, 16, h))
    if rim_ne:
        _draw_face_line(c, (0, 0, h), (16, 0, h))
    if rim_nw:
        _draw_face_line(c, (0, 0, h), (0, 16, h))
    return c.img if size is None else c.img.resize(size, resample=Image.NEAREST)


CLIFF_TILE_SPECS: list[tuple[str, str, int]] = []
CLIFF_TILE_SPECS.append(("cliff_top_1", "top", 1))
CLIFF_TILE_SPECS.append(("cliff_top_2", "top", 2))
for _lvl in (1, 2):
    for _edge in ("NE", "NW", "SE", "SW"):
        CLIFF_TILE_SPECS.append((f"cliff_straight_{_edge}_{_lvl}", f"straight_{_edge}", _lvl))
    for _corner in ("N", "E", "S", "W"):
        CLIFF_TILE_SPECS.append((f"cliff_outer_{_corner}_{_lvl}", f"outer_{_corner}", _lvl))
        CLIFF_TILE_SPECS.append((f"cliff_inner_{_corner}_{_lvl}", f"inner_{_corner}", _lvl))
    for _sw in ("SW", "SE", "S"):
        CLIFF_TILE_SPECS.append((f"cliff_seawall_{_sw}_{_lvl}", f"seawall_{_sw}", _lvl))


# ---------------------------------------------------------------------------
# Ramps & stairs (4 directions x {grass ramp, dirt ramp, stone steps, wood stairs})
# ---------------------------------------------------------------------------

RAMP_DIRS = ("NE", "NW", "SE", "SW")
RAMP_HEIGHT = CLIFF_LEVELS[1]
STAIR_STEPS = 4


def _ramp_t(direction: str, x: float, y: float) -> float:
    """0 at the low edge, 1 at the high edge (the named side)."""
    if direction == "NE":
        return 1.0 - y / 16.0
    if direction == "SW":
        return y / 16.0
    if direction == "NW":
        return 1.0 - x / 16.0
    return x / 16.0  # SE


def _plane_light(nx: float, ny: float, nz: float) -> float:
    """Directional top-left light matching FACE_TOP/LEFT/RIGHT."""
    val = 1.05 * nz - 0.14 * ny - 0.32 * nx
    return max(0.62, min(1.14, val))


def _ramp_light_factor(direction: str) -> float:
    g = RAMP_HEIGHT / 16.0
    inv = 1.0 / math.sqrt(1.0 + g * g)
    if direction == "NE":
        return _plane_light(0.0, g * inv, inv)
    if direction == "SW":
        return _plane_light(0.0, -g * inv, inv)
    if direction == "NW":
        return _plane_light(g * inv, 0.0, inv)
    return _plane_light(-g * inv, 0.0, inv)


def _ramp_slope_z(direction: str, x: float, y: float) -> float:
    return RAMP_HEIGHT * _ramp_t(direction, x, y)


def _terrain_stone_face(u: float, z: float, seed: int = 0):
    ST = T_STONE
    rh, cw = 2.0, 4.0
    row = int(math.floor(z / rh))
    off = (row & 1) * cw * 0.5
    col = int(math.floor((u + off) / cw))
    fu = (u + off) / cw - col
    fz = z / rh - row
    rnd = _thash(col % 8, row % 8, seed, 17)
    if fu < 0.07 or fu > 0.93 or fz < 0.14 or fz > 0.86:
        return shade(ST[0], 0.70)
    if fz < 0.30:
        colr = ST[4] if rnd > 0.5 else ST[3]
    elif fz < 0.62:
        colr = ST[3] if rnd > 0.55 else ST[2]
    elif fz > 0.78:
        colr = ST[1]
    else:
        colr = ST[2] if rnd > 0.35 else ST[1]
    if rnd > 0.86 and 0.25 < fu < 0.70 and 0.30 < fz < 0.70:
        colr = ST[4]
    if rnd < 0.12 and fz > 0.5:
        colr = shade(ST[1], 0.90)
    return colr


def _terrain_wood_face(u: float, z: float, seed: int = 0):
    board_w = 2.6
    col = int(math.floor((u + 0.3) / board_w))
    fu = (u + 0.3) / board_w - col
    rnd = _thash(col % 8, 0, seed, 13)
    if rnd > 0.64:
        W = T_WOOD_PALE
    elif rnd < 0.22:
        W = T_WOOD_WEATHERED
    else:
        W = T_WOOD
    if fu < 0.10 or fu > 0.90:
        return shade(T_WOOD[0], 0.78)
    g = _thash(int(math.floor(u * 3.5)) % 8, int(math.floor(z * 2.2)) % 8, seed + col, 7)
    if g < 0.13:
        return W[1]
    if g > 0.87:
        return W[4] if rnd > 0.5 else W[3]
    return W[2] if g < 0.58 else W[3]


def _ramp_top_color(kind: str, direction: str, x: float, y: float):
    if kind == "grass":
        return _terrain_tex_grass(x, y)
    # carved dirt ramp with ragged grass flanks
    if direction in ("NE", "SW"):
        edge = min(x, 16.0 - x)
    else:
        edge = min(y, 16.0 - y)
    w = 1.9 + (_periodic_noise(x, y, 4.0, 43) - 0.5) * 1.8
    if edge < w:
        return _terrain_tex_grass(x, y)
    if edge < w + 0.8:
        h = _periodic_hash(x, y, 22, 41, 5)
        if h > 0.45:
            return _terrain_tex_grass(x, y)
    col = _terrain_tex_path_dirt(x, y)
    if edge > 5.4:
        n = _periodic_noise(x, y, 3.0, 47)
        if n < 0.42:
            col = shade(col, 0.92)
    return col


def _render_ramp_surface(c: IsoCanvas, kind: str, direction: str) -> None:
    h = RAMP_HEIGHT
    factor = _ramp_light_factor(direction)
    y_axis = direction in ("NE", "SW")
    side_factor = FACE_RIGHT if y_axis else FACE_LEFT
    fringe = kind == "grass"
    seed = 3 if kind == "grass" else 5

    # visible side skirt under the sloped top
    if y_axis:
        x = 16.0
        for py in range(T_H):
            syr = (py + 0.5) / T_ZOOM - T_ORIGIN[1]
            for px in range(T_W):
                sxr = (px + 0.5) / T_ZOOM - T_ORIGIN[0]
                y = x - sxr
                if not (-1e-6 <= y <= 16.0 + 1e-6):
                    continue
                z = (x + y) * 0.5 - syr
                ztop = _ramp_slope_z(direction, x, max(0.0, min(16.0, y)))
                if -1e-6 <= z <= ztop + 1e-6:
                    col = _cliff_face_color(max(0.0, min(16.0, y)), max(0.0, z),
                                            top_z=ztop, wet=False, fringe=fringe, seed=seed)
                    c.put(px, py, shade(col, side_factor))
    else:
        y = 16.0
        for py in range(T_H):
            syr = (py + 0.5) / T_ZOOM - T_ORIGIN[1]
            for px in range(T_W):
                sxr = (px + 0.5) / T_ZOOM - T_ORIGIN[0]
                x = sxr + y
                if not (-1e-6 <= x <= 16.0 + 1e-6):
                    continue
                z = (x + y) * 0.5 - syr
                ztop = _ramp_slope_z(direction, max(0.0, min(16.0, x)), y)
                if -1e-6 <= z <= ztop + 1e-6:
                    col = _cliff_face_color(max(0.0, min(16.0, x)), max(0.0, z),
                                            top_z=ztop, wet=False, fringe=fringe, seed=seed)
                    c.put(px, py, shade(col, side_factor))

    # sloped top plane: solve z = h * t(x(z), y(z)) per pixel
    g = h / 16.0
    for py in range(T_H):
        syr = (py + 0.5) / T_ZOOM - T_ORIGIN[1]
        for px in range(T_W):
            sxr = (px + 0.5) / T_ZOOM - T_ORIGIN[0]
            y0 = syr - sxr * 0.5
            x0 = sxr + y0
            if direction == "NE":
                z = (h - g * y0) / (1.0 + g)
            elif direction == "SW":
                z = (g * y0) / (1.0 - g)
            elif direction == "NW":
                z = (h - g * x0) / (1.0 + g)
            else:
                z = (g * x0) / (1.0 - g)
            x = x0 + z
            y = y0 + z
            if x < -1e-6 or x >= 16.0 - 1e-6 or y < -1e-6 or y >= 16.0 - 1e-6:
                continue
            col = _ramp_top_color(kind, direction, min(16.0, max(0.0, x)), min(16.0, max(0.0, y)))
            c.put(px, py, shade(col, factor))

    # crisp edges around the visible skirt
    if y_axis:
        z0 = _ramp_slope_z(direction, 16.0, 0.0)
        z1 = _ramp_slope_z(direction, 16.0, 16.0)
        _draw_face_line(c, (16, 0, z0), (16, 16, z1))
        if direction == "NE":
            _draw_face_line(c, (16, 0, 0), (16, 0, h))
        else:
            _draw_face_line(c, (16, 16, 0), (16, 16, h))
        _draw_face_line(c, (16, 0, 0), (16, 16, 0))
    else:
        z0 = _ramp_slope_z(direction, 0.0, 16.0)
        z1 = _ramp_slope_z(direction, 16.0, 16.0)
        _draw_face_line(c, (0, 16, z0), (16, 16, z1))
        if direction == "NW":
            _draw_face_line(c, (0, 16, 0), (0, 16, h))
        else:
            _draw_face_line(c, (16, 16, 0), (16, 16, h))
        _draw_face_line(c, (0, 16, 0), (16, 16, 0))


def _render_stairs(c: IsoCanvas, kind: str, direction: str) -> None:
    h = RAMP_HEIGHT
    n = STAIR_STEPS
    step_len = 16.0 / n
    y_axis = direction in ("NE", "SW")
    stone = kind == "stone"
    seed = 19 if stone else 29

    if stone:
        def face_fn(u, z):
            return _terrain_stone_face(u, z, seed)

        def top_fn(tx, ty):
            return _terrain_tex_flagstone(tx, ty)
    else:
        def face_fn(u, z):
            return _terrain_wood_face(u, z, seed)

        def top_fn(tx, ty):
            return _terrain_tex_wood_deck(tx, ty)

    def top_fn_swapped(tx, ty):
        return top_fn(ty, tx)

    def step_lines_side_y(y0, y1, z_top):
        _draw_face_line(c, (16, y0, 0), (16, y1, 0))
        _draw_face_line(c, (16, y0, z_top), (16, y1, z_top))
        _draw_face_line(c, (16, y0, 0), (16, y0, z_top))
        _draw_face_line(c, (16, y1, 0), (16, y1, z_top))

    def step_lines_side_x(x0, x1, z_top):
        _draw_face_line(c, (x0, 16, 0), (x1, 16, 0))
        _draw_face_line(c, (x0, 16, z_top), (x1, 16, z_top))
        _draw_face_line(c, (x0, 16, 0), (x0, 16, z_top))
        _draw_face_line(c, (x1, 16, 0), (x1, 16, z_top))

    # world-space slices in painter order (increasing y or increasing x)
    if y_axis:
        for s in range(n):
            y0 = s * step_len
            y1 = y0 + step_len
            z_top = h * (1.0 - y0 / 16.0) if direction == "NE" else h * (y1 / 16.0)
            _draw_left_face(c, y1, 0.0, 16.0, 0.0, z_top, face_fn, FACE_LEFT)
            _draw_right_face(c, 16.0, y0, y1, 0.0, z_top, face_fn, FACE_RIGHT)
            _draw_top_rect(c, 0.0, y0, 16.0, y1, z_top, top_fn, 1.0, wrap=True)
            step_lines_side_y(y0, y1, z_top)
    else:
        for s in range(n):
            x0 = s * step_len
            x1 = x0 + step_len
            z_top = h * (1.0 - x0 / 16.0) if direction == "NW" else h * (x1 / 16.0)
            _draw_right_face(c, x1, 0.0, 16.0, 0.0, z_top, face_fn, FACE_RIGHT)
            _draw_left_face(c, 16.0, x0, x1, 0.0, z_top, face_fn, FACE_LEFT)
            _draw_top_rect(c, x0, 0.0, x1, 16.0, z_top, top_fn_swapped, 1.0, wrap=True)
            step_lines_side_x(x0, x1, z_top)


def render_terrain_ramp(kind: str, direction: str, size=None) -> Image.Image:
    """Render a ramp or staircase tile.

    ``kind`` is one of grass_ramp, dirt_ramp, stone_steps, wood_stairs.
    ``direction`` is the high side the tile ascends toward: NE, NW, SE, SW.
    """
    c = terrain_canvas()
    if kind == "grass_ramp":
        _render_ramp_surface(c, "grass", direction)
    elif kind == "dirt_ramp":
        _render_ramp_surface(c, "dirt", direction)
    elif kind in ("stone_steps", "wood_stairs"):
        _render_stairs(c, "stone" if kind == "stone_steps" else "wood", direction)
    else:
        raise KeyError(f"Unknown ramp kind: {kind!r}")
    return c.img if size is None else c.img.resize(size, resample=Image.NEAREST)


RAMP_TILE_SPECS: list[tuple[str, str, str]] = []
for _rk in ("grass_ramp", "dirt_ramp", "stone_steps", "wood_stairs"):
    for _rd in RAMP_DIRS:
        RAMP_TILE_SPECS.append((f"{_rk}_{_rd}", _rk, _rd))


# ---------------------------------------------------------------------------
# Bridges (wooden plank + stone arch, two iso axes, left/middle/right tiles)
# ---------------------------------------------------------------------------

BRIDGE_TYPES = ("wood", "stone")
BRIDGE_AXES = ("NE_SW", "NW_SE")
BRIDGE_SEGMENTS = ("left_end", "middle", "right_end")
BRIDGE_DECK_Z = {"wood": 3.0, "stone": 4.0}
BRIDGE_STRIP = (3.0, 13.0)
BRIDGE_ARCH_HALF = 6.0
BRIDGE_ARCH_SPRING = 0.8
BRIDGE_PARAPET_H = 1.7


def _bridge_profile(axis: str, segment: str, deck: float) -> tuple[float, float]:
    """Linear deck height z = A + B * along (along = y on NE_SW, x on NW_SE)."""
    if segment == "middle":
        return deck, 0.0
    if axis == "NE_SW":
        if segment == "left_end":
            return deck, -deck / 16.0
        return 0.0, deck / 16.0
    if segment == "left_end":
        return 0.0, deck / 16.0
    return deck, -deck / 16.0


def _draw_bridge_strip_top(c: IsoCanvas, axis: str, cross0: float, cross1: float,
                           A: float, B: float, color_fn, factor: float = 1.0):
    for py in range(T_H):
        syr = (py + 0.5) / T_ZOOM - T_ORIGIN[1]
        for px in range(T_W):
            sxr = (px + 0.5) / T_ZOOM - T_ORIGIN[0]
            y0 = syr - sxr * 0.5
            x0 = sxr + y0
            denom = 1.0 - B
            if abs(denom) < 1e-9:
                continue
            z = (A + B * (y0 if axis == "NE_SW" else x0)) / denom
            x = x0 + z
            y = y0 + z
            cross = x if axis == "NE_SW" else y
            along = y if axis == "NE_SW" else x
            if cross0 - 1e-6 <= cross < cross1 - 1e-6 and -1e-6 <= along < 16.0 - 1e-6:
                col = color_fn(cross, along, z)
                if col is not None:
                    c.put(px, py, shade(col, factor) if factor != 1.0 else col)


def _draw_bridge_cross_face(c: IsoCanvas, axis: str, cross: float,
                            lo_fn, hi_fn, color_fn, factor: float = 1.0):
    for py in range(T_H):
        syr = (py + 0.5) / T_ZOOM - T_ORIGIN[1]
        for px in range(T_W):
            sxr = (px + 0.5) / T_ZOOM - T_ORIGIN[0]
            if axis == "NE_SW":
                along = cross - sxr
                z = (cross + along) * 0.5 - syr
            else:
                along = sxr + cross
                z = (along + cross) * 0.5 - syr
            if not (-1e-6 <= along <= 16.0 + 1e-6):
                continue
            a = max(0.0, min(16.0, along))
            zlo = lo_fn(a)
            zhi = hi_fn(a)
            if zlo - 1e-6 <= z <= zhi + 1e-6:
                col = color_fn(a, z, zlo, zhi)
                if col is not None:
                    c.put(px, py, shade(col, factor) if factor != 1.0 else col)


def _bridge_wood_top(cross, along, z):
    s0, s1 = BRIDGE_STRIP
    if cross < s0 + 1.0 or cross > s1 - 1.0:
        if cross < s0 + 0.24 or cross > s1 - 0.24:
            return shade(T_WOOD[0], 0.88)
        n = _thash(int(along * 2.0) % 16, 3, 11, 2)
        if n > 0.76:
            return T_WOOD[3]
        if n < 0.22:
            return T_WOOD[1]
        return T_WOOD[2]
    return _terrain_tex_wood_deck(cross, along)


def _bridge_wood_fascia(along, z, zlo, zhi):
    if zhi - z < 0.16:
        return T_WOOD[0]
    if z - zlo < 0.16:
        return shade(T_WOOD[0], 0.80)
    g = _thash(int(along * 2.5) % 16, int(z * 3.0) % 8, 5, 7)
    if g > 0.82:
        return T_WOOD[3]
    if g < 0.18:
        return T_WOOD[1]
    return T_WOOD[2]


def _bridge_rail_top(cross, along, z):
    g = _thash(int(along * 2.5) % 16, int(cross * 2.0) % 16, 9, 4)
    if g > 0.8:
        return T_WOOD_PALE[4]
    return T_WOOD_PALE[3]


def _bridge_rail_side(u, z, zlo, zhi):
    if zhi - z < 0.16:
        return T_WOOD_PALE[2]
    if z - zlo < 0.14:
        return shade(T_WOOD[0], 0.82)
    g = _thash(int(u * 2.5) % 16, int(z * 3.0) % 8, 13, 6)
    if g > 0.78:
        return T_WOOD[3]
    if g < 0.20:
        return T_WOOD[1]
    return T_WOOD[2]


def _bridge_post_box(c: IsoCanvas, axis: str, cross_c: float, along_c: float,
                     z0: float, z1: float, half: float = 0.8, pile: bool = False):
    if axis == "NE_SW":
        cx, cy = cross_c, along_c
    else:
        cx, cy = along_c, cross_c
    x0, x1, y0, y1 = cx - half, cx + half, cy - half, cy + half
    if pile:
        top_fn = lambda u, v: shade(T_WOOD_WEATHERED[2], 0.92)
        left_fn = lambda u, z: T_WOOD_WEATHERED[2] if int(z * 3) % 2 else T_WOOD_WEATHERED[1]
        right_fn = lambda v, z: T_WOOD_WEATHERED[1] if int(z * 3) % 3 else T_WOOD_WEATHERED[0]
    else:
        top_fn = lambda u, v: T_WOOD_PALE[4] if ((int(u * 3) + int(v * 3)) % 3 == 0) else T_WOOD_PALE[3]
        left_fn = lambda u, z: T_WOOD[3] if int(z * 3) % 3 else T_WOOD[2]
        right_fn = lambda v, z: T_WOOD[2] if int(z * 3) % 2 else T_WOOD[1]
    _draw_box_faces(c, x0, y0, x1, y1, z0, z1, top_fn, left_fn, right_fn,
                    top_factor=1.0, left_factor=FACE_LEFT, right_factor=FACE_RIGHT)
    # crisp vertical silhouette edges
    _draw_face_line(c, (x1, y1, z0), (x1, y1, z1))
    _draw_face_line(c, (x1, y0, z0), (x1, y0, z1))
    _draw_face_line(c, (x0, y1, z0), (x0, y1, z1))
    if not pile:
        _draw_face_line(c, (x0, y0, z1), (x1, y0, z1))
        _draw_face_line(c, (x0, y0, z1), (x0, y1, z1))


def _draw_rail_bar(c: IsoCanvas, axis: str, r0: float, r1: float, A: float, B: float,
                   off: float, height: float):
    topA = A + off + height
    _draw_bridge_strip_top(c, axis, r0, r1, topA, B, _bridge_rail_top, 1.0)
    lo_fn = lambda a: A + B * a + off
    hi_fn = lambda a: A + B * a + off + height
    factor = FACE_RIGHT if axis == "NE_SW" else FACE_LEFT
    _draw_bridge_cross_face(c, axis, r1, lo_fn, hi_fn, _bridge_rail_side, factor)
    # dark top line along the visible edge
    if axis == "NE_SW":
        _draw_face_line(c, (r1, 0, topA), (r1, 16, topA + B * 16))
    else:
        _draw_face_line(c, (0, r1, topA), (16, r1, topA + B * 16))


def _bridge_arch_z(along: float, deck: float):
    w = BRIDGE_ARCH_HALF
    if abs(along - 8.0) > w + 1e-9:
        return None
    arch_top = deck - 0.9
    spring = BRIDGE_ARCH_SPRING
    rise = arch_top - spring
    radius = (w * w + rise * rise) / (2.0 * rise)
    zc = arch_top - radius
    dx = along - 8.0
    return zc + math.sqrt(max(0.0, radius * radius - dx * dx))


def _bridge_stone_block(u, z, seed=0):
    rh, cw = 2.2, 4.6
    row = int(math.floor(z / rh))
    off = (row & 1) * cw * 0.5
    col = int(math.floor((u + off) / cw))
    fu = (u + off) / cw - col
    fz = z / rh - row
    rnd = _thash(col % 8, row % 8, seed, 23)
    FL = T_FLAG
    if fu < 0.065 or fu > 0.935 or fz < 0.12 or fz > 0.88:
        return shade(FL[0], 0.68)
    if fz < 0.28:
        colr = FL[4] if rnd > 0.6 else FL[3]
    elif fz < 0.62:
        colr = FL[3] if rnd > 0.45 else FL[2]
    elif fz > 0.80:
        colr = FL[1]
    else:
        colr = FL[2]
    if rnd > 0.90 and 0.25 < fu < 0.66 and 0.30 < fz < 0.62:
        colr = FL[4]
    return colr


def _bridge_stone_wall_color(along, z, lo, hi, deck, has_arch, seed=37):
    if has_arch:
        arch = _bridge_arch_z(along, deck)
        if arch is not None and z < arch - 0.02:
            return None
        if arch is not None and arch - 0.02 <= z <= arch + 0.90:
            arch_top = deck - 0.9
            spring = BRIDGE_ARCH_SPRING
            rise = arch_top - spring
            w = BRIDGE_ARCH_HALF
            radius = (w * w + rise * rise) / (2.0 * rise)
            zc = arch_top - radius
            ang = math.atan2(z - zc, along - 8.0)
            joint = (ang * 9.0) % 1.0
            if z - arch < 0.20:
                return shade(T_FLAG[0], 0.66)
            if joint < 0.14 or joint > 0.90:
                return shade(T_FLAG[1], 0.88)
            if z > arch + 0.62:
                return shade(T_FLAG[2], 0.96)
            return T_FLAG[4] if joint < 0.5 else T_FLAG[3]
    # waterline damp / moss at the bottom
    col = _bridge_stone_block(along, z, seed)
    if z < 0.55:
        col = shade(col, 0.78)
        if (int(along * 3) + int(z * 4)) % 5 == 0:
            col = shade(T_GRASS[1], 0.92)
    elif z < 1.0 and _periodic_hash(along, z, 16, 5, 9) > 0.86:
        col = shade(T_GRASS[2], 0.95)
    return col


def _bridge_stone_parapet_face(along, z, lo, hi):
    col = _bridge_stone_block(along, z, 41)
    if hi - z < 0.18:
        return T_FLAG[4]
    if z - lo < 0.16:
        return shade(T_FLAG[0], 0.76)
    return col


def _bridge_stone_top(cross, along, z):
    col = _terrain_tex_flagstone(cross, along)
    return col


def _render_bridge_wood(c: IsoCanvas, axis: str, segment: str) -> None:
    deck = BRIDGE_DECK_Z["wood"]
    A, B = _bridge_profile(axis, segment, deck)
    s0, s1 = BRIDGE_STRIP
    z_at = lambda a: A + B * a

    # support piles for middle spans (behind the fascia)
    if segment == "middle":
        for along_c in (4.4, 11.6):
            for cross_c in (4.0, 12.0):
                _bridge_post_box(c, axis, cross_c, along_c, 0.0, deck - 0.85, half=0.72, pile=True)

    # far rail (behind deck)
    for side_cross in (3.55,):
        for along_c in (4.2, 11.8) if segment == "middle" else (3.0, 11.5):
            _bridge_post_box(c, axis, side_cross, along_c, z_at(along_c) - 0.1, z_at(along_c) + 3.4)
        _draw_rail_bar(c, axis, side_cross - 0.45, side_cross + 0.45, A, B, 0.9, 0.65)
        _draw_rail_bar(c, axis, side_cross - 0.45, side_cross + 0.45, A, B, 2.25, 0.75)

    # deck top + visible side fascia
    _draw_bridge_strip_top(c, axis, s0, s1, A, B, _bridge_wood_top, 1.0)
    lo_fn = lambda a: max(0.0, A + B * a - 0.85)
    hi_fn = lambda a: A + B * a
    factor = FACE_RIGHT if axis == "NE_SW" else FACE_LEFT
    _draw_bridge_cross_face(c, axis, s1, lo_fn, hi_fn, _bridge_wood_fascia, factor)
    if axis == "NE_SW":
        _draw_face_line(c, (s1, 0, max(0.0, A - 0.85)), (s1, 16, max(0.0, A + B * 16 - 0.85)))
    else:
        _draw_face_line(c, (0, s1, max(0.0, A - 0.85)), (16, s1, max(0.0, A + B * 16 - 0.85)))

    # near rail (in front)
    side_cross = 12.45
    for along_c in (4.2, 11.8) if segment == "middle" else (3.0, 11.5):
        _bridge_post_box(c, axis, side_cross, along_c, z_at(along_c) - 0.1, z_at(along_c) + 3.4)
    _draw_rail_bar(c, axis, side_cross - 0.45, side_cross + 0.45, A, B, 0.9, 0.65)
    _draw_rail_bar(c, axis, side_cross - 0.45, side_cross + 0.45, A, B, 2.25, 0.75)

    # dark outline along deck top edge of the near beam
    if axis == "NE_SW":
        _draw_face_line(c, (s0 + 0.24, 0, z_at(0)), (s0 + 0.24, 16, z_at(16)))
        _draw_face_line(c, (s1 - 0.24, 0, z_at(0)), (s1 - 0.24, 16, z_at(16)))
    else:
        _draw_face_line(c, (0, s0 + 0.24, z_at(0)), (16, s0 + 0.24, z_at(16)))
        _draw_face_line(c, (0, s1 - 0.24, z_at(0)), (16, s1 - 0.24, z_at(16)))


def _render_bridge_stone(c: IsoCanvas, axis: str, segment: str) -> None:
    deck = BRIDGE_DECK_Z["stone"]
    A, B = _bridge_profile(axis, segment, deck)
    s0, s1 = BRIDGE_STRIP
    pw = 1.3
    far0, far1 = s0, s0 + pw
    near0, near1 = s1 - pw, s1
    walk0, walk1 = far1, near0
    z_at = lambda a: A + B * a
    factor_cross = FACE_RIGHT if axis == "NE_SW" else FACE_LEFT
    has_arch = segment == "middle"

    # far parapet inner face + cap
    def far_lo(a):
        return z_at(a)

    def far_hi(a):
        return z_at(a) + BRIDGE_PARAPET_H

    _draw_bridge_cross_face(c, axis, far1, far_lo, far_hi, _bridge_stone_parapet_face, factor_cross)
    _draw_bridge_strip_top(c, axis, far0, far1, A + BRIDGE_PARAPET_H, B, _bridge_stone_top, 1.0)
    if axis == "NE_SW":
        _draw_face_line(c, (far1, 0, far_hi(0)), (far1, 16, far_hi(16)))
        _draw_face_line(c, (far0, 0, A + BRIDGE_PARAPET_H), (far0, 16, A + B * 16 + BRIDGE_PARAPET_H))
    else:
        _draw_face_line(c, (0, far1, far_hi(0)), (16, far1, far_hi(16)))
        _draw_face_line(c, (0, far0, A + BRIDGE_PARAPET_H), (16, far0, A + B * 16 + BRIDGE_PARAPET_H))

    # walkway top
    def walk_top(cross, along, z):
        col = _bridge_stone_top(cross, along, z)
        # darker curb line along the walkway edges
        if cross < walk0 + 0.25 or cross > walk1 - 0.25:
            return shade(col, 0.84)
        return col

    _draw_bridge_strip_top(c, axis, walk0, walk1, A, B, walk_top, 1.0)

    # near side elevation (arch/spandrel + outer face of parapet)
    def near_lo(a):
        return 0.0

    def near_hi(a):
        return z_at(a) + BRIDGE_PARAPET_H

    _draw_bridge_cross_face(
        c, axis, near1, near_lo, near_hi,
        lambda a, z, lo, hi: _bridge_stone_wall_color(a, z, lo, hi, deck, has_arch),
        factor_cross,
    )
    # near parapet cap
    _draw_bridge_strip_top(c, axis, near0, near1, A + BRIDGE_PARAPET_H, B, _bridge_stone_top, 1.0)
    if axis == "NE_SW":
        _draw_face_line(c, (near1, 0, near_hi(0)), (near1, 16, near_hi(16)))
        _draw_face_line(c, (near0, 0, near_hi(0)), (near0, 16, near_hi(16)))
    else:
        _draw_face_line(c, (0, near1, near_hi(0)), (16, near1, near_hi(16)))
        _draw_face_line(c, (0, near0, near_hi(0)), (16, near0, near_hi(16)))

    # arch opening outline
    if has_arch:
        steps = 28
        pts = []
        for k in range(steps + 1):
            a = 2.0 + 12.0 * k / steps
            az = _bridge_arch_z(a, deck)
            if az is None:
                continue
            if axis == "NE_SW":
                pts.append((near1, a, az))
            else:
                pts.append((a, near1, az))
        for p0, p1 in zip(pts, pts[1:]):
            _draw_face_line(c, p0, p1)
        sp = BRIDGE_ARCH_SPRING
        if axis == "NE_SW":
            _draw_face_line(c, (near1, 2.0, 0.0), (near1, 2.0, sp))
            _draw_face_line(c, (near1, 14.0, 0.0), (near1, 14.0, sp))
        else:
            _draw_face_line(c, (2.0, near1, 0.0), (2.0, near1, sp))
            _draw_face_line(c, (14.0, near1, 0.0), (14.0, near1, sp))


def render_terrain_bridge(kind: str, axis: str, segment: str, size=None) -> Image.Image:
    """Render one bridge tile: kind in {wood, stone}, axis NE_SW/NW_SE, segment left_end/middle/right_end."""
    c = terrain_canvas()
    if kind == "wood":
        _render_bridge_wood(c, axis, segment)
    elif kind == "stone":
        _render_bridge_stone(c, axis, segment)
    else:
        raise KeyError(f"Unknown bridge kind: {kind!r}")
    return c.img if size is None else c.img.resize(size, resample=Image.NEAREST)


BRIDGE_TILE_SPECS: list[tuple[str, str, str, str]] = []
for _bt in BRIDGE_TYPES:
    for _ba in BRIDGE_AXES:
        for _bs in BRIDGE_SEGMENTS:
            BRIDGE_TILE_SPECS.append((f"bridge_{_bt}_{_ba}_{_bs}", _bt, _ba, _bs))


# ---------------------------------------------------------------------------
# 16-tile cardinal auto-tile fences / low walls / hedges
#   bit order: N=1 (-y), E=2 (+x), S=4 (+y), W=8 (-x)
# ---------------------------------------------------------------------------

FENCE_SETS = ("fence_wood", "wall_stone", "hedge")
FENCE_MASKS = tuple(range(16))
FENCE_BITS = (("N", FENCE_N), ("E", FENCE_E), ("S", FENCE_S), ("W", FENCE_W))
FENCE_OUTLINE = OUTLINE


def _fence_box(c: IsoCanvas, x0, y0, x1, y1, z0, z1, top_fn, left_fn, right_fn,
               *, top_factor=1.0, outline_top=True, outline_bottom=True,
               outline_inner_vertical=False, along_y=True):
    _draw_box_faces(c, x0, y0, x1, y1, z0, z1, top_fn, left_fn, right_fn,
                    top_factor=top_factor, left_factor=FACE_LEFT, right_factor=FACE_RIGHT)
    # clean silhouette edges along the long faces (skip tile-boundary end caps)
    if along_y:
        if outline_bottom:
            _draw_face_line(c, (x1, y0, z0), (x1, y1, z0), FENCE_OUTLINE)
            _draw_face_line(c, (x0, y1, z0), (x1, y1, z0), FENCE_OUTLINE)
        if outline_top:
            _draw_face_line(c, (x1, y0, z1), (x1, y1, z1), FENCE_OUTLINE)
            _draw_face_line(c, (x0, y1, z1), (x1, y1, z1), FENCE_OUTLINE)
    else:
        if outline_bottom:
            _draw_face_line(c, (x0, y1, z0), (x1, y1, z0), FENCE_OUTLINE)
            _draw_face_line(c, (x1, y0, z0), (x1, y1, z0), FENCE_OUTLINE)
        if outline_top:
            _draw_face_line(c, (x0, y1, z1), (x1, y1, z1), FENCE_OUTLINE)
            _draw_face_line(c, (x1, y0, z1), (x1, y1, z1), FENCE_OUTLINE)
    if outline_inner_vertical:
        _draw_face_line(c, (x1, y1, z0), (x1, y1, z1), FENCE_OUTLINE)
        _draw_face_line(c, (x0, y1, z0), (x0, y1, z1), FENCE_OUTLINE)
        _draw_face_line(c, (x1, y0, z0), (x1, y0, z1), FENCE_OUTLINE)


# -- wooden post-and-rail fence --------------------------------------------

_FENCE_TOP_FN = lambda u, v: (T_WOOD_PALE[4] if _thash(int(u * 4) % 16, int(v * 4) % 16, 3, 1) > 0.62
                              else T_WOOD_PALE[3])
_FENCE_LEFT_FN = lambda u, z: (T_WOOD[3] if int(z * 3) % 3 else T_WOOD[2])
_FENCE_RIGHT_FN = lambda v, z: (T_WOOD[2] if int(z * 3) % 2 else T_WOOD[1])


def _fence_wood_post(c: IsoCanvas, cx: float, cy: float, half: float = 0.85, height: float = 3.5):
    x0, x1, y0, y1 = cx - half, cx + half, cy - half, cy + half
    _draw_box_faces(c, x0, y0, x1, y1, 0.0, height, _FENCE_TOP_FN, _FENCE_LEFT_FN, _FENCE_RIGHT_FN,
                    top_factor=1.0, left_factor=FACE_LEFT, right_factor=FACE_RIGHT)
    # crisp silhouette outline on the post
    _draw_face_line(c, (x1, y1, 0.0), (x1, y1, height), FENCE_OUTLINE)
    _draw_face_line(c, (x1, y0, 0.0), (x1, y0, height), FENCE_OUTLINE)
    _draw_face_line(c, (x0, y1, 0.0), (x0, y1, height), FENCE_OUTLINE)
    _draw_face_line(c, (x0, y1, height), (x1, y1, height), FENCE_OUTLINE)
    _draw_face_line(c, (x1, y0, height), (x1, y1, height), FENCE_OUTLINE)
    _draw_face_line(c, (x0, y1, height), (x0, y0, height), FENCE_OUTLINE)
    _draw_face_line(c, (x1, y0, 0.0), (x1, y1, 0.0), FENCE_OUTLINE)
    _draw_face_line(c, (x0, y1, 0.0), (x1, y1, 0.0), FENCE_OUTLINE)


def _fence_wood_rail(c: IsoCanvas, x0, y0, x1, y1, z0, z1, along_y: bool):
    _fence_box(c, x0, y0, x1, y1, z0, z1,
               lambda u, v: (T_WOOD_PALE[4] if _thash(int(u * 3) % 16, int(v * 3) % 16, 5, 2) > 0.72
                             else T_WOOD_PALE[3]),
               lambda u, z: (T_WOOD[3] if int(z * 3) % 2 else T_WOOD[2]),
               lambda v, z: (T_WOOD[2] if int(z * 3) % 3 else T_WOOD[1]),
               along_y=along_y, outline_top=True, outline_bottom=False)


def _render_fence_wood(c: IsoCanvas, mask: int) -> None:
    post_half = 0.85
    rh = 0.33
    rails = ((0.95, 1.55), (2.35, 3.05))
    # N (-y) and W (-x) are behind the center post
    if mask & FENCE_N:
        for z0, z1 in rails:
            _fence_wood_rail(c, 8.0 - rh, 0.0, 8.0 + rh, 8.0 - post_half + 0.25, z0, z1, along_y=True)
    if mask & FENCE_W:
        for z0, z1 in rails:
            _fence_wood_rail(c, 0.0, 8.0 - rh, 8.0 - post_half + 0.25, 8.0 + rh, z0, z1, along_y=False)
    # center post
    _fence_wood_post(c, 8.0, 8.0, half=post_half, height=3.5)
    # S (+y) and E (+x) are in front of the post
    if mask & FENCE_S:
        for z0, z1 in rails:
            _fence_wood_rail(c, 8.0 - rh, 8.0 + post_half - 0.25, 8.0 + rh, 16.0, z0, z1, along_y=True)
    if mask & FENCE_E:
        for z0, z1 in rails:
            _fence_wood_rail(c, 8.0 + post_half - 0.25, 8.0 - rh, 16.0, 8.0 + rh, z0, z1, along_y=False)


# -- stone low wall ---------------------------------------------------------

def _low_wall_block(u, z, seed=0):
    rh, cw = 1.45, 3.3
    row = int(math.floor(z / rh))
    off = (row & 1) * cw * 0.5
    col = int(math.floor((u + off) / cw))
    fu = (u + off) / cw - col
    fz = z / rh - row
    rnd = _thash(col % 8, row % 8, seed, 31)
    FL = T_FLAG
    if fu < 0.07 or fu > 0.93 or fz < 0.13 or fz > 0.87:
        return shade(FL[0], 0.66)
    if fz < 0.30:
        colr = FL[4] if rnd > 0.58 else FL[3]
    elif fz < 0.62:
        colr = FL[3] if rnd > 0.45 else FL[2]
    elif fz > 0.80:
        colr = FL[1]
    else:
        colr = FL[2]
    if rnd > 0.88 and 0.25 < fu < 0.68 and 0.30 < fz < 0.62:
        colr = FL[4]
    if z < 0.35 and (int(u * 3) + row) % 4 == 0:
        colr = shade(T_GRASS[1], 0.95)
    return colr


def _wall_top_fn(u, v):
    col = _terrain_tex_flagstone(u, v)
    if _periodic_hash(u, v, 14, 83, 5) > 0.86:
        col = T_FLAG[4]
    return col


def _fence_wall_box(c: IsoCanvas, x0, y0, x1, y1, z0, z1, along_y: bool):
    _fence_box(c, x0, y0, x1, y1, z0, z1,
               _wall_top_fn,
               lambda u, z: _low_wall_block(u, z, 33),
               lambda v, z: _low_wall_block(v, z, 33),
               along_y=along_y, outline_top=True, outline_bottom=True)


def _render_wall_stone(c: IsoCanvas, mask: int) -> None:
    hw = 1.25
    seg_h = 2.35
    pil_half = 1.68
    pil_h = 2.85
    if mask & FENCE_N:
        _fence_wall_box(c, 8.0 - hw, 0.0, 8.0 + hw, 9.0, 0.0, seg_h, along_y=True)
    if mask & FENCE_W:
        _fence_wall_box(c, 0.0, 8.0 - hw, 9.0, 8.0 + hw, 0.0, seg_h, along_y=False)
    # center pillar
    _fence_box(c, 8.0 - pil_half, 8.0 - pil_half, 8.0 + pil_half, 8.0 + pil_half, 0.0, pil_h,
               _wall_top_fn,
               lambda u, z: _low_wall_block(u, z, 35),
               lambda v, z: _low_wall_block(v, z, 35),
               along_y=True, outline_top=True, outline_bottom=True,
               outline_inner_vertical=True)
    if mask & FENCE_S:
        _fence_wall_box(c, 8.0 - hw, 7.0, 8.0 + hw, 16.0, 0.0, seg_h, along_y=True)
    if mask & FENCE_E:
        _fence_wall_box(c, 7.0, 8.0 - hw, 16.0, 8.0 + hw, 0.0, seg_h, along_y=False)


# -- trimmed hedge ----------------------------------------------------------

def _hedge_top_color(u, v):
    n = _periodic_noise(u, v, 4.0, 71)
    h = _periodic_hash(u, v, 18, 73, 5)
    H = T_HEDGE
    if h > 0.945:
        return T_GRASS[4]
    if h > 0.82:
        return H[4]
    if n > 0.64:
        return H[3]
    if n > 0.36:
        return H[2]
    if n > 0.16:
        return H[1]
    return H[0]


def _hedge_side_color(u, z, seed=0):
    h = _thash(int(u * 2.0) % 16, int(z * 2.0) % 16, 75 + seed, 3)
    n = _periodic_noise(u, z * 2.0, 4.0, 77)
    H = T_HEDGE
    if h > 0.93:
        return T_GRASS[3] if n > 0.5 else H[4]
    if h > 0.78:
        return H[3]
    if n > 0.62:
        return H[2]
    if n > 0.34:
        return H[1]
    return H[0]


def _hedge_box(c: IsoCanvas, x0, y0, x1, y1, z0, z1, along_y: bool, seed: int = 0):
    _fence_box(c, x0, y0, x1, y1, z0, z1,
               _hedge_top_color,
               lambda u, z: _hedge_side_color(u, z, seed),
               lambda v, z: _hedge_side_color(v, z, seed + 1),
               along_y=along_y, outline_top=True, outline_bottom=True)
    # leafy silhouette nubs: brighten pixels already on the top silhouette edge
    # so the hedge looks clipped/organic without detached floating pixels
    for py in range(1, T_H - 1):
        for px in range(1, T_W - 1):
            if c.img.getpixel((px, py))[3] == 0:
                continue
            above = c.img.getpixel((px, py - 1))[3] == 0
            right = c.img.getpixel((px + 1, py))[3] == 0
            if above and ((px * 3 + py * 5 + seed) % 7 == 0):
                c.put(px, py, T_HEDGE[4])
            elif right and ((px * 5 + py * 3 + seed) % 9 == 0):
                c.put(px - 1, py, T_HEDGE[3])


def _render_hedge(c: IsoCanvas, mask: int) -> None:
    hw = 1.45
    seg_h = 2.7
    bush_half = 1.88
    bush_h = 3.3
    if mask & FENCE_N:
        _hedge_box(c, 8.0 - hw, 0.0, 8.0 + hw, 9.4, 0.0, seg_h, along_y=True, seed=51)
    if mask & FENCE_W:
        _hedge_box(c, 0.0, 8.0 - hw, 9.4, 8.0 + hw, 0.0, seg_h, along_y=False, seed=53)
    _hedge_box(c, 8.0 - bush_half, 8.0 - bush_half, 8.0 + bush_half, 8.0 + bush_half,
               0.0, bush_h, along_y=True, seed=55)
    # re-outline the center bush silhouette over overlapping connectors
    _draw_face_line(c, (8.0 + bush_half, 8.0 + bush_half, 0.0),
                    (8.0 + bush_half, 8.0 + bush_half, bush_h), FENCE_OUTLINE)
    _draw_face_line(c, (8.0 - bush_half, 8.0 + bush_half, 0.0),
                    (8.0 - bush_half, 8.0 + bush_half, bush_h), FENCE_OUTLINE)
    if mask & FENCE_S:
        _hedge_box(c, 8.0 - hw, 6.6, 8.0 + hw, 16.0, 0.0, seg_h, along_y=True, seed=57)
    if mask & FENCE_E:
        _hedge_box(c, 6.6, 8.0 - hw, 16.0, 8.0 + hw, 0.0, seg_h, along_y=False, seed=59)


def render_terrain_fence(fence_set: str, mask: int, size=None) -> Image.Image:
    """Render one of the 16 cardinal-bitmask tiles for fence_wood / wall_stone / hedge."""
    c = terrain_canvas()
    if fence_set == "fence_wood":
        _render_fence_wood(c, mask)
    elif fence_set == "wall_stone":
        _render_wall_stone(c, mask)
    elif fence_set == "hedge":
        _render_hedge(c, mask)
    else:
        raise KeyError(f"Unknown fence set: {fence_set!r}")
    return c.img if size is None else c.img.resize(size, resample=Image.NEAREST)


FENCE_TILE_SPECS: list[tuple[str, str, int]] = []
for _fs in FENCE_SETS:
    _prefix = {"fence_wood": "fence_wood", "wall_stone": "wall_stone", "hedge": "hedge"}[_fs]
    for _m in FENCE_MASKS:
        FENCE_TILE_SPECS.append((f"{_prefix}_{_m:02d}", _fs, _m))


# ---------------------------------------------------------------------------
# Terrain pack export, contact sheets, demos and Godot-friendly manifest
# ---------------------------------------------------------------------------

TERRAIN_DIR_NAMES = ("base", "transitions", "cliffs", "ramps", "bridges", "fences")
TERRAIN_CANVAS_SIZE = (T_W, T_H)
TERRAIN_GRID_META = {
    "projection": {
        "screen_x": "x - y",
        "screen_y": "(x + y) / 2 - z",
        "world_units_per_tile": T_TILE,
        "zoom": T_ZOOM,
        "origin_world": [T_ORIGIN[0], T_ORIGIN[1]],
    },
    "canvas": {"width": T_W, "height": T_H, "format": "RGBA", "resampling": "nearest"},
    "diamond": {
        "width": 64, "height": 32,
        "top": [32, 40], "right": [64, 56], "bottom": [32, 72], "left": [0, 56],
    },
    "anchor": {
        "mode": "top_diamond",
        "pixel": [T_ANCHOR[0], T_ANCHOR[1]],
        "world": [T_ORIGIN[0], T_ORIGIN[1]],
        "note": "Every terrain tile shares the same 64x96 canvas and top-diamond "
                "anchor at (32, 40); place tiles on the same 32x16-iso-step grid.",
    },
    "godot": {
        "tile_shape": "isometric",
        "tile_layout": "diamond_down",
        "texture_region_size": [T_W, T_H],
        "tile_size": [64, 32],
        "tile_offset_axis": "horizontal",
        "y_sort_origin": [32, 56],
        "usage": "Create a TileSetAtlasSource per folder or per 64x96 texture with a "
                 "64x96 region; use a 64x32 isometric TileMapLayer grid and offset "
                 "tiles by the shared top-diamond anchor (32, 40).",
    },
}


def _terrain_scene(w: int, h: int, layer_fn, origin=(150, 30), bg=(62, 84, 108, 255)) -> Image.Image:
    """Compose an isometric terrain demo scene with standard painter ordering."""
    width = origin[0] + (w + h) * 16 + 110
    height = origin[1] + (w + h) * 8 + 120
    img = Image.new("RGBA", (width, height), bg)
    order = sorted(((i, j) for j in range(h) for i in range(w)),
                   key=lambda ij: (ij[0] + ij[1], ij[1]))
    for i, j in order:
        x = origin[0] + (i - j) * 32 - 32
        y = origin[1] + (i + j) * 16 - 40
        layers = layer_fn(i, j)
        if layers is None:
            continue
        if isinstance(layers, Image.Image):
            layers = [layers]
        for layer in layers:
            if layer is not None:
                img.alpha_composite(layer, (x, y))
    return img


def _blob_occ_mask(occ, i: int, j: int) -> int:
    nbrs = []
    for dx, dy in ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)):
        nbrs.append((i + dx, j + dy) in occ)
    return blob_mask_for_neighbors(nbrs)


def _fence_occ_mask(occ, i: int, j: int) -> int:
    m = 0
    if (i, j - 1) in occ:
        m |= FENCE_N
    if (i + 1, j) in occ:
        m |= FENCE_E
    if (i, j + 1) in occ:
        m |= FENCE_S
    if (i - 1, j) in occ:
        m |= FENCE_W
    return m


def _grass_var(i: int, j: int, salt: int = 0):
    k = ((i * 73856093) ^ (j * 19349663) ^ (salt * 83492791)) % 37
    return {
        0: "grass_clover", 4: "grass_wildflowers", 8: "grass_pebbles",
        12: "grass_tufts", 16: "grass_worn",
    }.get(k, "grass_base")


def _terrain_demo_meadow(imgs: dict) -> Image.Image:
    w, h = 16, 13
    water = {(i, j) for j in (3, 4, 5) for i in range(8, 15)
             if ((i - 11) / 2.6) ** 2 + ((j - 4) / 1.5) ** 2 <= 1.05}
    sand = {(i, j) for j in range(2, 7) for i in range(7, 16)
            if ((i - 11) / 3.6) ** 2 + ((j - 4) / 1.9) ** 2 <= 1.0} - water
    sand_occ = water | sand
    puddle = {(3, 3), (4, 3)}
    path = {(i, 7) for i in range(0, 12)} | {(11, 0), (11, 1)}
    soil = {(i, j) for j in range(9, 12) for i in range(2, 6)}
    fence_cells = {(i, j) for j in range(8, 13) for i in range(1, 7)
                   if i in (1, 6) or j in (8, 12)}
    hedge_cells = {(4, 6), (5, 6), (6, 6)}
    wall_cells = {(14, 8), (14, 9), (14, 10), (14, 11)}
    bridge_col = 11
    bridge_rows = {6: "left_end", 5: "middle", 4: "middle", 3: "middle", 2: "right_end"}

    base_map = imgs["base"]
    blob_map = imgs["blob"]

    def layer(i, j):
        layers = []
        if (i, j) in water:
            m = _blob_occ_mask(water, i, j)
            layers.append(blob_map[("water_shore_over_sand", m)])
        elif (i, j) in sand:
            m = _blob_occ_mask(sand_occ, i, j)
            layers.append(blob_map[("sand_shore_over_grass", m)])
        elif (i, j) in puddle:
            m = _blob_occ_mask(puddle, i, j)
            layers.append(blob_map[("water_shore_over_grass", m)])
        elif (i, j) in path:
            m = _blob_occ_mask(path, i, j)
            layers.append(blob_map[("dirt_path_over_grass", m)])
        elif (i, j) in soil:
            m = _blob_occ_mask(soil, i, j)
            layers.append(blob_map[("plowed_soil_over_grass", m)])
        else:
            layers.append(base_map[_grass_var(i, j)])
        if i == bridge_col and j in bridge_rows:
            layers.append(imgs["bridge"][("wood", "NE_SW", bridge_rows[j])])
        if (i, j) in fence_cells:
            layers.append(imgs["fence"][("fence_wood", _fence_occ_mask(fence_cells, i, j))])
        elif (i, j) in hedge_cells:
            layers.append(imgs["fence"][("hedge", _fence_occ_mask(hedge_cells, i, j))])
        elif (i, j) in wall_cells:
            layers.append(imgs["fence"][("wall_stone", _fence_occ_mask(wall_cells, i, j))])
        return layers

    return _terrain_scene(w, h, layer, origin=(180, 36), bg=(66, 88, 112, 255))


def _terrain_demo_cliffs(imgs: dict) -> Image.Image:
    w, h = 17, 14
    high1 = {(i, j) for j in range(2, 8) for i in range(2, 8)}
    high2 = {(i, j) for j in range(3, 6) for i in range(11, 14)}
    # ramps / stairs replace the low cliff-wall tiles on the front sides
    special = {
        (2, 8): ("grass_ramp", "NE"),
        (6, 8): ("dirt_ramp", "NE"),
        (8, 3): ("stone_steps", "NW"),
        (8, 6): ("wood_stairs", "NW"),
    }
    base_map = imgs["base"]
    cliff_map = imgs["cliff"]
    ramp_map = imgs["ramp"]

    def layer(i, j):
        if (i, j) in high1:
            return cliff_map[("top", 1)]
        if (i, j) in high2:
            return cliff_map[("top", 2)]
        if (i, j) in special:
            k, d = special[(i, j)]
            return ramp_map[(k, d)]
        layers = [base_map[_grass_var(i, j, 3)]]
        # system B: low tile in front of a plateau draws the visible cliff face
        if (i, j - 1) in high1:
            layers.append(cliff_map[("straight_NE", 1)])
        elif (i, j - 1) in high2:
            layers.append(cliff_map[("straight_NE", 2)])
        if (i - 1, j) in high1:
            layers.append(cliff_map[("straight_NW", 1)])
        elif (i - 1, j) in high2:
            layers.append(cliff_map[("straight_NW", 2)])
        return layers

    return _terrain_scene(w, h, layer, origin=(170, 34), bg=(66, 88, 112, 255))


def _terrain_demo_bridge(imgs: dict, kind: str, axis: str) -> Image.Image:
    base_map = imgs["base"]
    bridge_map = imgs["bridge"]
    if axis == "NE_SW":
        w, h = 9, 10
        water_rows = {3, 4, 5}
        col = 5

        def layer(i, j):
            if j in water_rows:
                base = base_map["water_shallow_0" if j == 4 else "water_deep_0"]
            else:
                base = base_map[_grass_var(i, j, 5)]
            layers = [base]
            if i == col:
                if j == 5:
                    layers.append(bridge_map[(kind, axis, "left_end")])
                elif j == 4:
                    layers.append(bridge_map[(kind, axis, "middle")])
                elif j == 3:
                    layers.append(bridge_map[(kind, axis, "right_end")])
            return layers
        return _terrain_scene(w, h, layer, origin=(150, 34), bg=(58, 78, 96, 255))
    # NW_SE spans along x
    w, h = 11, 9
    water_cols = {4, 5, 6}
    row = 5

    def layer2(i, j):
        if i in water_cols:
            base = base_map["water_shallow_0" if i == 5 else "water_deep_0"]
        else:
            base = base_map[_grass_var(i, j, 6)]
        layers = [base]
        if j == row:
            if i == 4:
                layers.append(bridge_map[(kind, axis, "left_end")])
            elif i == 5:
                layers.append(bridge_map[(kind, axis, "middle")])
            elif i == 6:
                layers.append(bridge_map[(kind, axis, "right_end")])
        return layers
    return _terrain_scene(w, h, layer2, origin=(170, 34), bg=(58, 78, 96, 255))


def _terrain_demo_fence(imgs: dict, fence_set: str) -> Image.Image:
    w, h = 9, 9
    cells = set()
    for i in range(1, 5):
        cells.add((i, 2))
    for j in range(2, 7):
        cells.add((4, j))
    cells |= {(6, 2), (7, 2), (4, 1)}
    cells |= {(7, 5), (6, 5), (8, 5), (7, 4), (7, 6)}
    cells |= {(1, 5), (1, 4), (2, 5), (1, 7)}
    base = imgs["base"]["grass_base"]

    def layer(i, j):
        layers = [base]
        if (i, j) in cells:
            layers.append(imgs["fence"][(fence_set, _fence_occ_mask(cells, i, j))])
        return layers
    return _terrain_scene(w, h, layer, origin=(150, 34), bg=(66, 88, 112, 255))


def generate_terrain_pack(out_dir: Path, *, write_sheets: bool = True) -> dict[str, int]:
    """Render all terrain tiles, the manifest JSON, contact sheets and demo scenes."""
    out_dir = Path(out_dir)
    tdir = out_dir / "terrain"
    dirs = {name: tdir / name for name in TERRAIN_DIR_NAMES}
    shdir = out_dir / "sheets"
    for folder in list(dirs.values()) + [shdir]:
        folder.mkdir(parents=True, exist_ok=True)

    imgs: dict = {
        "base": {}, "blob": {}, "cliff": {}, "ramp": {}, "bridge": {}, "fence": {},
    }
    tiles: list[dict] = []

    # base ground
    for name, subcat in BASE_TERRAIN_TILES:
        img = render_terrain_base(name)
        img.save(dirs["base"] / f"{name}.png")
        imgs["base"][name] = img
        tiles.append({
            "name": name, "category": "base", "subcategory": subcat,
            "bitmask": None, "bitmask_system": None,
            "path": f"terrain/base/{name}.png",
        })

    # 47-blob transitions
    for setname in BLOB_SETS:
        spec = BLOB_SETS[setname]
        for mask in BLOB47_MASKS:
            name = f"blob_{setname}_{mask:03d}"
            img = render_terrain_blob(setname, mask)
            img.save(dirs["transitions"] / f"{name}.png")
            imgs["blob"][(setname, mask)] = img
            tiles.append({
                "name": name, "category": "transition", "subcategory": setname,
                "bitmask": mask, "bitmask_system": "blob47",
                "base": spec["base"], "overlay": spec["overlay"],
                "water": bool(spec["water"]),
                "path": f"terrain/transitions/{name}.png",
            })

    # cliffs
    for name, kind, level in CLIFF_TILE_SPECS:
        img = render_terrain_cliff(kind, level)
        img.save(dirs["cliffs"] / f"{name}.png")
        imgs["cliff"][(kind, level)] = img
        tiles.append({
            "name": name, "category": "cliff", "subcategory": kind,
            "kind": kind, "level": level, "bitmask": None, "bitmask_system": None,
            "path": f"terrain/cliffs/{name}.png",
        })

    # ramps & stairs
    for name, kind, direction in RAMP_TILE_SPECS:
        img = render_terrain_ramp(kind, direction)
        img.save(dirs["ramps"] / f"{name}.png")
        imgs["ramp"][(kind, direction)] = img
        tiles.append({
            "name": name, "category": "ramp", "subcategory": kind,
            "kind": kind, "direction": direction,
            "bitmask": None, "bitmask_system": None,
            "path": f"terrain/ramps/{name}.png",
        })

    # bridges
    for name, kind, axis, segment in BRIDGE_TILE_SPECS:
        img = render_terrain_bridge(kind, axis, segment)
        img.save(dirs["bridges"] / f"{name}.png")
        imgs["bridge"][(kind, axis, segment)] = img
        tiles.append({
            "name": name, "category": "bridge", "subcategory": kind,
            "kind": kind, "axis": axis, "segment": segment,
            "bitmask": None, "bitmask_system": None,
            "path": f"terrain/bridges/{name}.png",
        })

    # fences / low walls / hedges
    for name, fence_set, mask in FENCE_TILE_SPECS:
        img = render_terrain_fence(fence_set, mask)
        img.save(dirs["fences"] / f"{name}.png")
        imgs["fence"][(fence_set, mask)] = img
        tiles.append({
            "name": name, "category": "fence", "subcategory": fence_set,
            "fence_set": fence_set, "bitmask": mask, "bitmask_system": "fence4",
            "path": f"terrain/fences/{name}.png",
        })

    counts = {
        "base": len(imgs["base"]),
        "transitions": len(imgs["blob"]),
        "cliffs": len(imgs["cliff"]),
        "ramps": len(imgs["ramp"]),
        "bridges": len(imgs["bridge"]),
        "fences": len(imgs["fence"]),
    }
    counts["terrain_total"] = sum(counts.values())

    manifest = {
        "format": "pixel-traks-terrain",
        "version": 1,
        "tile_count": counts["terrain_total"],
        "canvas": {"width": T_W, "height": T_H},
        "grid": TERRAIN_GRID_META,
        "bitmask_systems": {
            "blob47": {
                "name": "47-tile reduced blob",
                "bits": {name: value for name, value in BLOB_BITS},
                "bit_order": "clockwise from N: N=1, NE=2, E=4, SE=8, S=16, SW=32, W=64, NW=128",
                "neighbor_coords": {
                    "N": [0, -1], "NE": [1, -1], "E": [1, 0], "SE": [1, 1],
                    "S": [0, 1], "SW": [-1, 1], "W": [-1, 0], "NW": [-1, -1],
                },
                "rule": "Corner bits are kept only when both adjacent cardinal bits are set; 47 canonical masks.",
                "masks": list(BLOB47_MASKS),
            },
            "fence4": {
                "name": "4-bit cardinal connector",
                "bits": {"N": FENCE_N, "E": FENCE_E, "S": FENCE_S, "W": FENCE_W},
                "bit_order": "N=-y, E=+x, S=+y, W=-x; N=1, E=2, S=4, W=8",
                "neighbor_coords": {"N": [0, -1], "E": [1, 0], "S": [0, 1], "W": [-1, 0]},
                "masks": list(FENCE_MASKS),
            },
        },
        "transition_sets": {
            setname: {
                "base": spec["base"], "overlay": spec["overlay"], "water": bool(spec["water"]),
            } for setname, spec in BLOB_SETS.items()
        },
        "cliff_levels": {str(k): v for k, v in CLIFF_LEVELS.items()},
        "counts": counts,
        "tiles": tiles,
    }
    (out_dir / "terrain_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    sheet_count = 0
    if write_sheets:
        # organized contact sheets
        base_items = [(f"{name.upper()}", imgs["base"][name]) for name, _ in BASE_TERRAIN_TILES]
        make_contact_sheet(base_items, cols=5, title="TERRAIN BASE GROUND",
                           path=shdir / "terrain_base.png", cell_w=168, cell_h=96,
                           margin_x=20, margin_top=46, margin_bottom=16,
                           sprite_top=0, label_scale=1)
        sheet_count += 1
        for setname in BLOB_SETS:
            items = [(str(mask), imgs["blob"][(setname, mask)]) for mask in BLOB47_MASKS]
            make_contact_sheet(items, cols=8,
                               title=f"BLOB-47 {setname.replace('_', ' ').upper()}",
                               path=shdir / f"terrain_blob_{setname}.png",
                               cell_w=86, cell_h=96, margin_x=14, margin_top=46,
                               margin_bottom=14, sprite_top=0, label_scale=1)
            sheet_count += 1
        cliff_items = [
            (name.replace("cliff_", "").replace("_", " ").upper(), imgs["cliff"][(kind, level)])
            for name, kind, level in CLIFF_TILE_SPECS
        ]
        make_contact_sheet(cliff_items, cols=8, title="CLIFFS, OUTER/INNER CORNERS, SEA WALLS",
                           path=shdir / "terrain_cliffs.png", cell_w=106, cell_h=102,
                           margin_x=14, margin_top=46, margin_bottom=14,
                           sprite_top=0, label_scale=1)
        sheet_count += 1
        ramp_items = [
            (f"{kind.replace('_', ' ').upper()} {direction}", imgs["ramp"][(kind, direction)])
            for name, kind, direction in RAMP_TILE_SPECS
        ]
        make_contact_sheet(ramp_items, cols=4, title="RAMPS & STAIRS (4 DIRECTIONS)",
                           path=shdir / "terrain_ramps.png", cell_w=106, cell_h=98,
                           margin_x=14, margin_top=46, margin_bottom=14,
                           sprite_top=0, label_scale=1)
        sheet_count += 1
        bridge_items = [
            (f"{kind.upper()} {axis} {segment.replace('_', ' ').upper()}",
             imgs["bridge"][(kind, axis, segment)])
            for name, kind, axis, segment in BRIDGE_TILE_SPECS
        ]
        make_contact_sheet(bridge_items, cols=3, title="BRIDGES (WOOD / STONE, BOTH AXES)",
                           path=shdir / "terrain_bridges.png", cell_w=160, cell_h=98,
                           margin_x=14, margin_top=46, margin_bottom=14,
                           sprite_top=0, label_scale=1)
        sheet_count += 1
        fence_items = []
        for name, fence_set, mask in FENCE_TILE_SPECS:
            prefix = {"fence_wood": "WOOD", "wall_stone": "WALL", "hedge": "HEDGE"}[fence_set]
            fence_items.append((f"{prefix} {mask:02d}", imgs["fence"][(fence_set, mask)]))
        make_contact_sheet(fence_items, cols=8, title="FENCE / LOW WALL / HEDGE (16 MASKS EACH)",
                           path=shdir / "terrain_fences.png", cell_w=92, cell_h=88,
                           margin_x=14, margin_top=44, margin_bottom=12,
                           sprite_top=0, label_scale=1)
        sheet_count += 1

        # demo scenes
        demos = {
            "terrain_demo_meadow.png": _terrain_demo_meadow(imgs),
            "terrain_demo_cliffs.png": _terrain_demo_cliffs(imgs),
            "terrain_demo_bridge_wood.png": _terrain_demo_bridge(imgs, "wood", "NE_SW"),
            "terrain_demo_bridge_stone.png": _terrain_demo_bridge(imgs, "stone", "NW_SE"),
            "terrain_demo_fence_wood.png": _terrain_demo_fence(imgs, "fence_wood"),
            "terrain_demo_wall_stone.png": _terrain_demo_fence(imgs, "wall_stone"),
            "terrain_demo_hedge.png": _terrain_demo_fence(imgs, "hedge"),
        }
        for fname, img in demos.items():
            img.save(shdir / fname)
            sheet_count += 1
        counts["sheets"] = sheet_count

    return counts


# ---------------------------------------------------------------------------
# Asset pack generation
# ---------------------------------------------------------------------------

BARN_LOOKS = ("new", "weathered", "snowy")


def generate_pack(out_dir: Path) -> dict[str, int]:
    """Render the full pack: buildings, crops, props, terrain, manifest and sheets."""
    out_dir = Path(out_dir)
    bdir = out_dir / "buildings"
    ldir = out_dir / "barn_looks"
    cdir = out_dir / "crops"
    sdir = cdir / "stages"
    pdir = out_dir / "props"
    fdir = out_dir / "fields"
    shdir = out_dir / "sheets"
    for folder in (bdir, ldir, cdir, sdir, pdir, fdir, shdir):
        folder.mkdir(parents=True, exist_ok=True)

    # --- 13 buildings + the three barn looks ------------------------------
    barn_look_imgs = {look: render_barn(look) for look in BARN_LOOKS}
    for look, img in barn_look_imgs.items():
        img.save(ldir / f"barn_{look}.png")
    building_imgs: dict[str, Image.Image] = {}
    for kind in BUILDING_DRAWERS:
        if kind == "barn":
            img = barn_look_imgs["new"]
            img.save(bdir / "barn.png")
        else:
            img = render_building(kind)
            img.save(bdir / f"{kind}.png")
        building_imgs[kind] = img
    make_contact_sheet(
        [(BUILDING_LABELS[kind], building_imgs[kind]) for kind in BUILDING_DRAWERS],
        cols=5, title="FARM BUILDINGS", path=shdir / "buildings.png",
    )
    make_contact_sheet(
        [(f"{look.upper()} BARN", barn_look_imgs[look]) for look in BARN_LOOKS],
        cols=3, title="BARN LOOKS", path=shdir / "barn_looks.png",
        cell_w=164, cell_h=160,
    )

    # --- 14 crops x 4 growth stages ---------------------------------------
    stage_imgs: dict[tuple[str, str], Image.Image] = {}
    mature_imgs: dict[str, Image.Image] = {}
    for crop in CROPS:
        for stage_idx, stage_name in enumerate(CROP_STAGES):
            img = render_crop(crop, stage_idx)
            stage_imgs[(crop, stage_name)] = img
            img.save(sdir / f"{crop}_{stage_name}.png")
        mature_imgs[crop] = stage_imgs[(crop, "ripe")]
        mature_imgs[crop].save(cdir / f"{crop}.png")
    make_contact_sheet(
        [(CROP_LABELS[crop], mature_imgs[crop]) for crop in CROPS],
        cols=5, title="CROPS", path=shdir / "crops.png",
    )
    growth_items = [
        (f"{crop.upper()} {stage_name.upper()}", stage_imgs[(crop, stage_name)])
        for crop in GROWTH_CROPS for stage_name in CROP_STAGES
    ]
    make_contact_sheet(
        growth_items, cols=4, title="GROWTH STAGES", path=shdir / "growth_stages.png",
        cell_w=142, cell_h=150,
    )

    # --- 30 props ---------------------------------------------------------
    prop_imgs: dict[str, Image.Image] = {}
    for name in PROP_DRAWERS:
        img = render_prop(name)
        prop_imgs[name] = img
        img.save(pdir / f"{name}.png")
    make_contact_sheet(
        [(PROP_LABELS[name], prop_imgs[name]) for name in PROP_DRAWERS],
        cols=6, title="FARM PROPS", path=shdir / "props.png",
        cell_w=150, cell_h=150,
    )

    # --- joined field demo ------------------------------------------------
    field_img = render_field(FIELD_LAYOUT)
    field_img.save(fdir / "field_demo.png")
    field_img.save(shdir / "field_demo.png")

    # --- complete terrain tileset + manifest + terrain sheets/demos -------
    terrain_counts = generate_terrain_pack(out_dir)

    counts = {
        "buildings": len(building_imgs),
        "barn_looks": len(barn_look_imgs),
        "crops": len(mature_imgs),
        "crop_stages": len(stage_imgs),
        "props": len(prop_imgs),
        "sheets": 6 + terrain_counts["sheets"],
        "terrain_base": terrain_counts["base"],
        "terrain_transitions": terrain_counts["transitions"],
        "terrain_cliffs": terrain_counts["cliffs"],
        "terrain_ramps": terrain_counts["ramps"],
        "terrain_bridges": terrain_counts["bridges"],
        "terrain_fences": terrain_counts["fences"],
        "terrain_total": terrain_counts["terrain_total"],
    }
    print(
        f"wrote asset pack to {out_dir}: {counts['buildings']} buildings, "
        f"{counts['barn_looks']} barn looks, {counts['crops']} crops "
        f"({counts['crop_stages']} growth stages), {counts['props']} props, "
        f"{counts['terrain_total']} terrain tiles, {counts['sheets']} sheets"
    )
    return counts


# ---------------------------------------------------------------------------
# CLI (the test sprite always stays available)
# ---------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent,
                        help="directory for test_barn.png and the asset pack (default: script directory)")
    parser.add_argument("--test-only", action="store_true",
                        help="render only test_barn.png (skip the asset pack)")
    parser.add_argument("--terrain-only", action="store_true",
                        help="render only the terrain tileset/manifest/sheets (plus test_barn.png)")
    args = parser.parse_args(argv)

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    barn = render_barn("new")
    barn.save(out_dir / "test_barn.png")
    print(f"wrote {out_dir / 'test_barn.png'}  ({barn.width}x{barn.height}, native 1px detail)")

    if not args.test_only:
        if args.terrain_only:
            tc = generate_terrain_pack(out_dir)
            print(
                f"wrote terrain pack to {out_dir}: {tc['terrain_total']} tiles "
                f"({tc['base']} base, {tc['transitions']} transitions, {tc['cliffs']} cliffs, "
                f"{tc['ramps']} ramps/stairs, {tc['bridges']} bridges, {tc['fences']} fences), "
                f"terrain_manifest.json, {tc.get('sheets', 0)} sheets/demos"
            )
        else:
            generate_pack(out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
