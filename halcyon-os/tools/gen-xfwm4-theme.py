#!/usr/bin/env python3
"""Generate the Halcyon and Halcyon-Dark xfwm4 (window frame) themes.

Usage: gen-xfwm4-theme.py <themes-dir>      e.g. /usr/share/themes

Writes <themes-dir>/<Theme>/xfwm4/{themerc,*.xpm}. Pure Python, no deps.
Buttons are anti-aliased against the title colour; glyphs show on hover,
matching the GTK headerbar styling in halcyon-common.css.
"""

import math
import os
import sys

TITLE_H = 36
CORNER_W = 12
RADIUS = 10
BTN_W = 22
BEAD_R = 6.6

THEMES = {
    "Halcyon": {
        "title": (0xEC, 0xEC, 0xEE), "title_inactive": (0xF4, 0xF4, 0xF5),
        "border": (0xC9, 0xC9, 0xCE), "border_inactive": (0xD8, 0xD8, 0xDC),
        "text": "#2b2b2f", "text_inactive": "#9a9aa0",
        "bead_inactive": (0xCF, 0xCF, 0xD4), "glyph": (0x4A, 0x1A, 0x10),
    },
    "Halcyon-Dark": {
        "title": (0x2A, 0x2A, 0x2F), "title_inactive": (0x24, 0x24, 0x28),
        "border": (0x15, 0x15, 0x18), "border_inactive": (0x1C, 0x1C, 0x20),
        "text": "#e8e8ec", "text_inactive": "#7d7d85",
        "bead_inactive": (0x4A, 0x4A, 0x52), "glyph": (0x3A, 0x10, 0x08),
    },
}
BEADS = {"close": (0xF2, 0x61, 0x5A), "hide": (0xF6, 0xBD, 0x3B),
         "maximize": (0x45, 0xC1, 0x5A)}


# ------------------------------------------------------------ raster utils
def mix(a, b, t):
    return tuple(round(a[i] * (1 - t) + b[i] * t) for i in range(3))


def shade(c, f):
    return tuple(max(0, min(255, round(v * f))) for v in c)


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def render(w, h, shader, ss=4):
    """shader(x, y) -> RGB or None (transparent). Supersampled coverage."""
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            acc = [0, 0, 0]
            n_opaque = 0
            for sy in range(ss):
                for sx in range(ss):
                    c = shader(x + (sx + 0.5) / ss, y + (sy + 0.5) / ss)
                    if c is not None:
                        n_opaque += 1
                        for i in range(3):
                            acc[i] += c[i]
            if n_opaque * 2 < ss * ss:
                row.append(None)
            else:
                row.append(tuple(round(v / n_opaque) for v in acc))
        rows.append(row)
    return rows


def write_xpm(path, rows):
    colors = {}
    for row in rows:
        for c in row:
            if c not in colors:
                colors[c] = None
    chars = "".join(chr(c) for c in range(35, 127) if chr(c) not in '\\"')
    cpp = 1 if len(colors) <= len(chars) else 2

    def code(i):
        if cpp == 1:
            return chars[i]
        return chars[i // len(chars)] + chars[i % len(chars)]
    for i, c in enumerate(colors):
        colors[c] = code(i)
    name = os.path.splitext(os.path.basename(path))[0].replace("-", "_")
    out = ["/* XPM */", f"static char * {name}[] = {{",
           f'"{len(rows[0])} {len(rows)} {len(colors)} {cpp}",']
    for c, ch in colors.items():
        val = "None" if c is None else "#%02x%02x%02x" % c
        out.append(f'"{ch}\tc {val}",')
    for i, row in enumerate(rows):
        line = "".join(colors[c] for c in row)
        out.append(f'"{line}"' + ("," if i < len(rows) - 1 else ""))
    out.append("};")
    with open(path, "w") as fh:
        fh.write("\n".join(out) + "\n")


# --------------------------------------------------------------- pieces
def corner(bg, border, left):
    def shader(x, y):
        cx = RADIUS if left else CORNER_W - RADIUS
        cy = RADIUS
        inside_x = x < cx if left else x > cx
        if inside_x and y < cy:
            d = math.hypot(x - cx, y - cy)
            if d > RADIUS:
                return None
            if d > RADIUS - 1:
                return border
        edge = x < 1 if left else x > CORNER_W - 1
        if edge or y < 1:
            return border
        return bg
    return render(CORNER_W, TITLE_H, shader)


def title_strip(bg, border):
    return render(1, TITLE_H, lambda x, y: border if y < 1 else bg, ss=1)


def glyph_segments(kind):
    c = BTN_W / 2
    m = TITLE_H / 2
    s = 2.6
    if kind == "close":
        return [(c - s, m - s, c + s, m + s), (c - s, m + s, c + s, m - s)]
    if kind == "hide":
        return [(c - s - 0.4, m, c + s + 0.4, m)]
    return [(c - s - 0.4, m, c + s + 0.4, m), (c, m - s - 0.4, c, m + s + 0.4)]


def button(bg, border, bead, glyph=None, segments=()):
    cx, cy = BTN_W / 2, TITLE_H / 2

    def shader(x, y):
        if y < 1:
            return border
        d = math.hypot(x - cx, y - cy)
        if d > BEAD_R:
            return bg
        if glyph is not None:
            for seg in segments:
                if seg_dist(x, y, *seg) < 0.75:
                    return glyph
        if d > BEAD_R - 0.8:
            return shade(bead, 0.9)
        return bead
    return render(BTN_W, TITLE_H, shader)


def solid(w, h, color):
    return [[color] * w for _ in range(h)]


def build(theme_dir, name, pal):
    d = os.path.join(theme_dir, name, "xfwm4")
    os.makedirs(d, exist_ok=True)
    for state in ("active", "inactive"):
        bg = pal["title"] if state == "active" else pal["title_inactive"]
        border = pal["border"] if state == "active" else pal["border_inactive"]
        write_xpm(f"{d}/top-left-{state}.xpm", corner(bg, border, True))
        write_xpm(f"{d}/top-right-{state}.xpm", corner(bg, border, False))
        for i in range(1, 6):
            write_xpm(f"{d}/title-{i}-{state}.xpm", title_strip(bg, border))
        for piece in ("left", "right", "bottom", "bottom-left", "bottom-right"):
            write_xpm(f"{d}/{piece}-{state}.xpm", solid(1, 1, border))

        for kind, color in BEADS.items():
            segs = glyph_segments(kind)
            if state == "inactive":
                img = button(bg, border, pal["bead_inactive"])
                write_xpm(f"{d}/{kind}-inactive.xpm", img)
                if kind == "maximize":
                    write_xpm(f"{d}/maximize-toggled-inactive.xpm", img)
                continue
            variants = {
                "active": button(bg, border, color),
                "prelight": button(bg, border, color, pal["glyph"], segs),
                "pressed": button(bg, border, shade(color, 0.82), pal["glyph"],
                              segs),
            }
            for v, img in variants.items():
                write_xpm(f"{d}/{kind}-{v}.xpm", img)
                if kind == "maximize":
                    write_xpm(f"{d}/maximize-toggled-{v}.xpm", img)

        # Buttons Halcyon does not show by default still need images.
        blank = [[border] * BTN_W] + solid(BTN_W, TITLE_H - 1, bg)
        for kind in ("menu", "shade", "stick"):
            for v in ("active", "inactive", "prelight", "pressed"):
                write_xpm(f"{d}/{kind}-{v}.xpm", blank)
                write_xpm(f"{d}/{kind}-toggled-{v}.xpm", blank)

    with open(f"{d}/themerc", "w") as fh:
        fh.write(f"""# Generated by gen-xfwm4-theme.py
active_text_color={pal['text']}
inactive_text_color={pal['text_inactive']}
title_shadow_active=false
title_shadow_inactive=false
title_alignment=center
full_width_title=true
title_vertical_offset_active=0
title_vertical_offset_inactive=0
button_offset=8
button_spacing=0
maximized_offset=0
shadow_delta_x=0
shadow_delta_y=-4
shadow_delta_width=0
shadow_delta_height=0
""")


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    for name, pal in THEMES.items():
        build(sys.argv[1], name, pal)
        print("generated", os.path.join(sys.argv[1], name, "xfwm4"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
