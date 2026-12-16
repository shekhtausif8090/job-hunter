"""Draws the app icon (a magnifying glass) as PNG files using only the stdlib.

Usage: python tools/make_icons.py
"""
import math
import struct
import zlib
from pathlib import Path

BLUE, WHITE = (11, 107, 203), (255, 255, 255)


def pixel(x, y, size, safe):
    """Colour at (x, y); `safe` shrinks the glyph for maskable icons."""
    u = (x + 0.5) / size
    v = (y + 0.5) / size
    s = safe  # glyph scale around the centre
    u, v = (u - 0.5) / s + 0.5, (v - 0.5) / s + 0.5
    ring = abs(math.hypot(u - 0.44, v - 0.44) - 0.207) <= 0.039
    # distance to the handle segment from (0.60, 0.60) to (0.78, 0.78)
    px, py, ax, ay, bx, by = u, v, 0.60, 0.60, 0.78, 0.78
    t = max(0, min(1, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)))
    handle = math.hypot(px - (ax + t * (bx - ax)), py - (ay + t * (by - ay))) <= 0.043
    return WHITE if ring or handle else BLUE


def png(path: Path, size: int, safe: float = 1.0, round_corners: bool = True):
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            r, g, b = pixel(x, y, size, safe)
            a = 255
            if round_corners:  # soft rounded square so it also looks right unmasked
                cx, cy, rad = abs(x + 0.5 - size / 2), abs(y + 0.5 - size / 2), size * 0.1875
                lim = size / 2 - rad
                if cx > lim and cy > lim and math.hypot(cx - lim, cy - lim) > rad:
                    a = 0
            row += bytes((r, g, b, a))
        rows.append(bytes(row))

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    data = (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
            + chunk(b"IEND", b""))
    path.write_bytes(data)


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "site" / "icons"
    out.mkdir(parents=True, exist_ok=True)
    png(out / "icon-192.png", 192)
    png(out / "icon-512.png", 512)
    png(out / "apple-touch-icon.png", 180, round_corners=False)
    png(out / "maskable-512.png", 512, safe=0.72, round_corners=False)
    print("icons written to", out)
