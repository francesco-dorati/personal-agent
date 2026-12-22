"""Draws the app icon: the North Star, smooth (the terminal app's pixel star, redrawn).

    python macos/make_logo.py            # writes macos/icon.png, macos/PersonalAgent.icns, assets/favicon.ico, assets/icons/
    python macos/make_logo.py --sheet    # also a preview of the variants

Needs cairocffi and Pillow. The starting screen (macos/app/splash.html) draws the same
outline as an SVG path; regenerate it from traced_path if the shape changes.
"""
import math
import sys
from pathlib import Path

import cairocffi as cairo
from PIL import Image

HERE = Path(__file__).resolve().parent
S = 1024
BG, BORDER, AMBER, AMBER_HI, INK = "#262624", "#3a3936", "#e5b85c", "#f0cd7e", "#1c1b1a"


def rgb(h, a=1.0):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)


def rounded_rect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def star_path(ctx, cx, cy, rh, rv, waist, tip=0.0):
    """Four-pointed star with concave sides. waist: how far the sides bow in (0..1 of the arm).
    tip: rounding of the points, in px."""
    pts = [(cx, cy - rv), (cx + rh, cy), (cx, cy + rv), (cx - rh, cy)]
    ctrl = [(cx + rh * waist, cy - rv * waist), (cx + rh * waist, cy + rv * waist),
            (cx - rh * waist, cy + rv * waist), (cx - rh * waist, cy - rv * waist)]

    def lerp(a, b, t):
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

    ctx.new_path()
    for i in range(4):
        p0, c, p1 = pts[i], ctrl[i], pts[(i + 1) % 4]
        # start a little after the tip, end a little before the next one: rounded points
        t0 = tip / max(1.0, math.dist(p0, c))
        t1 = tip / max(1.0, math.dist(p1, c))
        a, b = lerp(p0, c, t0), lerp(p1, c, t1)
        if i == 0:
            ctx.move_to(*a)
        # quadratic a -> c -> b as a cubic
        q1 = lerp(a, c, 2 / 3)
        q2 = lerp(b, c, 2 / 3)
        ctx.curve_to(*q1, *q2, *b)
        # round the next tip
        nxt = (i + 1) % 4
        a2 = lerp(p1, ctrl[nxt], tip / max(1.0, math.dist(p1, ctrl[nxt])))
        ctx.curve_to(*lerp(b, p1, 0.6), *lerp(a2, p1, 0.6), *a2)
    ctx.close_path()


def traced_path(ctx, cx, cy, body=105, smooth=4, scale=1.0):
    """The pixel star's outline, traced through its outer corners and smoothed:
    blunt tips, a full diamond body, horizontal arms a little longer than vertical."""
    b = body
    quarter = [(35, 245), (70, 175), (b, b), (210, 70), (280, 35)]      # top tip -> right tip
    pts = []
    for sx, sy, rev in [(1, 1, False), (1, -1, True), (-1, -1, False), (-1, 1, True)]:
        q = [(x * sx, y * sy) for x, y in quarter]
        pts += q[::-1] if rev else q
    for _ in range(smooth):                                                # Chaikin smoothing
        nxt = []
        for i in range(len(pts)):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % len(pts)]
            nxt += [(0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1), (0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1)]
        pts = nxt
    ctx.new_path()
    for i, (x, y) in enumerate(pts):
        X, Y = cx + x * scale, cy - y * scale
        ctx.move_to(X, Y) if i == 0 else ctx.line_to(X, Y)
    ctx.close_path()


def draw(path, waist=0.16, tip=10, hole="square", glow=False, gradient=True, size=S, shape="traced", body=105, smooth=4,
         full=False):
    """full: the colour fills the whole square (phones cut their own corners)."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surf)
    ctx.scale(size / S, size / S)
    # the tile (macOS icon grid: 824 px tile with a 100 px margin)
    if full:
        ctx.set_source_rgba(*rgb(BG))
        ctx.paint()
    else:
        rounded_rect(ctx, 100, 100, 824, 824, 186)
        ctx.set_source_rgba(*rgb(BG))
        ctx.fill_preserve()
        ctx.set_line_width(6)
        ctx.set_source_rgba(*rgb(BORDER))
        ctx.stroke()

    cx, cy = 512, 512
    if glow:
        g = cairo.RadialGradient(cx, cy, 0, cx, cy, 330)
        g.add_color_stop_rgba(0, *rgb(AMBER, 0.20)[:3], 0.20)
        g.add_color_stop_rgba(1, *rgb(AMBER, 0)[:3], 0)
        rounded_rect(ctx, 100, 100, 824, 824, 186)
        ctx.set_source(g)
        ctx.fill()

    if shape == "traced":
        traced_path(ctx, cx, cy, body=body, smooth=smooth, scale=1.12)
    else:
        star_path(ctx, cx, cy, 282, 248, waist, tip)
    if gradient:
        lg = cairo.LinearGradient(cx, cy - 248, cx, cy + 248)
        lg.add_color_stop_rgba(0, *rgb(AMBER_HI))
        lg.add_color_stop_rgba(1, *rgb(AMBER))
        ctx.set_source(lg)
    else:
        ctx.set_source_rgba(*rgb(AMBER))
    ctx.fill()

    ctx.set_source_rgba(*rgb(INK))
    if hole == "square":
        rounded_rect(ctx, cx - 38, cy - 38, 76, 76, 16)
    elif hole == "circle":
        ctx.arc(cx, cy, 36, 0, 2 * math.pi)
    elif hole == "diamond":
        ctx.move_to(cx, cy - 44); ctx.line_to(cx + 44, cy); ctx.line_to(cx, cy + 44); ctx.line_to(cx - 44, cy)
        ctx.close_path()
    ctx.fill()
    surf.write_to_png(str(path))
    return path


VARIANTS = {
    "soft": dict(shape="traced", body=122, smooth=4),      # the app icon
}


def main():
    out = draw(HERE / "icon.png", **VARIANTS["soft"])
    im = Image.open(out).convert("RGBA")
    im.save(HERE / "PersonalAgent.icns",
            sizes=[(16, 16), (32, 32), (64, 64), (128, 128), (256, 256), (512, 512), (1024, 1024)])
    im.crop((100, 100, 924, 924)).resize((128, 128), Image.LANCZOS).save(
        HERE.parent / "assets" / "favicon.ico", sizes=[(64, 64), (32, 32), (16, 16)])
    # the home screen icons: iPhone (square), Android (a tile, and one its launcher cuts to shape)
    icons = HERE.parent / "assets" / "icons"
    icons.mkdir(exist_ok=True)
    tile = im.crop((97, 97, 927, 927))
    tile.resize((192, 192), Image.LANCZOS).save(icons / "icon-192.png")
    tile.resize((512, 512), Image.LANCZOS).save(icons / "icon-512.png")
    square = Image.open(draw(icons / "maskable-512.png", **VARIANTS["soft"], full=True)).convert("RGB")
    square.resize((512, 512), Image.LANCZOS).save(icons / "maskable-512.png")
    square.crop((100, 100, 924, 924)).resize((180, 180), Image.LANCZOS).save(icons / "apple-touch-icon.png")
    if "--sheet" in sys.argv:
        tiles = [Image.open(draw(Path(f"/tmp/logo-{k}.png"), **v)).convert("RGBA").resize((360, 360), Image.LANCZOS)
                 for k, v in VARIANTS.items()]
        old = Image.open(HERE / "icon-pixel.png").convert("RGBA").resize((360, 360), Image.NEAREST) \
            if (HERE / "icon-pixel.png").exists() else None
        row = ([old] if old else []) + tiles
        sheet = Image.new("RGBA", (len(row) * 380 + 20, 400), (24, 24, 23, 255))
        for i, t in enumerate(row):
            sheet.alpha_composite(t, (20 + i * 380, 20))
        sheet.save("/tmp/logo-sheet.png")
        # how it looks small, in the Dock and the sidebar
        small = Image.new("RGBA", (420, 120), (24, 24, 23, 255))
        for i, s in enumerate([96, 64, 32, 16]):
            small.alpha_composite(im.resize((s, s), Image.LANCZOS), (20 + i * 110, (120 - s) // 2))
        small.save("/tmp/logo-small.png")


if __name__ == "__main__":
    main()
