"""Read Bonpreu receipt images: computer-drawn Courier on a fixed grid, so nearest-glyph matching is enough."""
from __future__ import annotations

import io
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

X0, PX, Y0, PY, W, H, PAD, COLS = 5, 6.6, 1, 12.09, 8, 14, 12, 41
MAX_PIXELS = 420 * 8000


def _norm(v):
    v = v - v.mean(-1, keepdims=True)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n < 1e-6, 1, n)


@lru_cache(maxsize=1)
def _glyphs():
    with np.load(Path(__file__).with_name("glyphs.npz")) as z:
        cells = z["cells"].astype(float)
        return _norm(cells.reshape(len(cells), -1)), [chr(c) for c in z["chars"]]


def _cell(a, line, col, dy):
    y, x = PAD + round(Y0 + PY * line) + dy, PAD + round(X0 + PX * col) - 1
    return a[y : y + H, x : x + W]


def read_lines(jpeg: bytes) -> list[str]:
    img = Image.open(io.BytesIO(jpeg))
    # ponytail: grid is hardcoded to Bonpreu's 420 px layout; a redesign shows up as failed sum checks
    if img.width != 420 or img.width * img.height > MAX_PIXELS:
        raise ValueError(f"unexpected receipt size {img.size}")
    a = np.pad(255 - np.array(img.convert("L")).astype(float), PAD)
    ex, chars = _glyphs()
    out = []
    for line in range(int((a.shape[0] - 2 * PAD - 2) / PY)):
        best = None
        for dy in (-1, 0, 1):
            cells = {c: _cell(a, line, c, dy) for c in range(COLS)}
            cols = [c for c, v in cells.items() if (v[2:13, 1:-1] > 110).sum() >= 2]
            if not cols:
                continue
            score = _norm(np.stack([cells[c].ravel() for c in cols])) @ ex.T
            mean = score.max(1).mean()
            if best is None or mean > best[0]:
                best = (mean, cols, score.argmax(1))
        if best is None or best[0] < 0.5:
            out.append("")
            continue
        row = [" "] * COLS
        for c, j in zip(best[1], best[2]):
            row[c] = chars[j]
        # letter/digit look-alikes inside amounts
        out.append(re.sub(r"(?<!\S)[\dlIO]+\.[\dlIO]+(?!\S)",
                          lambda m: m[0].translate(str.maketrans("lIO", "110")), "".join(row).rstrip()))
    return out
