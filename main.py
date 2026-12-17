#!/usr/bin/env python3
"""A tiny flour-dusted kitchen robot proudly presenting a lopsided sourdough.

Pure-stdlib deterministic renderer: every shape is drawn analytically on a
2048x2048 supersampled canvas, box-downscaled to 1024x1024 and written as a
PNG to /output/entry.png (falling back to ./entry.png when /output is absent,
so the picture can be previewed locally with the same code path).
"""
import math
import os
import struct
import zlib

SS = 2                 # supersample factor
W = 1024 * SS          # canvas is square
OUT = 1024


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else int(v)


def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


class Canvas:
    """RGB bytearray canvas with scanline shape fills and alpha blending."""

    def __init__(self, size):
        self.n = size
        self.px = bytearray(size * size * 3)

    def _blend_row(self, y, x0, x1, rgb, alpha):
        if y < 0 or y >= self.n:
            return
        x0 = max(0, x0)
        x1 = min(self.n - 1, x1)
        if x1 < x0:
            return
        base = (y * self.n + x0) * 3
        r, g, b = rgb
        if alpha >= 0.999:
            row = bytes((clamp(r), clamp(g), clamp(b))) * (x1 - x0 + 1)
            self.px[base:base + len(row)] = row
            return
        ia = 1.0 - alpha
        px = self.px
        for i in range(base, base + (x1 - x0 + 1) * 3, 3):
            px[i] = clamp(px[i] * ia + r * alpha)
            px[i + 1] = clamp(px[i + 1] * ia + g * alpha)
            px[i + 2] = clamp(px[i + 2] * ia + b * alpha)

    def vgrad(self, top, bottom):
        """Fill the whole canvas with a vertical gradient."""
        for y in range(self.n):
            c = mix(top, bottom, y / (self.n - 1))
            self._blend_row(y, 0, self.n - 1, c, 1.0)

    def polygon(self, pts, color, alpha=1.0, grad=None):
        """Scanline-fill a polygon. grad=(top_color, bottom_color) shades by y."""
        ys = [p[1] for p in pts]
        y0, y1 = max(0, int(math.floor(min(ys)))), min(self.n - 1, int(math.ceil(max(ys))))
        span = max(1.0, max(ys) - min(ys))
        edges = list(zip(pts, pts[1:] + pts[:1]))
        for y in range(y0, y1 + 1):
            cy = y + 0.5
            xs = []
            for (ax, ay), (bx, by) in edges:
                if (ay <= cy < by) or (by <= cy < ay):
                    xs.append(ax + (cy - ay) * (bx - ax) / (by - ay))
            if len(xs) < 2:
                continue
            xs.sort()
            c = mix(grad[0], grad[1], (cy - min(ys)) / span) if grad else color
            for i in range(0, len(xs) - 1, 2):
                self._blend_row(y, int(math.ceil(xs[i] - 0.5)),
                                int(math.floor(xs[i + 1] - 0.5)), c, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, grad=None, rot=0.0):
        if rot:
            pts = []
            ca, sa = math.cos(rot), math.sin(rot)
            for i in range(56):
                t = 2 * math.pi * i / 56
                ex, ey = rx * math.cos(t), ry * math.sin(t)
                pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
            self.polygon(pts, color, alpha, grad)
            return
        # direct scanline ellipse: one sqrt per row, no polygon edge walk
        y0 = max(0, int(math.floor(cy - ry)))
        y1 = min(self.n - 1, int(math.ceil(cy + ry)))
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            c = mix(grad[0], grad[1], (y + 0.5 - (cy - ry)) / (2 * ry)) \
                if grad else color
            self._blend_row(y, int(math.ceil(cx - dx - 0.5)),
                            int(math.floor(cx + dx - 0.5)), c, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0, grad=None):
        self.ellipse(cx, cy, r, r, color, alpha, grad)

    def rrect(self, x, y, w, h, r, color, alpha=1.0, grad=None, rot=0.0):
        pts = []
        for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                           (x + r, y + h - r, 90), (x + r, y + r, 180)):
            for i in range(13):
                t = math.radians(a0 + 90 * i / 12)
                pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        if rot:
            mx, my = x + w / 2, y + h / 2
            ca, sa = math.cos(rot), math.sin(rot)
            pts = [(mx + (px - mx) * ca - (py - my) * sa,
                    my + (px - mx) * sa + (py - my) * ca) for px, py in pts]
        self.polygon(pts, color, alpha, grad)

    def stroke(self, pts, width, color, alpha=1.0):
        """Thick polyline with round joints (stamped circles along segments)."""
        r = width / 2
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            steps = max(2, int(math.hypot(bx - ax, by - ay) / max(2.0, r * 0.55)))
            for i in range(steps + 1):
                t = i / steps
                self.circle(ax + (bx - ax) * t, ay + (by - ay) * t, r, color, alpha)

    def bezier(self, p0, p1, p2, p3, width, color, alpha=1.0):
        pts = []
        for i in range(41):
            t = i / 40
            u = 1 - t
            pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                        3 * u * t * t * p2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u * u * t * p1[1] +
                        3 * u * t * t * p2[1] + t**3 * p3[1]))
        self.stroke(pts, width, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=1.0):
        pts = [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / 40)),
                cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / 40)))
               for i in range(41)]
        self.stroke(pts, width, color, alpha)

    def blob(self, cx, cy, r, color, alpha, seed):
        """Irregular flour-splat blob: radius wobbles deterministically."""
        pts = []
        for i in range(28):
            t = 2 * math.pi * i / 28
            wob = 1 + 0.16 * math.sin(seed + 3 * t) + 0.09 * math.sin(seed * 2 + 5 * t)
            pts.append((cx + r * wob * math.cos(t), cy + r * 0.78 * wob * math.sin(t)))
        self.polygon(pts, color, alpha)

    def downscale(self):
        """Box-average SSxSS blocks down to OUT x OUT RGB bytes."""
        n, out = self.n, bytearray(OUT * OUT * 3)
        px = self.px
        for y in range(OUT):
            for x in range(OUT):
                acc = [0, 0, 0]
                for dy in range(SS):
                    base = ((y * SS + dy) * n + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        acc[0] += px[i]
                        acc[1] += px[i + 1]
                        acc[2] += px[i + 2]
                o = (y * OUT + x) * 3
                out[o] = acc[0] // (SS * SS)
                out[o + 1] = acc[1] // (SS * SS)
                out[o + 2] = acc[2] // (SS * SS)
        return bytes(out)


def write_png(path, rgb, size):
    raw = b"".join(b"\x00" + rgb[y * size * 3:(y + 1) * size * 3]
                   for y in range(size))

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# ---------------------------------------------------------------- scene ----
# All coordinates below are in the final 1024x1024 picture space; S() scales
# them onto the supersampled canvas.

def S(v):
    return v * SS


def sp(pts):
    return [(S(x), S(y)) for x, y in pts]


def smooth_closed(pts, samples=14):
    """Catmull-Rom spline through pts, closed, for organic outlines."""
    out = []
    m = len(pts)
    for i in range(m):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % m], pts[(i + 2) % m]
        for j in range(samples):
            t = j / samples
            t2, t3 = t * t, t * t * t
            out.append(tuple(
                0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t +
                       (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 +
                       (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
                for k in (0, 1)))
    return out


INK = (43, 52, 58)          # soft dark outline
CREAM = (255, 243, 222)
FLOUR = (255, 252, 245)


def draw():
    c = Canvas(W)

    # -- kitchen backdrop: deep teal wall, warm arch of light behind him ----
    c.vgrad((34, 112, 120), (18, 70, 82))
    arch = [(212, 880), (212, 430)]
    for i in range(41):
        t = math.pi * i / 40
        arch.append((512 - 300 * math.cos(t), 430 - 300 * math.sin(t)))
    arch.append((812, 880))
    c.polygon(sp(arch), (255, 224, 174), 0.92,
              grad=((255, 233, 190), (250, 199, 143)))
    c.stroke(sp(arch + [arch[0]]), S(7), (255, 240, 205), 0.55)
    # faint sun-ray wedges inside the arch (polygons, so no stamped scallops)
    for ang in (-40, -14, 14, 40):
        rad = math.radians(ang)
        dx, dy = math.sin(rad), -math.cos(rad)
        px_, py = math.cos(rad), math.sin(rad)
        tip = (512 + 620 * dx, 500 + 620 * dy)
        c.polygon(sp([(512, 500),
                      (tip[0] - 34 * px_, tip[1] - 34 * py),
                      (tip[0] + 34 * px_, tip[1] + 34 * py)]),
                  (255, 246, 214), 0.13)
    # side shelves with quiet jars (kept muted so the robot owns the frame)
    for sx in (44, 830):
        c.rrect(S(sx), S(392), S(150), S(14), S(6), (122, 79, 52))
        for j, (jw, jh, jc) in enumerate(((44, 74, (214, 164, 102)),
                                          (36, 56, (168, 196, 188)),
                                          (40, 88, (226, 196, 150)))):
            jx = sx + 8 + j * 48
            c.rrect(S(jx), S(392 - jh), S(jw), S(jh), S(10), jc, 0.85)
            c.rrect(S(jx + 4), S(392 - jh - 10), S(jw - 8), S(12), S(5),
                    (96, 64, 44), 0.9)
    # hanging lamps
    for lx in (150, 874):
        c.stroke(sp([(lx, 0), (lx, 92)]), S(6), INK, 0.65)
        c.polygon(sp([(lx - 52, 150), (lx + 52, 150), (lx + 24, 92),
                      (lx - 24, 92)]), (232, 122, 74), 1.0,
                  grad=((244, 150, 92), (206, 96, 56)))
        c.circle(S(lx), S(158), S(17), (255, 226, 150))
        c.circle(S(lx), S(170), S(58), (255, 214, 130), 0.13)

    # -- wooden counter ------------------------------------------------------
    c.rrect(S(-10), S(838), S(1044), S(200), S(4), (146, 92, 58),
            grad=((172, 112, 70), (112, 66, 40)))
    c.rrect(S(-10), S(838), S(1044), S(20), S(4), (196, 134, 86))
    for i, gy in enumerate((892, 936, 982)):
        c.stroke(sp([(0, gy + 6 * math.sin(i)), (340, gy - 5),
                     (700, gy + 5), (1024, gy - 4)]), S(4), (96, 56, 34), 0.5)
    c.ellipse(S(512), S(884), S(300), S(42), (70, 40, 24), 0.35)  # contact shadow

    # -- robot legs and tiptoe boots (straining under the loaf's glory) -----
    for side in (-1, 1):
        hip = (512 + side * 86, 792)
        knee = (512 + side * 118, 838)
        ankle = (512 + side * 104, 872)
        c.stroke(sp([hip, knee, ankle]), S(46), (94, 150, 152))
        # boot, toe pointed out, heel lifted: proud tiptoe
        boot = smooth_closed([(512 + side * 78, 856), (512 + side * 150, 852),
                              (512 + side * 196, 876), (512 + side * 188, 898),
                              (512 + side * 96, 896), (512 + side * 70, 880)])
        c.polygon(sp(boot), (196, 74, 60), 1.0,
                  grad=((222, 98, 76), (164, 54, 44)))
        c.stroke(sp(boot + [boot[0]]), S(6), INK, 0.75)
        c.ellipse(S(512 + side * 128), S(866), S(42), S(10),
                  (255, 190, 160), 0.5)

    # -- body: round mint belly in a cream apron ----------------------------
    body = smooth_closed([(512, 486), (648, 520), (688, 652), (652, 792),
                          (512, 836), (372, 792), (336, 652), (376, 520)])
    c.polygon(sp(body), (140, 205, 196), 1.0,
              grad=((176, 228, 216), (104, 172, 168)))
    c.stroke(sp(body + [body[0]]), S(7), INK, 0.8)
    c.ellipse(S(448), S(590), S(70), S(120), (225, 250, 240), 0.35, rot=0.25)
    # apron
    apron = smooth_closed([(428, 560), (596, 560), (632, 700), (600, 806),
                           (512, 826), (424, 806), (392, 700)])
    c.polygon(sp(apron), CREAM, 1.0, grad=((255, 248, 232), (240, 222, 192)))
    c.stroke(sp(apron + [apron[0]]), S(5), (178, 150, 116), 0.8)
    c.stroke(sp([(428, 560), (512, 600), (596, 560)]), S(10), (232, 122, 74))
    # apron pocket with a tiny spoon peeking out
    c.rrect(S(466), S(716), S(92), S(70), S(14), (250, 236, 210))
    c.stroke(sp([(466, 730), (466, 772), (480, 786), (544, 786), (558, 772),
                 (558, 730)]), S(5), (178, 150, 116), 0.9)
    c.stroke(sp([(528, 722), (548, 676)]), S(11), (176, 186, 192))
    c.ellipse(S(552), S(664), S(17), S(24), (205, 216, 222), 1.0, rot=0.4)
    # glowing heart light on the chest, just above the loaf
    heart = smooth_closed([(512, 574), (484, 540), (452, 548), (452, 584),
                           (512, 626), (572, 584), (572, 548), (540, 540)])
    c.polygon(sp(heart), (255, 110, 96), 0.95)
    c.circle(S(512), S(578), S(52), (255, 150, 120), 0.18)

    # -- arms raised, hugging the loaf from underneath ----------------------
    for side in (-1, 1):
        shoulder = (512 + side * 158, 566)
        elbow = (512 + side * 268, 648)
        wrist = (512 + side * 262, 716)
        c.stroke(sp([shoulder, elbow, wrist]), S(54), (116, 182, 178))
        c.circle(S(shoulder[0]), S(shoulder[1]), S(40), (140, 205, 196))
        c.arc(S(shoulder[0]), S(shoulder[1]), S(40), S(40), 0, 360, S(6),
              INK, 0.55)
        # elbow rivet
        c.circle(S(elbow[0]), S(elbow[1]), S(13), (222, 238, 234))
        c.circle(S(elbow[0]), S(elbow[1]), S(6), (90, 130, 128))

    # -- THE LOAF: hilariously lopsided, one proud bulge, one droopy tip ----
    loaf_pts = [(258, 676), (240, 566), (314, 472), (452, 434), (566, 472),
                (654, 468), (744, 534), (804, 642), (838, 750), (766, 792),
                (622, 804), (462, 806), (332, 780)]
    loaf = smooth_closed(loaf_pts, samples=16)
    # soft shadow the loaf casts on the apron
    c.ellipse(S(522), S(812), S(268), S(34), (120, 84, 52), 0.30)
    c.polygon(sp(loaf), (216, 140, 66), 1.0,
              grad=((240, 178, 96), (186, 104, 44)))
    # darker baked underside
    under = smooth_closed([(262, 700), (420, 762), (640, 766), (800, 706),
                           (782, 768), (640, 792), (470, 800), (330, 776)])
    c.polygon(sp(under), (164, 88, 38), 0.55)
    # pale flour dusting across the top, heavier on the big bulge
    dust = smooth_closed([(292, 540), (380, 476), (520, 462), (648, 472),
                          (724, 512), (640, 540), (470, 548), (348, 566)])
    c.polygon(sp(dust), FLOUR, 0.55)
    for bx, by, br, seed in ((392, 512, 52, 1.3), (540, 500, 44, 4.1),
                             (664, 520, 34, 2.2), (312, 580, 30, 5.0)):
        c.blob(S(bx), S(by), S(br), FLOUR, 0.5, seed)
    # golden highlight on the proud bulge
    c.ellipse(S(420), S(540), S(120), S(52), (255, 214, 140), 0.45, rot=-0.35)
    # three sourdough score slashes, opening pale like little smiles
    for sx, sy, ln, tilt in ((366, 606, 122, -0.55), (508, 592, 134, -0.4),
                             (640, 618, 100, -0.18)):
        dx, dy = ln * math.cos(tilt), ln * math.sin(tilt)
        c.bezier(sp([(sx - dx / 2, sy - dy / 2)])[0],
                 sp([(sx - dx / 6, sy - dy / 6 - 26)])[0],
                 sp([(sx + dx / 6, sy + dy / 6 - 26)])[0],
                 sp([(sx + dx / 2, sy + dy / 2)])[0],
                 S(30), (250, 222, 172), 0.95)
        c.bezier(sp([(sx - dx / 2, sy - dy / 2 + 12)])[0],
                 sp([(sx, sy - 8)])[0],
                 sp([(sx + dx / 4, sy + dy / 4)])[0],
                 sp([(sx + dx / 2, sy + dy / 2 + 10)])[0],
                 S(7), (150, 82, 34), 0.55)
    # one brave bubble bump on the droopy side
    c.circle(S(748), S(560), S(30), (232, 158, 82))
    c.circle(S(738), S(548), S(11), (255, 220, 160), 0.8)
    c.stroke(sp(loaf + [loaf[0]]), S(8), (122, 64, 28), 0.85)
    # hands gripping the loaf's sides, floury fingers
    for side in (-1, 1):
        hx, hy = 512 + side * 268, 716
        c.circle(S(hx), S(hy), S(42), (150, 212, 202))
        c.arc(S(hx), S(hy), S(42), S(42), 0, 360, S(6), INK, 0.6)
        for f in range(3):
            fx = hx - side * (6 + f * 4)
            fy = hy - 34 + f * 26
            c.stroke(sp([(fx, fy), (fx - side * 40, fy - 8 + f * 6)]),
                     S(21), (150, 212, 202))
            c.circle(S(fx - side * 42), S(fy - 8 + f * 6), S(8), FLOUR, 0.7)
        c.blob(S(hx), S(hy - 16), S(30), FLOUR, 0.55, 2.7 + side)

    # -- head: big earnest dome, ear dials, tilted chef hat -----------------
    for side in (-1, 1):  # ear dials
        ex = 512 + side * 176
        c.circle(S(ex), S(386), S(40), (232, 122, 74))
        c.arc(S(ex), S(386), S(40), S(40), 0, 360, S(6), INK, 0.65)
        c.circle(S(ex), S(386), S(20), (255, 205, 140))
        c.circle(S(ex), S(386), S(8), (160, 78, 44))
    head = smooth_closed([(512, 196), (640, 232), (692, 352), (664, 478),
                          (512, 540), (360, 478), (332, 352), (384, 232)])
    c.polygon(sp(head), (168, 222, 210), 1.0,
              grad=((198, 240, 228), (128, 192, 184)))
    c.stroke(sp(head + [head[0]]), S(7), INK, 0.8)
    c.ellipse(S(430), S(300), S(66), S(104), (240, 255, 248), 0.4, rot=0.3)
    # face screen: warm dark panel the expression lives on
    face = smooth_closed([(512, 262), (618, 292), (644, 386), (600, 476),
                          (512, 500), (424, 476), (380, 386), (406, 292)])
    c.polygon(sp(face), (36, 58, 66), 1.0,
              grad=((48, 76, 84), (26, 44, 52)))
    c.stroke(sp(face + [face[0]]), S(5), (90, 140, 138), 0.7)
    # raised hopeful brows
    for side in (-1, 1):
        c.arc(S(512 + side * 74), S(338), S(46), S(30),
              195 if side < 0 else 225, 345 if side < 0 else 315,
              S(11), (255, 214, 150))
    # huge eyes glancing down at the loaf, sparkles of pride
    for side in (-1, 1):
        ex, ey = 512 + side * 74, 384
        c.ellipse(S(ex), S(ey), S(44), S(54), (255, 252, 240))
        c.ellipse(S(ex - side * 4), S(ey + 16), S(27), S(34), (52, 96, 110))
        c.ellipse(S(ex - side * 4), S(ey + 20), S(16), S(22), (24, 40, 48))
        c.circle(S(ex - side * 12), S(ey + 2), S(10), (255, 255, 255))
        c.circle(S(ex + side * 8), S(ey + 30), S(5), (255, 255, 255), 0.9)
    # rosy cheeks, one with a flour handprint smudge
    c.ellipse(S(420), S(446), S(34), S(20), (255, 150, 138), 0.75)
    c.ellipse(S(604), S(446), S(34), S(20), (255, 150, 138), 0.75)
    c.blob(S(612), S(430), S(26), FLOUR, 0.8, 3.4)
    # open grin: he cannot believe it worked either
    mouth = smooth_closed([(462, 446), (512, 466), (562, 446), (548, 494),
                           (512, 508), (476, 494)])
    c.polygon(sp(mouth), (120, 44, 44))
    tongue = smooth_closed([(484, 488), (512, 478), (540, 488), (528, 504),
                            (512, 508), (496, 504)])
    c.polygon(sp(tongue), (255, 138, 148))
    c.rrect(S(478), S(448), S(68), S(16), S(7), (255, 255, 250))
    # neckerchief knot under the chin
    c.polygon(sp([(462, 522), (562, 522), (512, 584)]), (222, 84, 70))
    c.circle(S(512), S(528), S(17), (196, 64, 54))
    # chef hat, tilted by the effort, flour on top
    hat = smooth_closed([(404, 238), (386, 150), (448, 96), (540, 84),
                         (624, 116), (648, 190), (622, 244), (512, 262)])
    c.polygon(sp(hat), FLOUR, 1.0, grad=((255, 255, 250), (232, 226, 214)))
    c.stroke(sp(hat + [hat[0]]), S(6), (168, 158, 142), 0.85)
    c.rrect(S(402), S(222), S(224), S(46), S(18), (250, 246, 236), 1.0,
            rot=-0.045)
    c.stroke(sp([(402, 252), (512, 264), (626, 244)]), S(5),
             (168, 158, 142), 0.7)
    for fx, fy, fr, seed in ((470, 140, 40, 0.7), (566, 128, 32, 2.9),
                             (516, 196, 26, 4.4)):
        c.blob(S(fx), S(fy), S(fr), (255, 255, 255), 0.9, seed)
    c.blob(S(404), S(300), S(30), FLOUR, 0.75, 1.9)   # flour on the dome
    c.blob(S(640), S(330), S(22), FLOUR, 0.65, 5.6)

    # -- flour everywhere: puffs, airborne dust, counter piles --------------
    for px_, py, pr, seed in ((238, 470, 34, 1.1), (800, 452, 28, 3.3),
                              (196, 640, 24, 5.2), (842, 660, 30, 0.4),
                              (300, 330, 20, 2.6), (726, 300, 18, 4.8)):
        c.blob(S(px_), S(py), S(pr), FLOUR, 0.5, seed)
    dust_xy = [(268, 392), (330, 300), (700, 262), (776, 372), (168, 540),
               (866, 548), (420, 150), (618, 168), (240, 760), (792, 780),
               (356, 846), (668, 850), (150, 300), (884, 290)]
    for i, (dx, dy) in enumerate(dust_xy):
        c.circle(S(dx), S(dy), S(4 + (i * 7) % 7), FLOUR, 0.75)
    for px_, pr, seed in ((258, 40, 1.6), (772, 46, 3.9), (512, 30, 5.1)):
        c.blob(S(px_), S(866), S(pr), FLOUR, 0.92, seed)
    # a flour smear wiped across the counter front
    c.blob(S(512), S(948), S(34), FLOUR, 0.45, 2.2)
    # steam curls rising off the crust, one shaped almost like a heart
    for sx, flip in ((286, 1), (742, -1)):
        c.bezier(sp([(sx, 470)])[0], sp([(sx - 40 * flip, 408)])[0],
                 sp([(sx + 40 * flip, 362)])[0], sp([(sx, 296)])[0],
                 S(13), (255, 250, 238), 0.5)
    # sparkle stars of pride around the loaf
    for sx, sy, sr in ((196, 420, 26), (836, 410, 30), (756, 214, 22),
                       (262, 222, 20)):
        star = []
        for i in range(8):
            t = math.pi * i / 4
            rr = sr if i % 2 == 0 else sr * 0.36
            star.append((sx + rr * math.cos(t), sy + rr * math.sin(t)))
        c.polygon(sp(star), (255, 214, 110), 0.95)
    return c


def main():
    canvas = draw()
    rgb = canvas.downscale()
    out_dir = "/output" if os.path.isdir("/output") else "."
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, rgb, OUT)
    print(f"wrote {path}: {OUT}x{OUT} PNG, {size} bytes")


if __name__ == "__main__":
    main()
