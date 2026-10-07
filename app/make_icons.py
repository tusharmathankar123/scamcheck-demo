#!/usr/bin/env python3
"""Draws the app icons into app/static/icons/ (build-time only; needs Pillow).

Run from the project folder:  .venv/bin/python app/make_icons.py
Design: indigo-to-teal gradient with a white check mark, matching the header.
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / "static" / "icons"
INDIGO = (79, 70, 229)
TEAL = (15, 118, 110)
SCALE = 4  # draw large, then downsample for smooth edges


def gradient(size):
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * (size - 1))
            px[x, y] = tuple(round(a + (b - a) * t) for a, b in zip(INDIGO, TEAL))
    return img


def icon(size, rounded=True, safe=1.0):
    big = size * SCALE
    img = gradient(big).convert("RGBA")
    if rounded:
        mask = Image.new("L", (big, big), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, big - 1, big - 1], radius=int(big * 0.22), fill=255)
        img.putalpha(mask)
    # Check mark, scaled into the safe zone (maskable icons keep it inside the central 80%).
    c, s = big / 2, big * safe
    points = [(c - 0.24 * s, c + 0.01 * s), (c - 0.07 * s, c + 0.18 * s), (c + 0.25 * s, c - 0.17 * s)]
    ImageDraw.Draw(img).line(points, fill="white", width=int(0.1 * s), joint="curve")
    r = int(0.05 * s)
    for x, y in (points[0], points[-1]):
        ImageDraw.Draw(img).ellipse([x - r, y - r, x + r, y + r], fill="white")
    return img.resize((size, size), Image.LANCZOS)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    icon(192).save(OUT / "icon-192.png")
    icon(512).save(OUT / "icon-512.png")
    icon(512, rounded=False, safe=0.8).save(OUT / "icon-maskable-512.png")
    icon(180, rounded=False).convert("RGB").save(OUT / "apple-touch-icon.png")  # iOS rounds it itself
    icon(32).save(OUT / "favicon-32.png")
    print("icons written to", OUT)


if __name__ == "__main__":
    main()
