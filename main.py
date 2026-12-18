#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat.

Pure standard-library cartoon renderer. Draws one caption-free 1024x1024
PNG: a frantic twin-bell alarm clock shouting through a megaphone at a
blissfully asleep orange cat wearing earmuffs and dreaming of fish.
No text, letters or numerals anywhere in the picture.
"""

import math
import os
import struct
import zlib

SS = 2            # supersampling factor for antialiased edges
W = H = 1024

INK = (43, 26, 46)
CREAM = (255, 240, 205)
RED = (226, 54, 54)
RED_DARK = (178, 34, 44)
GOLD = (250, 190, 60)
GOLD_DARK = (214, 144, 32)
ORANGE = (244, 140, 44)
ORANGE_DARK = (203, 94, 26)
ORANGE_LIGHT = (252, 176, 92)
CAT_CREAM = (255, 226, 182)
PINK = (250, 150, 172)
PINK_DEEP = (232, 104, 138)
TEAL = (36, 164, 158)
TEAL_DARK = (24, 122, 120)
YELLOW = (255, 206, 56)
SKY_BLUE = (120, 196, 240)
WHITE = (255, 252, 246)


def blend(c, other, t):
    return tuple(round(c[i] + (other[i] - c[i]) * t) for i in range(3))


class Canvas:
    """Tiny RGB rasteriser; all coordinates are in 1024-space."""

    def __init__(self):
        self.w = W * SS
        self.h = H * SS
        self.px = bytearray(self.w * self.h * 3)

    def span(self, y, x0, x1, c):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(round(x0)))
        x1 = min(self.w - 1, int(round(x1)))
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        self.px[i:i + (x1 - x0 + 1) * 3] = bytes(c) * (x1 - x0 + 1)

    def rect(self, x0, y0, x1, y1, c):
        for y in range(int(y0 * SS), int(y1 * SS)):
            self.span(y, x0 * SS, x1 * SS - 1, c)

    def vgrad(self, x0, y0, x1, y1, top, bottom):
        rows = max(1, int((y1 - y0) * SS))
        for i in range(rows):
            c = blend(top, bottom, i / rows)
            self.span(int(y0 * SS) + i, x0 * SS, x1 * SS - 1, c)

    def ellipse(self, cx, cy, rx, ry, c, rot=0.0):
        """Filled ellipse, rot in degrees (clockwise on screen)."""
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        reach = math.hypot(rx, ry)
        y_lo = max(0, int(cy - reach))
        y_hi = min(self.h - 1, int(cy + reach))
        # local u = ca*dx + sa*dy ; v = -sa*dx + ca*dy
        # solve (u/rx)^2 + (v/ry)^2 = 1 for dx on each row
        A = (ca / rx) ** 2 + (sa / ry) ** 2
        for y in range(y_lo, y_hi + 1):
            dy = y - cy
            B = 2.0 * dy * (ca * sa / rx ** 2 - sa * ca / ry ** 2)
            C = (sa * dy / rx) ** 2 + (ca * dy / ry) ** 2 - 1.0
            disc = B * B - 4.0 * A * C
            if disc < 0:
                continue
            root = math.sqrt(disc)
            self.span(y, cx + (-B - root) / (2.0 * A),
                      cx + (-B + root) / (2.0 * A), c)

    def circle(self, cx, cy, r, c):
        self.ellipse(cx, cy, r, r, c)

    def poly(self, pts, c):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h - 1, int(max(ys))) + 1):
            nodes = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.span(y, nodes[i], nodes[i + 1], c)

    def line(self, p, q, width, c):
        """Thick line with round caps."""
        dx, dy = q[0] - p[0], q[1] - p[1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * width / 2.0, dx / length * width / 2.0
        self.poly([(p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny),
                   (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny)], c)
        self.circle(p[0], p[1], width / 2.0, c)
        self.circle(q[0], q[1], width / 2.0, c)

    def polyline(self, pts, width, c, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for i in range(len(seq) - 1):
            self.line(seq[i], seq[i + 1], width, c)

    def arc(self, cx, cy, rx, ry, a0, a1, width, c, rot=0.0):
        """Elliptical arc stroke; angles in degrees, 0 = east, CW positive."""
        steps = max(8, int(abs(a1 - a0) / 4))
        ra = math.radians(rot)
        pts = []
        for i in range(steps + 1):
            t = math.radians(a0 + (a1 - a0) * i / steps)
            lx, ly = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + lx * math.cos(ra) - ly * math.sin(ra),
                        cy + lx * math.sin(ra) + ly * math.cos(ra)))
        self.polyline(pts, width, c)

    def ellipse_outline(self, cx, cy, rx, ry, width, c, rot=0.0):
        self.arc(cx, cy, rx, ry, 0, 360, width, c, rot)

    def rrect(self, x0, y0, x1, y1, r, c):
        self.rect(x0 + r, y0, x1 - r, y1, c)
        self.rect(x0, y0 + r, x1, y1 - r, c)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, c)

    def sparkle(self, cx, cy, r, c):
        pts = []
        for i in range(8):
            ang = math.radians(i * 45)
            rad = r if i % 2 == 0 else r * 0.32
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        self.poly(pts, c)

    def downsample(self):
        """Box-filter SSxSS blocks down to 1024x1024 RGB bytes."""
        out = bytearray(W * H * 3)
        src, sw = self.px, self.w
        for y in range(H):
            for x in range(W):
                r = g = b = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * sw + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        r += src[i]
                        g += src[i + 1]
                        b += src[i + 2]
                o = (y * W + x) * 3
                n = SS * SS
                out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
        return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


# ---------------------------------------------------------------- scene ----

def draw_room(cv):
    cv.vgrad(0, 0, W, 812, (36, 42, 92), (92, 60, 112))       # night wall
    cv.rect(0, 800, W, 824, (66, 44, 84))                     # baseboard
    cv.vgrad(0, 824, W, H, (138, 84, 56), (104, 60, 40))      # wooden floor
    for i, y in enumerate(range(862, H, 42)):                 # plank seams
        cv.line((0, y), (W, y), 4, (92, 52, 36))
    for x in range(90, W, 210):
        cv.line((x, 824), (x - 46, H), 4, (92, 52, 36))

    # window with moon and stars, top centre
    cv.rrect(398, 48, 632, 306, 26, INK)
    cv.rrect(412, 62, 618, 292, 18, (22, 30, 74))
    cv.circle(548, 140, 44, (255, 226, 138))                  # crescent moon
    cv.circle(572, 124, 40, (22, 30, 74))
    for sx, sy, sr in ((452, 104, 13), (486, 196, 10), (446, 250, 9),
                       (584, 238, 11), (516, 88, 8)):
        cv.sparkle(sx, sy, sr, (255, 240, 190))
    cv.line((515, 62), (515, 292), 12, INK)                   # window cross
    cv.line((412, 178), (618, 178), 12, INK)
    for side in (-1, 1):                                      # curtains
        cx = 515 + side * 128
        cv.poly([(cx - side * 6, 40), (cx + side * 44, 40),
                 (cx + side * 30, 300), (cx - side * 16, 316)], (196, 64, 92))
        cv.polyline([(cx - side * 6, 40), (cx + side * 44, 40),
                     (cx + side * 30, 300), (cx - side * 16, 316)],
                    7, INK, closed=True)
        for fx in (8, 24):                                    # curtain folds
            cv.line((cx + side * fx, 52), (cx + side * (fx - 6), 302),
                    6, (158, 44, 72))

    # big oval rug
    cv.ellipse(540, 888, 478, 112, INK)
    cv.ellipse(540, 888, 468, 104, (112, 62, 142))
    cv.ellipse(540, 888, 392, 80, (150, 84, 168))
    cv.ellipse(540, 888, 300, 56, (196, 128, 196))


def draw_dream(cv):
    """Dream bubble above the cat: a fish and a crescent, no letters."""
    for cx, cy, r in ((742, 392, 17), (782, 348, 25), (824, 306, 34)):
        cv.circle(cx, cy, r + 5, INK)
        cv.circle(cx, cy, r, (238, 232, 252))
    # cloud bubble
    for cx, cy, r in ((806, 208, 78), (884, 178, 88), (946, 224, 66),
                      (862, 244, 80)):
        cv.circle(cx, cy, r + 6, INK)
    for cx, cy, r in ((806, 208, 78), (884, 178, 88), (946, 224, 66),
                      (862, 244, 80)):
        cv.circle(cx, cy, r, (238, 232, 252))
    # fish inside the dream
    cv.poly([(906, 214), (962, 172), (962, 256)], SKY_BLUE)
    cv.polyline([(906, 214), (962, 172), (962, 256)], 7, INK, closed=True)
    cv.ellipse(852, 214, 72, 44, SKY_BLUE)
    cv.ellipse_outline(852, 214, 72, 44, 7, INK)
    cv.poly([(838, 182), (874, 156), (884, 188)], (84, 160, 214))
    cv.arc(820, 214, 26, 34, -70, 70, 6, (84, 160, 214))      # gill curve
    cv.circle(806, 200, 8, INK)                               # fish eye
    cv.circle(809, 197, 3, WHITE)
    cv.arc(786, 222, 12, 10, 20, 150, 5, INK)                  # fish smile
    for bx, by, br in ((918, 128, 10), (944, 102, 7)):        # dream bubbles
        cv.circle(bx, by, br, WHITE)
        cv.ellipse_outline(bx, by, br, br, 4, SKY_BLUE)
    cv.sparkle(764, 128, 15, GOLD)
    cv.sparkle(974, 300, 12, GOLD)


def draw_cat(cv):
    # huge loaf body
    cv.ellipse(748, 692, 272, 202, ORANGE)
    cv.ellipse_outline(748, 692, 272, 202, 9, INK)
    cv.ellipse(742, 764, 196, 118, CAT_CREAM)                 # cream belly
    for sx in (842, 916, 976):                                # back stripes
        cv.arc(sx, 600, 40, 92, 195, 320, 17, ORANGE_DARK)

    # teal blanket over the lower body, soft wavy top edge, cream dots
    wave = [(556 + i * 44, 748 + round(13 * math.sin(i * 1.7)))
            for i in range(11)]
    blanket = wave + [(988, 832), (938, 888), (612, 894), (556, 852)]
    cv.poly(blanket, TEAL)
    cv.polyline(blanket, 9, INK, closed=True)
    cv.polyline([(580, 852), (940, 846)], 7, TEAL_DARK)       # blanket fold
    for dx, dy in ((640, 812), (742, 842), (848, 806), (936, 844),
                   (692, 788), (900, 788)):
        cv.circle(dx, dy, 13, (196, 240, 232))

    # tail curling around the front of the blanket, striped, pale tip
    tail = [(950, 830), (892, 876), (800, 904), (696, 912), (598, 900),
            (528, 868)]
    cv.polyline(tail, 54, INK)
    cv.polyline(tail, 41, ORANGE)
    for tx, ty in ((856, 892), (742, 910), (640, 906)):
        cv.line((tx, ty - 20), (tx + 5, ty + 20), 13, ORANGE_DARK)
    cv.circle(520, 862, 26, CAT_CREAM)                        # pale tail tip
    cv.ellipse_outline(520, 862, 26, 26, 6, INK)

    # one hind paw kicked up in deep sleep, pink toe beans
    cv.ellipse(938, 560, 58, 92, ORANGE, rot=24)
    cv.ellipse_outline(938, 560, 58, 92, 8, INK, rot=24)
    cv.ellipse(952, 486, 44, 36, CAT_CREAM, rot=24)
    cv.ellipse_outline(952, 486, 44, 36, 7, INK, rot=24)
    cv.ellipse(952, 492, 19, 14, PINK_DEEP, rot=24)
    for bx, by in ((922, 462), (952, 452), (982, 464)):
        cv.circle(bx, by, 10, PINK_DEEP)

    # pillow under the head
    cv.rrect(500, 646, 760, 756, 52, INK)
    cv.rrect(510, 656, 750, 746, 44, (168, 200, 240))
    cv.rrect(534, 678, 726, 724, 30, (196, 220, 248))

    # ears behind the head
    for ex, flip in ((566, -1), (756, 1)):
        ear = [(ex, 452), (ex + flip * 34, 348), (ex + flip * 96, 428)]
        cv.poly(ear, ORANGE)
        cv.polyline(ear, 8, INK, closed=True)
        inner = [(ex + flip * 16, 436), (ex + flip * 38, 378),
                 (ex + flip * 74, 424)]
        cv.poly(inner, PINK)

    # big round head resting sideways
    cv.circle(660, 556, 152, ORANGE)
    cv.ellipse_outline(660, 556, 152, 152, 9, INK)
    for sx in (612, 660, 708):                                # forehead stripes
        cv.line((sx, 420), (sx, 462), 15, ORANGE_DARK)
    cv.ellipse(660, 628, 86, 58, CAT_CREAM)                   # muzzle
    cv.ellipse(660, 592, 20, 14, PINK_DEEP)                   # nose
    cv.arc(636, 612, 26, 20, 15, 160, 7, INK)                 # contented mouth
    cv.arc(688, 612, 26, 20, 20, 165, 7, INK)
    cv.ellipse(662, 652, 22, 28, PINK)                        # tongue peeking out
    cv.ellipse_outline(662, 652, 22, 28, 6, INK)
    cv.line((662, 636), (662, 664), 5, PINK_DEEP)
    for ex in (588, 732):                                     # blissful closed eyes
        cv.arc(ex, 548, 34, 26, 200, 340, 11, INK)
    cv.ellipse(552, 606, 30, 17, (250, 170, 150))             # blush
    cv.ellipse(768, 606, 30, 17, (250, 170, 150))
    for side in (-1, 1):                                      # whiskers
        for i, dy in enumerate((-14, 4, 22)):
            cv.line((660 + side * 74, 606 + dy),
                    (660 + side * 168, 592 + dy * 2), 5, (255, 244, 224))

    # fluffy pink earmuffs: the whole joke in one prop
    cv.arc(660, 548, 158, 168, 196, 344, 34, INK)
    cv.arc(660, 548, 158, 168, 196, 344, 22, PINK_DEEP)
    for mx, my in ((512, 500), (808, 500)):
        for k in range(8):
            ang = math.radians(k * 45)
            cv.circle(mx + 40 * math.cos(ang), my + 40 * math.sin(ang),
                      26, PINK)
        cv.circle(mx, my, 46, PINK)
        cv.ellipse_outline(mx, my, 52, 52, 7, INK)
        cv.circle(mx, my, 24, PINK_DEEP)
        cv.sparkle(mx, my, 13, (255, 214, 228))

    # front paw hanging limply over the blanket edge, utterly relaxed
    cv.ellipse(622, 792, 42, 76, ORANGE, rot=10)
    cv.ellipse_outline(622, 792, 42, 76, 8, INK, rot=10)
    cv.ellipse(634, 852, 34, 26, CAT_CREAM, rot=10)
    cv.ellipse_outline(634, 852, 34, 26, 6, INK, rot=10)
    for tx in (612, 636, 658):
        cv.line((tx, 836), (tx + 3, 862), 6, ORANGE_DARK)


def draw_clock(cv):
    cx, cy = 252, 548
    lean = 13.0                                               # straining right
    a = math.radians(lean)

    def L(x, y):                                              # clock-local -> global
        return (cx + x * math.cos(a) - y * math.sin(a),
                cy + x * math.sin(a) + y * math.cos(a))

    # tiptoe running legs (one foot kicked back)
    hip_l, knee_l, foot_l = L(-84, 158), L(-118, 238), L(-96, 306)
    hip_r, knee_r, foot_r = L(84, 158), L(138, 224), L(196, 268)
    for hip, knee, foot in ((hip_l, knee_l, foot_l), (hip_r, knee_r, foot_r)):
        cv.polyline([hip, knee, foot], 30, INK)
        cv.polyline([hip, knee, foot], 19, RED_DARK)
    for foot, rot in ((foot_l, 8), (foot_r, -32)):            # shoes
        cv.ellipse(foot[0] + 16, foot[1] + 6, 46, 24, INK, rot=rot)
        cv.ellipse(foot[0] + 16, foot[1] + 2, 42, 20, (52, 52, 84), rot=rot)

    # left arm waving frantically overhead
    shoulder = L(-168, 6)
    elbow = L(-262, -88)
    hand = L(-244, -214)
    cv.polyline([shoulder, elbow, hand], 34, INK)
    cv.polyline([shoulder, elbow, hand], 22, RED)
    for fx, fy in ((-36, -30), (-12, -46), (16, -42), (38, -18)):
        cv.line(hand, (hand[0] + fx, hand[1] + fy), 19, INK)  # waving fingers
        cv.line(hand, (hand[0] + fx, hand[1] + fy), 11, CREAM)
    cv.circle(hand[0], hand[1], 30, CREAM)                    # gloved hand
    cv.ellipse_outline(hand[0], hand[1], 30, 30, 7, INK)

    # right arm reaching out with the megaphone
    shoulder_r = L(168, 40)
    grip = (452, 646)
    cv.polyline([shoulder_r, (428, 612), grip], 34, INK)
    cv.polyline([shoulder_r, (428, 612), grip], 22, RED)

    # bells: left one ringing hard, right one cracked and drooping
    bell_l = L(-128, -178)
    cv.ellipse(bell_l[0], bell_l[1], 86, 64, GOLD, rot=lean - 34)
    cv.ellipse_outline(bell_l[0], bell_l[1], 86, 64, 9, INK, rot=lean - 34)
    cv.ellipse(bell_l[0] - 22, bell_l[1] - 20, 34, 18,
               (255, 226, 140), rot=lean - 34)
    bell_r = L(126, -172)                                     # drooped, cracked
    cv.ellipse(bell_r[0], bell_r[1], 82, 60, GOLD_DARK, rot=lean + 58)
    cv.ellipse_outline(bell_r[0], bell_r[1], 82, 60, 9, INK, rot=lean + 58)
    crack = [L(96, -214), L(122, -184), L(104, -158), L(136, -132)]
    cv.polyline(crack, 7, INK)                                # crack in the bell
    for r in (30, 54):                                        # ringing motion arcs
        cv.arc(bell_l[0] - 108, bell_l[1] + 6, r, r, 118, 242, 9, YELLOW)
        cv.arc(bell_r[0] + 66, bell_r[1] - 66, r, r, 238, 362, 9, YELLOW)
    hammer_base, hammer_ball = L(0, -168), L(-34, -238)
    cv.line(hammer_base, hammer_ball, 16, INK)
    cv.circle(hammer_ball[0], hammer_ball[1], 24, RED)
    cv.ellipse_outline(hammer_ball[0], hammer_ball[1], 24, 24, 7, INK)
    knob = L(0, -196)
    cv.circle(knob[0], knob[1], 17, GOLD_DARK)                # top knob
    cv.ellipse_outline(knob[0], knob[1], 17, 17, 6, INK)

    # round body leaning toward the cat
    cv.circle(cx, cy, 188, RED)
    cv.ellipse_outline(cx, cy, 188, 188, 10, INK)
    cv.arc(cx, cy, 168, 168, 96, 208, 20, RED_DARK, rot=lean)  # body shading
    cv.circle(cx, cy, 152, CREAM)                             # face
    cv.ellipse_outline(cx, cy, 152, 152, 8, INK)

    for k in range(12):                                       # tick marks only
        ang = math.radians(k * 30)
        big = k % 3 == 0
        r0 = 118 if big else 128
        cv.line(L(r0 * math.sin(ang), -r0 * math.cos(ang)),
                L(142 * math.sin(ang), -142 * math.cos(ang)),
                11 if big else 7, INK)

    # clock hands frozen at wake-up time, pointing up and down-left
    cv.line(L(0, 0), L(-52, 62), 17, INK)
    cv.line(L(0, 0), L(14, -86), 13, INK)
    cv.circle(cx, cy, 15, RED)
    cv.ellipse_outline(cx, cy, 15, 15, 6, INK)

    # exhausted, shouting face
    for ex in (-62, 62):
        eye = L(ex, -58)
        cv.ellipse(eye[0], eye[1], 34, 40, WHITE, rot=lean)
        cv.ellipse_outline(eye[0], eye[1], 34, 40, 7, INK, rot=lean)
        pupil = L(ex + 16, -66)                               # staring at the cat
        cv.circle(pupil[0], pupil[1], 13, INK)
        cv.circle(pupil[0] + 4, pupil[1] - 5, 4, WHITE)
        brow = [L(ex - 36, -116), L(ex, -130), L(ex + 36, -112)]
        cv.polyline(brow, 11, INK)                            # raised brows
    mouth = L(6, 92)
    cv.ellipse(mouth[0], mouth[1], 44, 52, (122, 30, 44), rot=lean)
    cv.ellipse_outline(mouth[0], mouth[1], 44, 52, 8, INK, rot=lean)
    tongue = L(6, 118)
    cv.ellipse(tongue[0], tongue[1], 28, 24, PINK, rot=lean)
    for cheek in (-104, 112):
        pos = L(cheek, 44)
        cv.ellipse(pos[0], pos[1], 28, 16, (250, 160, 140), rot=lean)

    # sweat drops flying off
    for sx, sy in ((58, 420), (120, 300), (462, 330)):
        drop = [(sx, sy - 26), (sx + 13, sy + 8), (sx - 13, sy + 8)]
        cv.poly(drop, SKY_BLUE)
        cv.circle(sx, sy + 8, 15, SKY_BLUE)
        cv.circle(sx - 5, sy + 4, 5, WHITE)

    # megaphone aimed at the cat's earmuff
    cv.poly([(412, 612), (510, 528), (534, 664), (434, 672)], YELLOW)
    cv.polyline([(412, 612), (510, 528), (534, 664), (434, 672)],
                9, INK, closed=True)
    cv.poly([(412, 612), (434, 672), (452, 640), (430, 604)], RED)
    cv.ellipse(522, 596, 30, 74, RED, rot=10)                 # megaphone mouth
    cv.ellipse_outline(522, 596, 30, 74, 9, INK, rot=10)
    cv.ellipse(522, 596, 16, 52, (122, 30, 44), rot=10)
    cv.circle(grip[0], grip[1], 27, CREAM)                    # gripping glove
    cv.ellipse_outline(grip[0], grip[1], 27, 27, 7, INK)

    # sound waves bouncing uselessly off the earmuff
    for r, col in ((44, YELLOW), (74, (255, 166, 66))):
        cv.arc(538, 596, r, r * 1.12, -54, 54, 12, col)
    cv.sparkle(478, 446, 18, YELLOW)                          # bounce sparkle


def render():
    cv = Canvas()
    draw_room(cv)
    draw_dream(cv)
    draw_cat(cv)
    draw_clock(cv)
    return cv.downsample()


def main():
    rgb = render()
    here = os.path.dirname(os.path.abspath(__file__))
    targets = []
    try:
        os.makedirs("/output", exist_ok=True)
        targets.append("/output/entry.png")
    except OSError:
        pass
    targets.append(os.path.join(here, "entry.png"))
    for path in targets:
        try:
            size = write_png(path, rgb)
            print(f"wrote {path}: {W}x{H} PNG, {size} bytes")
        except OSError as exc:
            print(f"could not write {path}: {exc}")


if __name__ == "__main__":
    main()
