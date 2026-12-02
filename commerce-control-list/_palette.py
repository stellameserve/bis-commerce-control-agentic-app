"""Score candidate severity palettes for a dark background. Throwaway.

Checks, per palette:
  * WCAG contrast of the fill against the dark basemap
  * WCAG contrast of the console chip's dark label text on the fill
  * smallest CIE76 dE between any two classes, as seen normally and
    under deuteranopia, protanopia and tritanopia (Machado 2009)
"""
from itertools import combinations

BASEMAP = "#1f2430"   # Esri dark gray canvas, roughly
CHIP_FG = "#0e1621"   # console sets the chip label to the panel colour

CVD = {
    "deuteranopia": ((0.367322, 0.860646, -0.227968),
                     (0.280085, 0.672501, 0.047413),
                     (-0.011820, 0.042940, 0.968881)),
    "protanopia":   ((0.152286, 1.052583, -0.204868),
                     (0.114503, 0.786281, 0.099216),
                     (-0.003882, -0.048116, 1.051998)),
    "tritanopia":   ((1.255528, -0.076749, -0.178779),
                     (-0.078411, 0.930809, 0.147602),
                     (0.004733, 0.691367, 0.303900)),
}

def srgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))

def lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def luminance(h):
    r, g, b = (lin(c) for c in srgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b

def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)

def lab(rgb_lin):
    r, g, b = rgb_lin
    x = 0.4124 * r + 0.3576 * g + 0.1805 * b
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = 0.0193 * r + 0.1192 * g + 0.9505 * b
    wx, wy, wz = 0.95047, 1.0, 1.08883
    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x / wx), f(y / wy), f(z / wz)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))

def simulate(h, matrix):
    v = [lin(c) for c in srgb(h)]
    return tuple(sum(m[i] * v[i] for i in range(3)) for m in matrix)

def de(c1, c2):
    return sum((a - b) ** 2 for a, b in zip(c1, c2)) ** 0.5

PALETTES = {
    "current": {"EMBARGO": "#e05a52", "HIGH": "#e0a341",
                "MODERATE": "#5b9bd5", "LOW": "#5fae7e"},
    "ember": {"EMBARGO": "#ff6b6b", "HIGH": "#e8a33d",
              "MODERATE": "#5f9ed6", "LOW": "#4f8f7a"},
    "muted intel": {"EMBARGO": "#c25c62", "HIGH": "#c9954e",
                    "MODERATE": "#6b8fae", "LOW": "#5e8577"},
    "heat, no green": {"EMBARGO": "#e4645e", "HIGH": "#e2a25a",
                       "MODERATE": "#7fa8bd", "LOW": "#4a6b7c"},
}

for name, pal in PALETTES.items():
    print(f"\n{name.upper()}")
    print(f"  {'class':<9} {'hex':<9} {'vs basemap':>10} {'chip text':>10}")
    for k, v in pal.items():
        print(f"  {k:<9} {v:<9} {contrast(v, BASEMAP):>9.2f}: "
              f"{contrast(v, CHIP_FG):>9.2f}:")

    for mode, matrix in [("normal", None)] + list(CVD.items()):
        labs = {}
        for k, v in pal.items():
            labs[k] = lab(simulate(v, matrix) if matrix
                          else tuple(lin(c) for c in srgb(v)))
        worst, pair = 999, None
        for a, b in combinations(pal, 2):
            d = de(labs[a], labs[b])
            if d < worst:
                worst, pair = d, (a, b)
        flag = "  <-- too close" if worst < 20 else ""
        print(f"  min dE {mode:<13} {worst:>5.1f}  ({pair[0]} vs {pair[1]}){flag}")
