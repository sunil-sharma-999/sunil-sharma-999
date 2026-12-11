"""Apply reproducible retro effects to an existing One Piece anime still.

Run: uv run --with pillow scripts/render-going-merry.py
Source page: https://el-blog-de-once-piece.blogspot.com/2012/04/going-merry.html
"""

from pathlib import Path

from PIL import Image, ImageEnhance


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "going-merry-original.png"
OUTPUT = ROOT / "github-profile-header-going-merry-retro.png"


def render():
    with Image.open(SOURCE) as original:
        image = original.convert("RGB")
    # Keep the figurehead, sail emblem and waterline in the banner crop.
    image = image.crop((0, 70, image.width, 790))
    small = image.resize((400, 180), Image.Resampling.LANCZOS)
    small = ImageEnhance.Color(small).enhance(.86)
    small = ImageEnhance.Contrast(small).enhance(1.08)
    palette = small.quantize(colors=24, method=Image.Quantize.MEDIANCUT)
    pixels = small.quantize(palette=palette, dither=Image.Dither.FLOYDSTEINBERG)
    output = pixels.resize((1200, 540), Image.Resampling.NEAREST)
    output.save(OUTPUT, optimize=True)
    print(f"Saved {OUTPUT.name}: {output.width}×{output.height}, 24-color palette")


if __name__ == "__main__":
    render()
