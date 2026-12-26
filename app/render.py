"""Images, polices, découpe et encodage GIF."""
import io
import os
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image, ImageFont, ImageOps, ImageSequence

FONT = os.environ.get("FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
REFERENCE = "ÉÀÊÇgjpqy|"
MIN_DELAY_MS = 40
MAX_FRAMES = 400
FITS = ("contain", "cover", "stretch")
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


@lru_cache(maxsize=64)
def load_font(line_height: int) -> ImageFont.FreeTypeFont:
    """Plus grande taille dont accents et jambages tiennent dans la ligne."""
    best = ImageFont.truetype(FONT, 5)
    for size in range(6, line_height * 2):
        font = ImageFont.truetype(FONT, size)
        _, top, _, bottom = font.getbbox(REFERENCE)
        if bottom - top > line_height:
            break
        best = font
    return best


def load(data: bytes) -> Animation:
    """Lit une image fixe ou animée, sur fond noir."""
    frames, delays = [], []
    with Image.open(io.BytesIO(data)) as source:
        if getattr(source, "n_frames", 1) > MAX_FRAMES:
            raise ValueError(f"animation trop longue ({source.n_frames} images, maximum {MAX_FRAMES})")
        for frame in ImageSequence.Iterator(source):
            delays.append(max(round(frame.info.get("duration", 100) / 10) * 10, 20))
            rgba = frame.convert("RGBA")
            rgba.thumbnail((1024, 1024))  # inutile de garder plus pour quelques LED
            frames.append(Image.alpha_composite(Image.new("RGBA", rgba.size, "black"), rgba).convert("RGB"))
    return Animation(frames, delays)


def image(data: bytes, size: tuple[int, int], fit="contain") -> Animation:
    resize = {"contain": ImageOps.pad, "cover": ImageOps.fit, "stretch": Image.Image.resize}[fit]
    source = load(data)
    return Animation([resize(f, size, Image.Resampling.LANCZOS) for f in source.frames], source.delays)


def thumbnail(anim: Animation, box: tuple[int, int]) -> Animation:
    """Réduit une image pour la placer à côté du texte."""
    w, h = anim.frames[0].size
    ratio = min(box[0] / w, box[1] / h)
    size = max(round(w * ratio), 1), max(round(h * ratio), 1)
    return Animation([f.resize(size, Image.Resampling.LANCZOS) for f in anim.frames], anim.delays)


def _quantize(frames: list[Image.Image], colors: int) -> list[Image.Image]:
    """Une seule palette pour toute l'animation : bien plus court à transmettre."""
    pixels = np.concatenate([np.asarray(f).reshape(-1, 3) for f in frames])
    exact = np.unique(pixels, axis=0)
    if len(exact) <= 256:
        palette = Image.new("P", (1, 1))
        palette.putpalette(np.resize(exact, (256, 3)).astype(np.uint8).tobytes())
    else:
        sample = pixels[::max(len(pixels) // 100_000, 1)]
        palette = Image.fromarray(sample[None]).quantize(colors, Image.Quantize.MEDIANCUT)
    return [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]


def to_gif(anim: Animation, box: Box | None = None) -> bytes:
    frames = [f.crop(box) if box else f for f in anim.frames]
    out = io.BytesIO()
    # Pillow fusionne les images identiques : une moitié immobile devient un GIF fixe.
    if all(f.tobytes() == frames[0].tobytes() for f in frames[1:]):
        _quantize(frames[:1], 256)[0].save(out, "GIF", duration=min(sum(anim.delays), 60000), loop=0)
    else:
        first, *rest = _quantize(frames, 96)
        first.save(out, "GIF", save_all=True, append_images=rest, duration=anim.delays,
                   loop=0, disposal=2, optimize=False)
    return out.getvalue()
