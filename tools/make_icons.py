"""
Draw the SmartPhylo icons (design B "Tree eye") and export PNG / ICO / ICNS.
Usage: python tools/make_icons.py      (needs rsvg-convert and Pillow)
Output: smartphylo_build/assets/icons/{build,view}.{svg,png,ico,icns} and PNG sizes for Linux.
"""
import math
import os
import subprocess

from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "smartphylo_build", "assets", "icons")
TIPS = ["#E24B4A", "#639922", "#EF9F27", "#378ADD", "#7F77DD", "#FAC775"]   # continent colours
THEMES = {"build": ("#26215C", "#EEEDFE"),   # background, tree
          "view": ("#04342C", "#E1F5EE")}


def rng(seed):
    s = seed
    while True:
        s = (s * 16807) % 2147483647
        yield s / 2147483647


def build_tree(n, seed):
    r = rng(seed)

    def node(lo, hi, d):
        if hi - lo <= 1:
            return {"tip": True, "i": lo, "d": d}
        m = lo + 1 + int(next(r) * (hi - lo - 1))
        return {"tip": False, "d": d, "kids": [node(lo, m, d + 1), node(m, hi, d + 1)]}
    return node(0, n, 0)


def max_depth(nd):
    return nd["d"] if nd["tip"] else max(max_depth(k) for k in nd["kids"])


def svg(theme, small=False):
    """small=True: fewer, thicker branches so the icon still reads at 16-32 px."""
    bg, fg = THEMES[theme]
    cx = cy = 128
    if small:
        n, seed, r0, r1, rt, sw, dot = 12, 5, 30, 86, 104, 9, 13
    else:
        n, seed, r0, r1, rt, sw, dot = 30, 11, 22, 90, 102, 3.2, 6.5
    root = build_tree(n, seed)
    D = max_depth(root)
    ang = lambda i: (i + 0.5) / n * 2 * math.pi - math.pi / 2
    rad = lambda d: r0 + (r1 - r0) * d / D
    path = []

    def walk(nd):
        if nd["tip"]:
            nd["a"], nd["r"] = ang(nd["i"]), r1
            return
        for k in nd["kids"]:
            walk(k)
        nd["r"] = rad(nd["d"])
        a0, a1 = nd["kids"][0]["a"], nd["kids"][1]["a"]
        nd["a"] = (a0 + a1) / 2
        R = nd["r"]
        path.append(f"M{cx + R * math.cos(a0):.2f} {cy + R * math.sin(a0):.2f}"
                    f"A{R:.2f} {R:.2f} 0 0 1 {cx + R * math.cos(a1):.2f} {cy + R * math.sin(a1):.2f}")
        for k in nd["kids"]:
            path.append(f"M{cx + R * math.cos(k['a']):.2f} {cy + R * math.sin(k['a']):.2f}"
                        f"L{cx + k['r'] * math.cos(k['a']):.2f} {cy + k['r'] * math.sin(k['a']):.2f}")
    walk(root)
    dots = "".join(f'<circle cx="{cx + rt * math.cos(ang(i)):.2f}" cy="{cy + rt * math.sin(ang(i)):.2f}" '
                   f'r="{dot}" fill="{TIPS[int(i / n * 6) % 6]}"/>' for i in range(n))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">'
            f'<rect width="256" height="256" rx="56" fill="{bg}"/>'
            f'<path d="{"".join(path)}" fill="none" stroke="{fg}" stroke-width="{sw}" stroke-linecap="round"/>'
            f'{dots}<circle cx="128" cy="128" r="{24 if small else 17}" fill="{fg}"/>'
            f'<circle cx="128" cy="128" r="{11 if small else 8}" fill="{bg}"/></svg>')


def main():
    os.makedirs(OUT, exist_ok=True)
    for theme in THEMES:
        sp = os.path.join(OUT, f"{theme}.svg")
        open(sp, "w").write(svg(theme))
        big = os.path.join(OUT, f"{theme}.png")
        subprocess.run(["rsvg-convert", "-w", "1024", "-h", "1024", sp, "-o", big], check=True)
        ss = os.path.join(OUT, f"{theme}-small.svg")
        open(ss, "w").write(svg(theme, small=True))
        im = Image.open(big).convert("RGBA")
        for s in (16, 24, 32, 48, 128, 256):
            subprocess.run(["rsvg-convert", "-w", str(s), "-h", str(s), ss if s <= 32 else sp, "-o",
                            os.path.join(OUT, f"{theme}-{s}.png")], check=True)
        frames = [Image.open(os.path.join(OUT, f"{theme}-{s}.png")).convert("RGBA") for s in (16, 24, 32, 48, 128, 256)]
        frames[-1].save(os.path.join(OUT, f"{theme}.ico"), sizes=[f.size for f in frames], append_images=frames[:-1])
        im.save(os.path.join(OUT, f"{theme}.icns"))
    for f in sorted(os.listdir(OUT)):
        print(f, os.path.getsize(os.path.join(OUT, f)))


if __name__ == "__main__":
    main()
