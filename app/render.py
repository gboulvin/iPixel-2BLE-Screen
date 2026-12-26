"""Rendu du texte et des images sur la grande surface, découpe et encodage GIF."""
import io
import math
import os
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageSequence

FONT = os.environ.get("FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
MIN_DELAY_MS = 40
MAX_FRAMES = 400
Box = tuple[int, int, int, int]


@dataclass
class Animation:
    frames: list[Image.Image]
    delays: list[int]  # ms

    @property
    def still(self) -> bool:
        return len(self.frames) == 1


def layout_boxes(sizes: list[tuple[int, int]], layout: str) -> list[Box]:
    boxes, pos = [], 0
    for w, h in sizes:
        boxes.append((pos, 0, pos + w, h) if layout == "horizontal" else (0, pos, w, pos + h))
        pos += w if layout == "horizontal" else h
    return boxes


def _font(line_height: int) -> ImageFont.FreeTypeFont:
    """Plus grande taille dont accents et jambages tiennent dans la ligne."""
    best = ImageFont.truetype(FONT, 5)
    for size in range(6, line_height * 2):
        font = ImageFont.truetype(FONT, size)
        _, top, _, bottom = font.getbbox("ÉÀÊÇgjpqy|")
        if bottom - top > line_height:
            break
        best = font
    return best


def text(message: str, size: tuple[int, int], *, color="#ffffff", background="#000000",
         mode="auto", speed=40) -> Animation:
    """mode : auto (défile si trop long), static ou scroll. speed : pixels par seconde."""
    width, height = size
    lines = message.split("\n")
    line_height = height // len(lines)
    font = _font(line_height)
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    probe.fontmode = "1"
    widths = [math.ceil(probe.textlength(line, font=font)) for line in lines]
    _, top, _, bottom = font.getbbox("ÉÀÊÇgjpqy|")
    scroll = mode == "scroll" or (mode == "auto" and max(widths) > width)

    strip_width = max(widths) if scroll else width
    strip = Image.new("RGB", (max(strip_width, 1), height), background)
    draw = ImageDraw.Draw(strip)
    draw.fontmode = "1"  # pas de lissage : plus net sur des LED
    for i, (line, line_width) in enumerate(zip(lines, widths)):
        y = i * line_height + (line_height - (bottom - top)) // 2 - top
        draw.text((0 if scroll else (width - line_width) // 2, y), line, font=font, fill=color)
    if not scroll:
        return Animation([strip], [1000])

    travel = strip.width + width
    step = max(math.ceil(speed * MIN_DELAY_MS / 1000), math.ceil(travel / MAX_FRAMES))
    delay = max(round(step * 100 / speed) * 10, 10)
    frames = []
    for offset in range(0, travel, step):
        frame = Image.new("RGB", size, background)
        frame.paste(strip, (width - offset, 0))
        frames.append(frame)
    return Animation(frames, [delay] * len(frames))


def image(data: bytes, size: tuple[int, int], fit="contain") -> Animation:
    resize = {"contain": ImageOps.pad, "cover": ImageOps.fit,
              "stretch": lambda im, s, method: im.resize(s, method)}[fit]
    frames, delays = [], []
    with Image.open(io.BytesIO(data)) as source:
        if getattr(source, "n_frames", 1) > MAX_FRAMES:
            raise ValueError(f"animation trop longue ({source.n_frames} images, maximum {MAX_FRAMES})")
        for frame in ImageSequence.Iterator(source):
            delays.append(max(round(frame.info.get("duration", 100) / 10) * 10, 20))
            rgba = frame.convert("RGBA")
            flat = Image.alpha_composite(Image.new("RGBA", rgba.size, "black"), rgba).convert("RGB")
            frames.append(resize(flat, size, method=Image.Resampling.LANCZOS)
                          if fit != "stretch" else resize(flat, size, Image.Resampling.LANCZOS))
    return Animation(frames, delays)


def to_gif(anim: Animation, box: Box | None = None) -> bytes:
    frames = [f.crop(box) if box else f for f in anim.frames]
    out = io.BytesIO()
    # Pillow fusionne les images identiques : une moitié immobile devient un GIF fixe.
    if all(f.tobytes() == frames[0].tobytes() for f in frames[1:]):
        frames[0].quantize(256).save(out, "GIF", duration=min(sum(anim.delays), 60000), loop=0)
    else:
        first, *rest = [f.quantize(256) for f in frames]
        first.save(out, "GIF", save_all=True, append_images=rest, duration=anim.delays,
                   loop=0, disposal=2, optimize=False)
    return out.getvalue()
