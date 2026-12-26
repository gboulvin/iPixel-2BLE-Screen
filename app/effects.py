"""Composition : fond animé, texte multicolore (emojis compris), image et bordure.

Chaque animation boucle sans à-coup : tout est calculé à partir d'une phase qui va de 0 à 1.
"""
import math
import os
import re
from functools import lru_cache

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont

from .render import MAX_FRAMES, MIN_DELAY_MS, Animation, load_font, REFERENCE

EMOJI_FONT = os.environ.get("EMOJI_FONT", "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf")
EMOJI_SIZE = 109  # seule taille contenue dans cette police
_BASE = "[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u231A\u231B\u23E9-\u23FA]"
_MARK = "[\uFE0F\U0001F3FB-\U0001F3FF]*"
TOKEN = re.compile(rf"([\U0001F1E6-\U0001F1FF]{{2}}|{_BASE}{_MARK}(?:\u200D{_BASE}{_MARK})*)|\[(#?\w+|/)\]")

MODES = ("auto", "static", "scroll", "scroll_right", "up", "down")
EFFECTS = ("none", "blink", "breathe", "wave", "typewriter")
FILLS = ("solid", "gradient", "rainbow", "letters")
BORDERS = ("none", "solid", "chase", "rainbow")
PALETTE = ["#ff3030", "#ffb000", "#40ff40", "#30c0ff", "#ff40ff"]
MAX_TEXT = 300
LOOP_SECONDS, LOOP_DELAY_MS = 4.0, 80


def rgb(color) -> np.ndarray:
    return np.array(ImageColor.getrgb(color)[:3], dtype=np.float32)


def rainbow(hue: np.ndarray) -> np.ndarray:
    """Teinte (0 à 1, cyclique) vers RVB saturé."""
    k = (np.asarray(hue)[..., None] * 6 + np.array([5, 3, 1])) % 6
    return (255 * np.clip(np.abs(k - 3) - 1, 0, 1)).astype(np.float32)


def gradient(colors: list, t: np.ndarray) -> np.ndarray:
    stops = np.stack([rgb(c) for c in colors])
    pos = np.linspace(0, 1, len(colors))
    return np.stack([np.interp(t, pos, stops[:, i]) for i in range(3)], axis=-1).astype(np.float32)


# --- Fonds animés -----------------------------------------------------------
# Chaque fonction reçoit (largeur, hauteur) et renvoie une fonction phase -> image (h, l, 3).

def _particles(size, count, colors, cycles, length=1, drift=0.0, up=False):
    w, h = size
    rng = np.random.default_rng(7)
    x0, y0 = rng.integers(0, w, count), rng.random(count)
    speed = rng.integers(cycles[0], cycles[1] + 1, count)
    tint = np.stack([rgb(colors[i % len(colors)]) for i in range(count)])
    span = h + length

    def draw(phase):
        out = np.zeros((h, w, 3), np.float32)
        y = ((y0 + (-1 if up else 1) * speed * phase) % 1) * span
        x = (x0 + drift * np.sin(2 * np.pi * (phase + y0))).round().astype(int) % w
        for j in range(length):
            yy = y.astype(int) - j
            ok = (yy >= 0) & (yy < h)
            np.maximum.at(out, (yy[ok], x[ok]), tint[ok] * (1 - j / length))
        return out
    return draw


def scene_snow(size):
    return _particles(size, size[0] * size[1] // 40, ["#ffffff", "#a0c0ff"], (1, 2), drift=1.5)


def scene_rain(size):
    return _particles(size, size[0] * size[1] // 45, ["#3080ff", "#60b0ff"], (4, 7), length=4)


def scene_confetti(size):
    return _particles(size, size[0] * size[1] // 25, PALETTE, (1, 3), drift=2)


def scene_matrix(size):
    return _particles(size, size[0] // 2, ["#20ff40", "#10c030"], (1, 4), length=max(size[1] * 2 // 3, 4))


def scene_stars(size):
    w, h = size
    rng = np.random.default_rng(3)
    n = w * h // 30
    x, y, offset, speed = rng.integers(0, w, n), rng.integers(0, h, n), rng.random(n), rng.integers(1, 4, n)
    tint = np.stack([rgb(c) for c in ("#ffffff", "#a0c0ff", "#ffe0a0")])[rng.integers(0, 3, n)]

    def draw(phase):
        out = np.zeros((h, w, 3), np.float32)
        out[y, x] = tint * np.clip(np.sin(2 * np.pi * (speed * phase + offset)), 0, 1)[:, None]
        return out
    return draw


def scene_plasma(size):
    y, x = np.mgrid[0:size[1], 0:size[0]]

    def draw(phase):
        t = 2 * np.pi * phase
        v = np.sin(x / 9 + t) + np.sin(y / 5 - t) + np.sin((x + y) / 11 + 2 * t) + np.sin(np.hypot(x - size[0] / 2, y * 2) / 8 - t)
        return rainbow(v / 6)
    return draw


def scene_rainbow(size):
    y, x = np.mgrid[0:size[1], 0:size[0]]
    return lambda phase: rainbow((x + y) / 64 - phase)


def scene_fire(size):
    w, h = size
    rng = np.random.default_rng(5)
    rows = 32

    def noise():  # texture qui se répète verticalement
        n = rng.random((rows, w))
        for axis in (0, 1, 1):
            n = (n + np.roll(n, 1, axis) + np.roll(n, -1, axis)) / 3
        return (n - n.min()) / (n.max() - n.min())
    a, b = noise(), noise()
    y = np.arange(h)
    heat = (((y + 1) / h) ** 0.8)[:, None]

    def draw(phase):
        n = a[(y + int(phase * rows * 2)) % rows] + b[(y + int(phase * rows * 3)) % rows]
        return gradient(["#000000", "#000000", "#a01000", "#ff5000", "#ffc020", "#ffffa0"], np.clip(heat * (n * 0.75 + 0.25), 0, 1))
    return draw


def scene_fireworks(size):
    w, h = size
    rng = np.random.default_rng(11)
    bursts = [(rng.integers(6, w - 6), rng.integers(3, max(h - 5, 4)), i / 8, rgb(PALETTE[i % 5])) for i in range(8)]
    angles = np.linspace(0, 2 * np.pi, 14, endpoint=False)

    def draw(phase):
        out = np.zeros((h, w, 3), np.float32)
        for cx, cy, start, tint in bursts:
            age = ((phase - start) % 1) * 4  # chaque fusée vit un quart de la boucle
            if age >= 1:
                continue
            for trail in range(3):
                r = max(age * 1.4 - trail * 0.12, 0) * h * 0.6
                x = (cx + r * np.cos(angles) * 1.3).round().astype(int)
                yy = (cy + r * np.sin(angles) + age * age * 3).round().astype(int)
                ok = (x >= 0) & (x < w) & (yy >= 0) & (yy < h)
                np.maximum.at(out, (yy[ok], x[ok]), tint * min(1.6 * (1 - age), 1) * (1 - trail / 4))
        return out
    return draw


SCENES = {n[6:]: f for n, f in list(globals().items()) if n.startswith("scene_")}


# --- Texte ------------------------------------------------------------------

@lru_cache(maxsize=256)
def emoji(char: str, height: int) -> Image.Image:
    font = ImageFont.truetype(EMOJI_FONT, EMOJI_SIZE)
    img = Image.new("RGBA", (EMOJI_SIZE * 3, EMOJI_SIZE * 2))
    ImageDraw.Draw(img).text((20, 20), char, font=font, embedded_color=True)
    box = img.getbbox()
    if box is None:
        return Image.new("RGBA", (1, height))
    img = img.crop(box)
    return img.resize((max(round(img.width * height / img.height), 1), height), Image.Resampling.LANCZOS)


class Strip:
    """Texte dessiné une fois : opacité, couleur imposée éventuelle, numéro de lettre par pixel."""

    def __init__(self, message: str, height: int):
        lines = message.split("\n")
        line_h = max(height // len(lines), 5)
        font = load_font(line_h)
        _, top, _, bottom = font.getbbox(REFERENCE)
        rows, count, color = [], 0, None
        gap = max(line_h // 14, 1)

        def write(glyphs, run, x, tint, n):
            """Ajoute les lettres de run, avec un écart constant entre leurs pixels allumés."""
            for ch in run:
                ink = font.getmask(ch, mode="1").getbbox()
                start = font.getbbox(ch, mode="1")[0]
                if ink is None:  # espace
                    x += max(round(font.getlength(ch)) - 1, 1)
                else:
                    glyphs.append((x - start - ink[0], ch, tint, n))
                    x += ink[2] - ink[0] + gap
                n += 1
            return x, n

        for line in lines:
            glyphs, x, pos = [], 0, 0
            for m in [*TOKEN.finditer(line), None]:
                x, count = write(glyphs, line[pos:m.start() if m else len(line)], x, color, count)
                if m is None:
                    break
                pos = m.end()
                if m[1]:
                    img = emoji(m[1], line_h)
                    glyphs.append((x, img, None, count))
                    x += img.width + gap
                    count += 1
                elif m[2] == "/":
                    color = None
                else:
                    try:
                        ImageColor.getrgb(m[2])
                        color = m[2]
                    except ValueError:  # pas une couleur : simple texte entre crochets
                        x, count = write(glyphs, m[0], x, color, count)
            rows.append((glyphs, max(x - gap, 0)))
        self.width, self.height, self.count = max(max(w for _, w in rows), 1), height, count
        shape = (height, self.width)
        self.alpha = np.zeros(shape, np.float32)
        self.fixed = np.zeros((*shape, 3), np.float32)
        self.is_fixed = np.zeros(shape, bool)
        self.letter = np.zeros(shape, int)
        self.ends = [0] * count  # bord droit de chaque lettre
        for i, (glyphs, line_w) in enumerate(rows):
            y = i * line_h + (height - line_h * len(rows)) // 2
            for x, what, tint, n in glyphs:
                x += (self.width - line_w) // 2
                layer = Image.new("RGBA", (self.width, height))
                if isinstance(what, Image.Image):
                    layer.paste(what, (x, y))
                    self.ends[n] = x + what.width
                else:
                    draw = ImageDraw.Draw(layer)
                    draw.fontmode = "1"
                    draw.text((x, y + (line_h - (bottom - top)) // 2 - top), what, font=font, fill=tint or "white")
                    self.ends[n] = x + round(font.getlength(what))
                px = np.asarray(layer, np.float32)
                on = px[..., 3] > 0
                self.alpha[on] = px[..., 3][on] / 255
                self.letter[on] = n
                if tint or isinstance(what, Image.Image):
                    self.fixed[on], self.is_fixed[on] = px[..., :3][on], True

        for n in range(1, count):  # une espace n'a pas de pixels : elle garde le bord précédent
            self.ends[n] = self.ends[n] or self.ends[n - 1]

    def colors(self, fill: str, palette: list, phase: float) -> np.ndarray:
        x = np.arange(self.width)
        if fill == "rainbow":
            out = np.broadcast_to(rainbow(x / 48 - phase), (self.height, self.width, 3))
        elif fill == "gradient":
            out = np.broadcast_to(gradient(palette, x / max(self.width - 1, 1)), (self.height, self.width, 3))
        elif fill == "letters":
            out = np.stack([rgb(c) for c in palette])[self.letter % len(palette)]
        else:
            out = np.broadcast_to(rgb(palette[0]), (self.height, self.width, 3))
        return np.where(self.is_fixed[..., None], self.fixed, out)


def _place(target: tuple[int, int], x: int, y: int, *layers):
    """Pose des calques à (x, y) sur une surface vide de taille (l, h), en rognant ce qui dépasse."""
    w, h = target
    lh, lw = layers[0].shape[:2]
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + lw, w), min(y + lh, h)
    for layer in layers:
        out = np.zeros((h, w, *layer.shape[2:]), np.float32)
        if x1 > x0 and y1 > y0:
            out[y0:y1, x0:x1] = layer[y0 - y:y1 - y, x0 - x:x1 - x]
        yield out


def _border(size, kind: str, color, phase: float) -> tuple[np.ndarray, np.ndarray]:
    """Positions (lignes, colonnes) du contour et couleurs correspondantes."""
    w, h = size
    path = ([(0, x) for x in range(w)] + [(y, w - 1) for y in range(1, h)]
            + [(h - 1, x) for x in range(w - 2, -1, -1)] + [(y, 0) for y in range(h - 2, 0, -1)])
    n = np.arange(len(path))
    if kind == "rainbow":
        tint = rainbow(n / len(path) * 3 - phase)
    elif kind == "chase":
        tint = rgb(color) * (((n - int(phase * 32)) % 8) < 4)[:, None]
    else:
        tint = np.broadcast_to(rgb(color), (len(path), 3))
    return np.array(path), tint


def compose(size: tuple[int, int], *, text="", mode="auto", effect="none", speed=40.0,
            color="#ffffff", colors=None, fill="solid", background="#000000", scene=None,
            border="none", border_color="#ffffff", picture: Animation | None = None) -> Animation:
    width, height = size
    margin = 0 if border == "none" else 1
    left = margin + (picture.frames[0].width + 2 if picture else 0)
    area = (width - left - margin, height - 2 * margin)
    if area[0] < 8:
        raise ValueError("image trop large pour laisser de la place au texte")
    palette = [color] if fill == "solid" else (colors or PALETTE)
    wave = 2 if effect == "wave" else 0
    strip = Strip(text, area[1] - wave) if text.strip() else None

    if mode == "auto":
        mode = "scroll" if strip and strip.width > area[0] and effect != "typewriter" else "static"
    moving = strip is not None and mode != "static" and effect != "typewriter"
    if moving:
        travel = strip.width + area[0] if mode in ("scroll", "scroll_right") else strip.height + area[1]
        if mode in ("up", "down"):
            speed = speed / 4  # le trajet vertical est bien plus court
        step = max(math.ceil(speed * MIN_DELAY_MS / 1000), math.ceil(travel / MAX_FRAMES))
        delay, count = max(round(step * 100 / speed) * 10, 10), math.ceil(travel / step)
    else:
        lively = scene or border in ("chase", "rainbow") or effect != "none" or (strip and fill == "rainbow")
        if picture and not picture.still:
            lively = True
        delay, count = (LOOP_DELAY_MS, round(LOOP_SECONDS * 1000 / LOOP_DELAY_MS)) if lively else (1000, 1)
        if effect == "typewriter" and strip:
            per_letter = max(round(8 / speed * 1000 / LOOP_DELAY_MS), 1)
            count = min(max(strip.count * per_letter + 20, count), MAX_FRAMES)
            per_letter = max((count - 20) / strip.count, 0.1)
    loops = max(round(count * delay / 1000 / LOOP_SECONDS), 1)
    paint = SCENES[scene](size) if scene else None
    clock = np.cumsum([0] + (picture.delays if picture else [])) if picture else None

    frames = []
    for i in range(count):
        phase = i * loops / count % 1
        canvas = np.empty((height, width, 3), np.float32)
        canvas[:] = rgb(background)
        if paint:
            layer = paint(phase)
            canvas = np.maximum(canvas, layer * (0.5 if strip else 1))
        if strip:
            tint, alpha = strip.colors(fill, palette, phase), strip.alpha
            x, y = (area[0] - strip.width) // 2, (area[1] - strip.height) // 2
            if moving:
                done = i * step
                x, y = {"scroll": (area[0] - done, y), "scroll_right": (done - strip.width, y),
                        "up": (x, area[1] - done), "down": (x, done - strip.height)}[mode]
            if effect == "typewriter":
                shown = min(int(i / per_letter) + 1, strip.count)
                alpha = alpha * (strip.letter < shown)
                x = min(max(x, 0), area[0] - strip.ends[shown - 1])
            elif effect == "blink":
                alpha = alpha * (phase * 4 % 1 < 0.6)
            elif effect == "breathe":
                alpha = alpha * (0.6 - 0.4 * math.cos(4 * math.pi * phase))
            alpha, tint = _place(area, x, y, alpha, tint)
            if wave:
                shift = np.round(np.sin(2 * np.pi * (np.arange(area[0]) / 28 + 2 * phase)) * wave).astype(int)
                rows = np.arange(area[1])[:, None] - shift
                ok, cols = (rows >= 0) & (rows < area[1]), np.arange(area[0])
                rows = rows.clip(0, area[1] - 1)
                alpha, tint = alpha[rows, cols] * ok, tint[rows, cols]
            zone = canvas[margin:height - margin, left:width - margin]
            if scene:  # liseré noir pour rester lisible sur le fond
                halo = np.pad(alpha > 0, 1)
                halo = halo[1:-1, 1:-1] | halo[:-2, 1:-1] | halo[2:, 1:-1] | halo[1:-1, :-2] | halo[1:-1, 2:]
                zone[halo] = 0
            zone[:] = zone * (1 - alpha[..., None]) + tint * alpha[..., None]
        if picture:
            k = int(np.searchsorted(clock, (i * delay) % clock[-1], "right")) - 1
            pic = np.asarray(picture.frames[k], np.float32)
            canvas[margin:margin + pic.shape[0], margin:margin + pic.shape[1]] = pic
        if border != "none":
            path, tint = _border(size, border, border_color, phase)
            canvas[path[:, 0], path[:, 1]] = tint
        frames.append(Image.fromarray(canvas.clip(0, 255).astype(np.uint8)))
    return Animation(frames, [delay] * count)
