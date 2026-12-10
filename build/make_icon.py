"""Erzeugt icon.ico (Akzent-Quadrat mit abgerundeten Ecken + weisses Blatt) ohne Zusatzpakete."""
import struct
import zlib
import sys

ACCENT = (0x5B, 0x4F, 0xE5)


def png(size):
    s = size
    r = s * 0.22
    rows = []
    for y in range(s):
        row = bytearray([0])
        for x in range(s):
            cx, cy = x + 0.5, y + 0.5
            # abgerundetes Quadrat (Kantenglaettung ueber Distanz)
            dx = max(r - cx, cx - (s - r), 0)
            dy = max(r - cy, cy - (s - r), 0)
            d = (dx * dx + dy * dy) ** 0.5
            a = max(0.0, min(1.0, r - d + 0.5)) if (dx or dy) else 1.0
            col = ACCENT
            # weisses Blatt
            if 0.30 * s <= cx <= 0.70 * s and 0.20 * s <= cy <= 0.80 * s:
                col = (255, 255, 255)
                # Textzeilen
                for ly in (0.36, 0.48, 0.60):
                    if 0.38 * s <= cx <= 0.62 * s and ly * s <= cy <= (ly + 0.05) * s:
                        col = ACCENT
            row += bytes(col) + bytes([int(255 * a)])
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", s, s, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


sizes = [16, 24, 32, 48, 64, 128, 256]
imgs = [png(s) for s in sizes]
out = struct.pack("<HHH", 0, 1, len(sizes))
off = 6 + 16 * len(sizes)
for s, d in zip(sizes, imgs):
    out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(d), off)
    off += len(d)
open(sys.argv[1], "wb").write(out + b"".join(imgs))
if len(sys.argv) > 2:
    open(sys.argv[2], "wb").write(png(64))   # Fenster-Icon fuer den Installer
if len(sys.argv) > 3:
    open(sys.argv[3], "wb").write(png(512))  # App-Icon fuer macOS / Linux
print("ok")
