"""Perceptual hashing of page screenshots to spot layout redesigns before selectors break."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

HASH_SIZE = 8
# Of 64 bits; text-only changes (prices, stock) move a handful, a redesign moves many more.
DRIFT_THRESHOLD = 14


def dhash(image_path: Path) -> str:
    """Difference hash: compare horizontally adjacent pixels of a 9x8 grayscale thumbnail."""
    with Image.open(image_path) as image:
        thumb = image.convert("L").resize((HASH_SIZE + 1, HASH_SIZE), Image.Resampling.LANCZOS)
        pixels = thumb.tobytes()
    bits = 0
    for row in range(HASH_SIZE):
        for col in range(HASH_SIZE):
            left = pixels[row * (HASH_SIZE + 1) + col]
            right = pixels[row * (HASH_SIZE + 1) + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return f"{bits:016x}"


def hamming(a: str, b: str) -> int:
    return (int(a, 16) ^ int(b, 16)).bit_count()
