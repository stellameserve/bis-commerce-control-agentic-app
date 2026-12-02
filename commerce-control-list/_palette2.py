"""Round 2: palettes designed so lightness, not hue, carries the order.

Under colour-vision deficiency hue collapses but lightness survives,
so a monotonic L* ramp stays readable. Green is dropped entirely —
red against green was what sank every round-1 candidate under
protanopia.
"""
from itertools import combinations

BASEMAP = "#1f2430"
CHIP_FG = "#0e1621"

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
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)

def lab(v):
    r, g, b = v
    x = 0.4124 * r + 0.3576 * g + 0.1805 * b
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = 0.0193 * r + 0.1192 * g + 0.9505 * b
    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x / 0.95047), f(y), f(z / 1.08883)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))

def simulate(h, m):
    v = [lin(c) for c in srgb(h)]
    return tuple(sum(m[i] * v[i] for i in range(3)) for m in v and m)

def sim(h, m):
    v = [lin(c) for c in srgb(h)]
    return tuple(sum(row[i] * v[i] for i in range(3)) for row in m)

def de(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5

ORDER = ["LOW", "MODERATE", "HIGH", "EMBARGO"]

PALETTES = {
    # steel -> cyan -> amber -> crimson, lightness climbing with severity
    "beacon": {"LOW": "#6b7f95", "MODERATE": "#4aa8c9",
               "HIGH": "#f0b03e", "EMBARGO": "#f2566e"},
    # same idea, warmer and softer
    "signal": {"LOW": "#77889c", "MODERATE": "#5eb3cc",
               "HIGH": "#eda94a", "EMBARGO": "#ec5f72"},
    # amber-dominant, embargo pushed to magenta for CVD separation
    "ember2": {"LOW": "#5f7690", "MODERATE": "#59a6bf",
               "HIGH": "#f2b347", "EMBARGO": "#e8446b"},
    # high-contrast, slightly punchier for a very dark basemap
    "watch": {"LOW": "#7a8ca3", "MODERATE": "#46b0d0",
              "HIGH": "#ffc04d", "EMBARGO": "#ff5c7a"},
}

for name, pal in PALETTES.items():
    print(f"\n{name.upper()}")
    print(f"  {'class':<9} {'hex':<9} {'L*':>6} {'basemap':>8} {'chip':>7}")
    prev = -1
    mono = True
    for k in ORDER:
        v = pal[k]
        el = lab(tuple(lin(c) for c in srgb(v)))[0]
        if el <= prev:
            mono = False
        prev = el
        cb = contrast(v, BASEMAP)
        flag = " low" if cb < 3.5 else ""
        print(f"  {k:<9} {v:<9} {el:>6.1f} {cb:>8.2f} "
              f"{contrast(v, CHIP_FG):>7.2f}{flag}")
    print(f"  lightness climbs with severity: {mono}")

    ok = True
    for mode, m in [("normal", None)] + list(CVD.items()):
        labs = {k: lab(sim(v, m) if m else tuple(lin(c) for c in srgb(v)))
                for k, v in pal.items()}
        worst, pair = 999, None
        for a, b in combinations(pal, 2):
            d = de(labs[a], labs[b])
            if d < worst:
                worst, pair = d, (a, b)
        if worst < 20:
            ok = False
        print(f"  min dE {mode:<13} {worst:>5.1f}  ({pair[0]} vs {pair[1]})"
              f"{'  <-- too close' if worst < 20 else ''}")
    print(f"  VERDICT: {'passes' if ok and mono else 'fails'}")
