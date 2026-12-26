# -*- coding: utf-8 -*-
"""Генерирует icon.png и presplash.png. Требуется Pillow: pip install pillow"""
import random
from PIL import Image, ImageDraw, ImageFilter

TOP, MID, BOT = (43, 21, 94), (23, 16, 64), (10, 7, 34)
CYAN, MAGENTA, VIOLET = (0, 229, 255), (255, 61, 138), (124, 92, 255)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def gradient(w, h):
    col = Image.new('RGB', (1, 256))
    px = col.load()
    for i in range(256):
        t = i / 255
        px[0, i] = lerp(TOP, MID, t / 0.55) if t < 0.55 \
            else lerp(MID, BOT, (t - 0.55) / 0.45)
    return col.resize((w, h)).convert('RGBA')


def stroke(d, pts, color, width):
    d.line(pts, fill=color + (255,), width=width, joint='curve')
    r = width / 2
    for x, y in (pts[0], pts[-1]):
        d.ellipse([x - r, y - r, x + r, y + r], fill=color + (255,))


def ring(d, cx, cy, r, color, width):
    d.ellipse([cx - r, cy - r, cx + r, cy + r],
              outline=color + (255,), width=width)


def draw_x(d, cx, cy, s, color, width):
    stroke(d, [(cx - s, cy - s), (cx + s, cy + s)], color, width)
    stroke(d, [(cx - s, cy + s), (cx + s, cy - s)], color, width)


def compose(size, blur, layout):
    base = gradient(*size)
    glow = Image.new('RGBA', size, (0, 0, 0, 0))
    sharp = Image.new('RGBA', size, (0, 0, 0, 0))
    layout(ImageDraw.Draw(glow), ImageDraw.Draw(sharp))
    glow = glow.filter(ImageFilter.GaussianBlur(blur))
    out = Image.alpha_composite(base, glow)
    return Image.alpha_composite(out, sharp)


def make_icon():
    S = 512

    def layout(g, s):
        m, cell = 76, 120
        for k in (1, 2):
            p = m + cell * k
            g.line([(p, m), (p, S - m)], fill=VIOLET + (60,), width=6)
            g.line([(m, p), (S - m, p)], fill=VIOLET + (60,), width=6)
            s.line([(p, m), (p, S - m)], fill=VIOLET + (110,), width=4)
            s.line([(m, p), (S - m, p)], fill=VIOLET + (110,), width=4)
        for d in (g, s):
            draw_x(d, 136, 136, 44, CYAN, 20)
            ring(d, 376, 376, 46, MAGENTA, 20)
        rnd = random.Random(7)
        for _ in range(14):
            x, y = rnd.randint(20, S - 20), rnd.randint(20, S - 20)
            s.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(244, 241, 255, 90))

    img = compose((S, S), 10, layout)
    mask = Image.new('L', (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1],
                                           radius=110, fill=255)
    img.putalpha(mask)
    img.save('icon.png')


def make_presplash():
    W, H = 1080, 1920

    def layout(g, s):
        cx, cy, half = W // 2, H // 2, 320
        for k in (-1, 0, 1):
            p = cx + k * (half * 2 / 3)
            g.line([(p, cy - half), (p, cy + half)], fill=VIOLET + (45,), width=8)
            s.line([(p, cy - half), (p, cy + half)], fill=VIOLET + (80,), width=5)
            q = cy + k * (half * 2 / 3)
            g.line([(cx - half, q), (cx + half, q)], fill=VIOLET + (45,), width=8)
            s.line([(cx - half, q), (cx + half, q)], fill=VIOLET + (80,), width=5)
        for d in (g, s):
            draw_x(d, cx - 110, cy - 110, 95, CYAN, 42)
            ring(d, cx + 110, cy + 110, 100, MAGENTA, 42)
        rnd = random.Random(11)
        for _ in range(60):
            x, y = rnd.randint(0, W), rnd.randint(0, H)
            s.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(244, 241, 255, 70))

    compose((W, H), 22, layout).convert('RGB').save('presplash.png')


if __name__ == '__main__':
    make_icon()
    make_presplash()
    print('OK: icon.png, presplash.png')