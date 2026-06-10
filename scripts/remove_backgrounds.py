"""Remove backgrounds from character sprites using edge flood-fill only.

Only pixels connected to the image edges (via similar-colour paths) are
made transparent. Enclosed regions — even if they match background colours —
are left alone. This is conservative: hair gaps may remain, but character
interiors are never touched.
"""
from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("Pillow not installed. Run: pip install Pillow")
    sys.exit(1)

TOLERANCE = 30


def _rgb(img: Image.Image, x: int, y: int) -> tuple[int, int, int]:
    return img.getpixel((x, y))[:3]


def flood_fill_mask(img: Image.Image, tolerance: int = TOLERANCE) -> set[tuple[int, int]]:
    """Return set of (x, y) connected to any image edge via similar-colour paths."""
    w, h = img.size
    if img.mode == "RGBA":
        img = img.convert("RGB")

    pixels = img.load()
    visited: set[tuple[int, int]] = set()
    edge_region: set[tuple[int, int]] = set()

    seeds: list[tuple[int, int, tuple[int, int, int]]] = []
    for x in range(w):
        seeds.append((x, 0, pixels[x, 0][:3]))
        seeds.append((x, h - 1, pixels[x, h - 1][:3]))
    for y in range(h):
        seeds.append((0, y, pixels[0, y][:3]))
        seeds.append((w - 1, y, pixels[w - 1, y][:3]))

    for sx, sy, seed_color in seeds:
        if (sx, sy) in visited:
            continue
        queue: deque[tuple[int, int]] = deque()
        queue.append((sx, sy))
        visited.add((sx, sy))
        edge_region.add((sx, sy))
        sr, sg, sb = seed_color

        while queue:
            x, y = queue.popleft()
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if nx < 0 or nx >= w or ny < 0 or ny >= h:
                    continue
                if (nx, ny) in visited:
                    continue
                pr, pg, pb = pixels[nx, ny][:3]
                if (abs(pr - sr) <= tolerance and
                    abs(pg - sg) <= tolerance and
                    abs(pb - sb) <= tolerance):
                    visited.add((nx, ny))
                    edge_region.add((nx, ny))
                    queue.append((nx, ny))

    return edge_region


def remove_background(img: Image.Image, tolerance: int = TOLERANCE) -> Image.Image:
    rgba = img.convert("RGBA")
    edge_pixels = flood_fill_mask(img, tolerance=tolerance)
    pixels = rgba.load()
    for x, y in edge_pixels:
        r, g, b, _ = pixels[x, y]
        pixels[x, y] = (r, g, b, 0)
    return rgba


def process_sprites(sprites_dir: Path, tolerance: int = TOLERANCE) -> None:
    for png_path in sorted(sprites_dir.glob("*.png")):
        print(f"Processing: {png_path.name} ... ", end="", flush=True)
        img = Image.open(png_path)
        if img.mode == "RGBA":
            alpha = img.getchannel("A")
            if min(alpha.getdata()) < 250:
                print("already has alpha, skipping")
                continue
        rgba_img = remove_background(img, tolerance=tolerance)
        rgba_img.save(png_path)
        alpha_ch = rgba_img.getchannel("A")
        transparent_px = sum(1 for a in alpha_ch.getdata() if a < 250)
        total_px = max(len(list(alpha_ch.getdata())), 1)
        print(f"{transparent_px / total_px * 100:.1f}% transparent")


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    sprites_dir = root / "assets" / "characters" / "sprites"
    if not sprites_dir.exists():
        print(f"Sprites directory not found: {sprites_dir}")
        sys.exit(1)
    process_sprites(sprites_dir)
    print("All done.")


if __name__ == "__main__":
    main()
