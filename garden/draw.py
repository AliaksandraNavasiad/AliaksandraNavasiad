"""Draws assets/garden.svg and assets/garden-mobile.svg from the owner's real contributions.

One plant per month for the last 12 months, taller in busier months. Runs daily in
.github/workflows/garden.yml and needs only Python.
  GITHUB_TOKEN=... python3 garden/draw.py            real numbers from GitHub
  python3 garden/draw.py --sample 987 46,62,...      12 made-up months, oldest first
"""
import json
import math
import os
import random
import sys
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LETTERS = json.loads((ROOT / "garden/letters.json").read_text())
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
INK, PAPER, ORANGE, BLUE = "#141413", "#FAF9F5", "#D97757", "#6A9BCC"
SUB = "One plant per month. The busier the month, the taller it grows."
CSS = (
    "@keyframes grow{0%{transform:scale(.3)}9%{transform:scale(1.05)}12%,93%{transform:scale(1)}100%{transform:scale(.3)}}"
    "@keyframes sway{from{transform:rotate(-1.6deg)}to{transform:rotate(1.6deg)}}"
    ".pl{animation:grow 15s ease-in-out infinite both}"
    ".sw{transform-origin:inherit;animation:sway 2.6s ease-in-out infinite alternate}"
    "@media (prefers-reduced-motion:reduce){.pl,.sw{animation:none}}"
)


def contributions(login, token):
    """Total for the last year and the last 12 calendar months as [(month index, count)], oldest first."""
    query = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
      totalContributions weeks{contributionDays{date contributionCount}}}}}}"""
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": {"login": login}}).encode(),
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        answer = json.load(response)
    if answer.get("errors") or not answer["data"]["user"]:
        sys.exit(f"GitHub did not return contributions: {answer}")
    calendar = answer["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [d for w in calendar["weeks"] for d in w["contributionDays"]]
    return calendar["totalContributions"], by_month(days)


def by_month(days):
    last = date.fromisoformat(max(d["date"] for d in days))
    keys = [divmod(last.year * 12 + last.month - 1 - back, 12) for back in range(11, -1, -1)]
    counts = dict.fromkeys(keys, 0)
    for d in days:
        day = date.fromisoformat(d["date"])
        if (day.year, day.month - 1) in counts:
            counts[day.year, day.month - 1] += d["contributionCount"]
    return [(month, count) for (_, month), count in counts.items()]


# ---- drawing: wobbly ink lines and cut-paper shapes ----

def num(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def spline(points, closed=False, step=5):
    n, out = len(points), []
    at = (lambda j: points[j % n]) if closed else (lambda j: points[max(0, min(n - 1, j))])
    mix = lambda p, q, a, b, t: tuple(((b - t) * u + (t - a) * v) / (b - a) for u, v in zip(p, q))
    for i in range(n if closed else n - 1):
        a, b, c, d = at(i - 1), at(i), at(i + 1), at(i + 2)
        t1 = max(math.dist(a, b), 1e-3) ** 0.5
        t2 = t1 + max(math.dist(b, c), 1e-3) ** 0.5
        t3 = t2 + max(math.dist(c, d), 1e-3) ** 0.5
        m = max(2, int(math.dist(b, c) / step))
        for k in range(m):
            t = t1 + (t2 - t1) * k / m
            p, q, r = mix(a, b, 0, t1, t), mix(b, c, t1, t2, t), mix(c, d, t2, t3, t)
            out.append(mix(mix(p, q, 0, t2, t), mix(q, r, t1, t3, t), t1, t2, t))
    out.append(tuple(points[0 if closed else -1]))
    return out


def outline(points):
    mids = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(points, points[1:] + points[:1])]
    d = f"M{num(mids[-1][0])} {num(mids[-1][1])}"
    for p, m in zip(points, mids):
        d += f"Q{num(p[0])} {num(p[1])} {num(m[0])} {num(m[1])}"
    return d + "Z"


class Pen:
    def __init__(self, seed):
        self.random = random.Random(seed)
        self.out = []

    def take(self):
        out, self.out = "".join(self.out), []
        return out

    def noise(self, n, per):
        k = max(2, int(n / per) + 2)
        v = [self.random.uniform(-1, 1) for _ in range(k + 1)]
        out = []
        for i in range(n):
            x = k * i / (n - 1)
            j = min(int(x), k - 1)
            out.append(v[j] + (v[j + 1] - v[j]) * (x - j))
        return out

    def blob(self, points, colour=PAPER):
        self.out.append(f'<path fill="{colour}" d="{outline(spline(points, True)[:-1])}"/>')

    def dot(self, x, y, r, colour=PAPER, n=11):
        wobble = lambda: r * (1 + self.random.uniform(-0.05, 0.05))
        turns = [2 * math.pi * i / n for i in range(n)]
        self.blob([(x + wobble() * math.cos(q), y + wobble() * math.sin(q)) for q in turns], colour)

    def ink(self, points, width):
        line = spline(points)
        n = len(line)
        ends = [(line[max(i - 1, 0)], line[min(i + 1, n - 1)]) for i in range(n)]
        unit = [((b[0] - a[0]) / (math.dist(a, b) or 1), (b[1] - a[1]) / (math.dist(a, b) or 1)) for a, b in ends]
        shift = [v * 0.5 for v in self.noise(n, 7)]
        half = [width / 2 * (1 + 0.2 * v) for v in self.noise(n, 5)]
        side = lambda s: [(p[0] - u[1] * (o + s * h), p[1] + u[0] * (o + s * h)) for p, u, o, h in zip(line, unit, shift, half)]
        tip = lambda i, s: (line[i][0] + s * unit[i][0] * half[i] * 0.8, line[i][1] + s * unit[i][1] * half[i] * 0.8)
        self.out.append(f'<path fill="{INK}" d="{outline([tip(0, -1)] + side(1) + [tip(-1, 1)] + side(-1)[::-1])}"/>')

    def leaf(self, x, y, s, l):
        self.blob([(x, y), (x + s * l * .35, y - l * .42), (x + s * l * .8, y - l * .62), (x + s * l * 1.05, y - l * .66),
                   (x + s * l * .92, y - l * .36), (x + s * l * .5, y - l * .02)])
        self.ink([(x, y), (x + s * l * .4, y - l * .24), (x + s * l * .78, y - l * .5)], 2.6)

    def plant(self, x, ground, share, top, k):
        """share: 0 for an empty month to 1 for the busiest. A square root of the count, so one
        very busy month does not flatten the others."""
        height = (34 + share * 122) * k
        sway = self.random.uniform(-4, 4)
        stem = lambda t: (x + sway * math.sin(t * math.pi), ground - height * t)
        n = 1 + round(share * 4)
        for i in range(n):
            t, length = .2 + .62 * i / n, (25 - 9 * i / n) * k
            self.leaf(*stem(t), 1 if i % 2 else -1, length)
            self.leaf(*stem(t + .07), -1 if i % 2 else 1, length)
        self.ink([stem(i / 5) for i in range(6)], 4.6)
        hx, hy = stem(1)
        if top:
            for i in range(7):
                q = i * 2 * math.pi / 7
                self.dot(hx + 12 * k * math.cos(q), hy - 4 + 12 * k * math.sin(q), 8 * k, n=8)
            self.dot(hx, hy - 4, 7 * k, ORANGE)
        elif share > .6:
            self.dot(hx, hy - 3, 9 * k)
            self.dot(hx, hy - 3, 3.6 * k, INK)
        else:
            self.leaf(hx, hy + 3, 1, 15 * k)
            self.leaf(hx, hy + 3, -1, 15 * k)


class Type:
    """Text as outlines, so it looks the same on every device."""
    def __init__(self):
        self.defs, self.out = {}, []

    def write(self, font, size, texts, x, base, centre=False):
        f = LETTERS[font]
        scale, pos, uses = size / f["unitsPerEm"], 0, ""
        for t in texts:
            for glyph, gx in f["runs"][t]["glyphs"]:
                if f["shapes"][glyph]:
                    name = self.defs.setdefault((font, glyph), f"g{len(self.defs)}")
                    uses += f'<use href="#{name}" x="{pos + gx}"/>'
            pos += f["runs"][t]["width"]
        if centre:
            x -= pos * scale / 2
        self.out.append(f'<g transform="matrix({scale:.5g} 0 0 -{scale:.5g} {num(x)} {num(base)})">{uses}</g>')

    def shapes(self):
        return "".join(f'<path id="{i}" d="{LETTERS[f]["shapes"][g]}"/>' for (f, g), i in self.defs.items())


def garden(total, months, phone):
    count = f"{total:,}"
    margin, width, k, height = (20, 358, .9, 616) if phone else (24, 800, 1, 356)
    grounds = (332, 562) if phone else (298,)
    per_row = 12 // len(grounds)
    text, pen, art = Type(), Pen(21), ""
    if phone:
        text.write("title", 30, [*count, " contributions"], margin, 47)
        text.write("title", 30, ["in the last year"], margin, 80.6)
        text.write("text", 16, ["One plant per month."], margin, 115.2)
        text.write("text", 16, ["The busier the month, the taller it grows."], margin, 137.6)
    else:
        text.write("title", 30, [*count, " contributions in the last year"], margin, 51)
        text.write("text", 16, [SUB], margin, 85.6)
    most = max(c for _, c in months) or 1
    best = max(range(12), key=lambda i: months[i][1])
    for i, (month, c) in enumerate(months):
        ground = grounds[i // per_row]
        x = margin + (width - 2 * margin) / per_row * (i % per_row + .5)
        pen.plant(x, ground, math.sqrt(c / most), i == best and c > 0, k)
        art += f'<g class="pl" style="transform-origin:{num(x)}px {num(ground)}px;animation-delay:{i * .22:.2f}s">'
        # the breeze passes from left to right
        art += f'<g class="sw" style="animation-delay:{i * .3 - 5.2:.2f}s">{pen.take()}</g></g>'
        text.write("month", 15, [MONTHS[month]], x, ground + 29, centre=True)
    for g in grounds:
        pen.ink([(margin + 2, g + 1), (width * .3, g + 3), (width * .6, g), (width - margin - 2, g + 2)], 6)
    art += pen.take()
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height + 3}" viewBox="0 0 {width} {height + 3}" '
        f'fill="{INK}" role="img"><title>{count} contributions in the last year. {SUB}</title><style>{CSS}</style>'
        f'<defs>{text.shapes()}</defs><rect width="{width}" height="{height}" rx="16" fill="{BLUE}"/>{"".join(text.out)}{art}</svg>\n'
    )


def main():
    if sys.argv[1:2] == ["--sample"]:
        total, months = int(sys.argv[2]), list(enumerate(map(int, sys.argv[3].split(","))))
    else:
        total, months = contributions(os.environ["GITHUB_REPOSITORY_OWNER"], os.environ["GITHUB_TOKEN"])
    print(total, "contributions;", ", ".join(f"{MONTHS[m]} {c}" for m, c in months))
    for name, phone in (("garden", False), ("garden-mobile", True)):
        (ROOT / f"assets/{name}.svg").write_text(garden(total, months, phone))


if __name__ == "__main__":
    main()
