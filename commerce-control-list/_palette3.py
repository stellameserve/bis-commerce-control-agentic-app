"""Round 3. Requirement: min dE >= 20 in normal vision and all three
CVD types, and >= 3.5 contrast against the dark basemap. Strict
monotonic lightness is dropped — it forced LOW and MODERATE into the
same blue, which is what failed round 2. Separation now comes from
chroma as well: LOW is near-neutral, MODERATE is saturated."""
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

def contrast(a, b):
    def lum(h):
        r, g, bl = (lin(c) for c in srgb(h))
        return 0.2126 * r + 0.7152 * g + 0.0722 * bl
    la, lb = lum(a), lum(b)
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

def sim(h, m):
    v = [lin(c) for c in srgb(h)]
    return tuple(sum(row[i] * v[i] for i in range(3)) for row in m)

def de(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5

ORDER = ["LOW", "MODERATE", "HIGH", "EMBARGO"]

PALETTES = {
    "slate": {"LOW": "#94a3b2", "MODERATE": "#3d8fd1",
              "HIGH": "#f0b03e", "EMBARGO": "#ef5a6e"},
    "pewter": {"LOW": "#8d97a1", "MODERATE": "#3f94c9",
               "HIGH": "#eeb04a", "EMBARGO": "#e8566a"},
    "dusk": {"LOW": "#7f8a99", "MODERATE": "#4f86e0",
             "HIGH": "#efb146", "EMBARGO": "#f05f73"},
    "stone": {"LOW": "#9aa5ad", "MODERATE": "#3a9bd9",
              "HIGH": "#f5b942", "EMBARGO": "#ee5568"},
    "harbor": {"LOW": "#8a97a4", "MODERATE": "#2f8fd6",
               "HIGH": "#f2b54a", "EMBARGO": "#f25c74"},
}

for name, pal in PALETTES.items():
    ok = True
    rows, verdicts = [], []
    for k in ORDER:
        v = pal[k]
        el = lab(tuple(lin(c) for c in srgb(v)))[0]
        cb = contrast(v, BASEMAP)
        if cb < 3.5:
            ok = False
        rows.append(f"  {k:<9} {v:<9} {el:>6.1f} {cb:>8.2f} "
                    f"{contrast(v, CHIP_FG):>7.2f}"
                    f"{'  LOW CONTRAST' if cb < 3.5 else ''}")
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
        verdicts.append(f"  min dE {mode:<13} {worst:>5.1f}  "
                        f"({pair[0]} vs {pair[1]})"
                        f"{'  <-- too close' if worst < 20 else ''}")
    print(f"\n{name.upper()}   {'PASSES' if ok else 'fails'}")
    print(f"  {'class':<9} {'hex':<9} {'L*':>6} {'basemap':>8} {'chip':>7}")
    print("\n".join(rows))
    print("\n".join(verdicts))
