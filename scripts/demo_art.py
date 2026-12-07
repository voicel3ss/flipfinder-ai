"""Draw offline synthetic garment illustrations for the demo catalog."""

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "frontend/public/demo"
COLORS = [
    ("#a67b50", "#e1d3bd"),
    ("#85939c", "#d0dce0"),
    ("#e0d9c1", "#ccc6b9"),
    ("#45617b", "#c6d3d8"),
    ("#65724d", "#c2c9b5"),
    ("#456175", "#bbc9cc"),
    ("#516b53", "#cccfb7"),
    ("#b58987", "#ddc9c1"),
    ("#9a876a", "#d6d0bc"),
    ("#7c8283", "#c7cece"),
    ("#373937", "#c5bfb9"),
    ("#505d71", "#c3c7d0"),
]


def art(index):
    rng = random.Random(index)

    def rgb(s):
        return tuple(bytes.fromhex(s[1:]))

    base, bg = map(rgb, COLORS[index])

    def shade(f):
        return tuple(min(255, int(c * f)) for c in base)

    bgimg = Image.new("RGB", (400, 300))
    pix = bgimg.load()
    for y in range(300):
        for x in range(400):
            noise = rng.gauss(0, 2) + 10 * (1 - x / 400) - 4 * y / 300
            pix[x, y] = tuple(max(0, min(255, int(c + noise))) for c in bg)
    fg = Image.new("RGBA", bgimg.size)
    d = ImageDraw.Draw(fg)

    def poly(points, f=1):
        d.polygon(points, fill=shade(f), outline=shade(0.57), width=2)

    def line(points, f=0.7, w=2):
        d.line(points, fill=shade(f), width=w, joint="curve")

    if index in [1, 6, 10]:
        poly(
            [
                (49, 167),
                (73, 142),
                (88, 98),
                (105, 101),
                (119, 122),
                (153, 125),
                (180, 85),
                (201, 80),
                (230, 123),
                (255, 135),
                (278, 156),
                (323, 164),
                (346, 177),
                (347, 196),
                (330, 205),
                (78, 205),
                (49, 193),
            ],
            0.97,
        )
        poly(
            [
                (52, 175),
                (96, 181),
                (156, 174),
                (195, 168),
                (241, 173),
                (292, 178),
                (345, 176),
                (351, 191),
                (336, 206),
                (79, 211),
                (50, 196),
            ],
            1.4,
        )
        d.line(
            [(53, 192), (83, 204), (166, 199), (271, 198), (339, 195)],
            fill="#56564d",
            width=4,
        )
        poly(
            [
                (62, 160),
                (82, 144),
                (90, 112),
                (105, 117),
                (119, 142),
                (109, 162),
                (73, 172),
            ],
            0.75,
        )
        poly(
            [(132, 151), (170, 121), (192, 126), (173, 151), (139, 169), (121, 168)],
            1.35,
        )
        for k in range(5):
            x = 179 + k * 10
            line([(x, 106 + k * 6), (x + 22, 100 + k * 7)], 1.65, 4)
        for x in range(93, 324, 10):
            line([(x, 199), (x + 2, 203)], 0.9, 1)
    elif index in [3, 8]:
        poly(
            [
                (136, 44),
                (262, 43),
                (274, 109),
                (282, 257),
                (223, 262),
                (201, 136),
                (184, 263),
                (122, 259),
                (130, 113),
            ]
        )
        line([(139, 57), (257, 55)], 1.3, 3)
        line([(199, 57), (197, 100), (204, 108)], 0.65, 3)
        for x in [149, 239]:
            line([(x, 56), (x - 4, 77), (x - 17, 86)], 1.3)
        for x in [128, 230]:
            line([(x, 247), (x + 48, 250)], 1.25, 3)
    else:
        poly(
            [
                (145, 61),
                (171, 48),
                (228, 48),
                (252, 62),
                (278, 77),
                (319, 188),
                (288, 205),
                (252, 133),
                (257, 238),
                (142, 239),
                (146, 135),
                (111, 206),
                (81, 192),
                (123, 79),
            ]
        )
        poly([(83, 189), (112, 200), (105, 213), (76, 202)], 0.76)
        poly([(288, 200), (319, 187), (325, 201), (294, 212)], 0.76)
        poly([(143, 229), (256, 228), (257, 241), (142, 242)], 0.8)
        line([(140, 76), (149, 105), (146, 137)], 0.77)
        line([(260, 75), (250, 105), (253, 139)], 0.77)
        if index in [0, 2, 5]:
            poly([(169, 51), (184, 43), (202, 54), (188, 74), (167, 64)], 0.63)
            poly([(201, 54), (215, 44), (231, 50), (232, 64), (215, 73)], 0.68)
            line([(201, 57), (201, 230)], 0.55, 4)
            line([(203, 63), (203, 230)], 1.45, 1)
            for x in [155, 217]:
                poly([(x, 160), (x + 26, 158), (x + 25, 205), (x, 204)], 0.95)
                line([(x + 2, 164), (x + 21, 163)], 1.3)
            d.rectangle((215, 100, 235, 115), fill=shade(0.8))
            d.rectangle((220, 104, 229, 111), fill="#d4b373")
        else:
            d.arc((177, 40, 224, 68), 0, 180, fill=shade(0.63), width=5)
            if index == 7:
                poly(
                    [(175, 52), (180, 31), (198, 22), (222, 31), (228, 54), (207, 73)],
                    0.89,
                )
                line([(193, 58), (188, 103)], 1.55)
                line([(212, 60), (214, 101)], 1.55)
            if index == 4:
                d.ellipse((174, 102, 226, 154), fill="#dad9c8")
                d.ellipse((186, 112, 213, 141), fill="#3b3d36")
            else:
                d.rounded_rectangle((187, 104, 216, 112), 2, fill=shade(1.25))
        for x, y in [(130, 99), (271, 109), (153, 208), (223, 215), (109, 165)]:
            line([(x - 4, y - 3), (x + 7, y + 4), (x + 12, y + 4)], 0.86)
    pixels = fg.load()
    for y in range(300):
        for x in range(400):
            r, g, b, a = pixels[x, y]
            if not a:
                continue
            noise = rng.gauss(0, 4) + 3 * math.sin(x / 6) + 2 * math.cos((x + y) / 3)
            pixels[x, y] = tuple(
                max(0, min(255, int(v + noise))) for v in (r, g, b)
            ) + (a,)
    shadow = Image.new("RGBA", bgimg.size, (38, 34, 26))
    shadow.putalpha(
        fg.getchannel("A").filter(ImageFilter.GaussianBlur(6)).point(lambda n: n // 3)
    )
    bgimg.paste(shadow, (4, 8), shadow)
    bgimg.paste(fg, (0, 0), fg)
    return bgimg


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    for n in range(len(COLORS)):
        art(n).save(OUT / f"{n}.webp", quality=85)
