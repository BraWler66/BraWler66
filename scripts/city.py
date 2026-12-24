"""Draws assets/city.svg: one building for every day with contributions in the last year.

Standard library only. Needs GITHUB_TOKEN. Usage: python scripts/city.py [user]
"""
import base64
import datetime as dt
import json
import math
import os
import sys
import urllib.request
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
W, H = 1200, 570
U = (18.9, 4.4)    # one week along the street
V = (-13.0, 10.2)  # one day towards the viewer
ORIGIN = (150, 176)
TALLEST = 135

# (top, front, side) for each level, quiet to busy
PAINT = [
    ("#8fc4ab", "#6ba58b", "#4d8a70"),
    ("#c9e2d5", "#a3c6b5", "#7fa896"),
    ("#ffffff", "#dfe8e1", "#b9c9bf"),
    ("#ffd93b", "#f7c600", "#c99f00"),
]
QUERY = """query($login:String!){user(login:$login){contributionsCollection{
contributionCalendar{totalContributions weeks{contributionDays{date weekday contributionCount}}}}}}"""


def fetch(user):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": QUERY, "variables": {"login": user}}).encode(),
        {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": "commit-city"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors"):
        sys.exit(f"GitHub API error: {body['errors']}")
    return body["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def point(week, day, up=0.0):
    return (ORIGIN[0] + week * U[0] + day * V[0], ORIGIN[1] + week * U[1] + day * V[1] - up)


def path(*points):
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points) + "Z"


def building(week, day, count, peak, level):
    height = 9 + (TALLEST - 9) * math.sqrt(count / peak)
    a, b, c, d = week + .12, week + .88, day + .12, day + .88
    top, front, side = PAINT[level]
    out = [
        f'<path fill="{side}" d="{path(point(b, c), point(b, d), point(b, d, height), point(b, c, height))}"/>',
        f'<path fill="{front}" d="{path(point(a, d), point(b, d), point(b, d, height), point(a, d, height))}"/>',
        f'<path fill="{top}" d="{path(*(point(x, y, height) for x, y in ((a, c), (b, c), (b, d), (a, d))))}"/>',
    ]
    windows = ""
    for floor in range(int((height - 5) // 9)):
        low = 4 + floor * 9
        for left in (a + .12, a + .44):
            right = left + .2
            windows += path(point(left, d, low), point(right, d, low), point(right, d, low + 4.5), point(left, d, low + 4.5))
    if windows:
        out.append(f'<path fill="#1d2224" fill-opacity=".6" d="{windows}"/>')
    return "".join(out)


def tree(week, day):
    x, y = point(week + .5, day + .5)
    return (f'<path stroke="#083a2b" stroke-width="2" d="M{x:.1f} {y:.1f}v-6"/>'
            f'<circle cx="{x:.1f}" cy="{y - 9:.1f}" r="5" fill="#2f8a63"/>')


def car(name, day, color, shade):
    # Drawn on the street plane, so it follows the slope of the road.
    def block(x0, x1, y0, y1, low, high, top, side):
        at = lambda x, y, up: tuple(p - q for p, q in zip(point(x, y, up), point(0, 0)))
        faces = (
            (side, ((x1, y0, low), (x1, y1, low), (x1, y1, high), (x1, y0, high))),
            (side, ((x0, y1, low), (x1, y1, low), (x1, y1, high), (x0, y1, high))),
            (top, ((x0, y0, high), (x1, y0, high), (x1, y1, high), (x0, y1, high))),
        )
        return "".join(f'<path fill="{fill}" d="{path(*(at(*c) for c in corners))}"/>' for fill, corners in faces)
    x, y = point(0, day)
    return (f'<g transform="translate({x:.1f} {y:.1f})"><g class="car {name}">'
            + block(0, 1.7, 0, .6, 1, 7, color, shade)
            + block(.4, 1.25, .06, .54, 7, 12, color, "#0c1011") + "</g></g>")


def draw(calendar):
    weeks = calendar["weeks"]
    days = [(w, d["weekday"], d["contributionCount"], dt.date.fromisoformat(d["date"]))
            for w, week in enumerate(weeks) for d in week["contributionDays"]]
    active = sorted(c for _, _, c, _ in days if c)
    peak = active[-1] if active else 1
    span = len(weeks)

    ground, city = [], []
    for week, day, count, date in days:
        ground.append(path(*(point(x, y) for x, y in (
            (week + .05, day + .05), (week + .95, day + .05), (week + .95, day + .95), (week + .05, day + .95)))))
        if count:
            rank = sum(c < count for c in active) / len(active)
            city.append(building(week, day, count, peak, min(3, int(rank * 4))))
        elif zlib.crc32(str(date).encode()) % 100 < 30:
            city.append(tree(week, day))

    months, last = [], -9
    for w, week in enumerate(weeks):
        date = dt.date.fromisoformat(week["contributionDays"][0]["date"])
        if date.day <= 7 and w - last > 2 and w < span - 1:
            x, y = point(w, 9.9)
            months.append(f'<text x="{x:.0f}" y="{y + 8:.0f}">{date:%b}</text>')
            last = w

    total = calendar["totalContributions"]
    busiest = max(days, key=lambda d: d[2])
    summary = f"{total:,} contributions in the last year"
    detail = f"{len(active)} active days. Busiest: {busiest[3].day} {busiest[3]:%B} with {peak}." if active else "A quiet year."
    font = base64.b64encode((ROOT / "scripts/overpass-latin.woff2").read_bytes()).decode()
    road = path(point(-.6, 7.35), point(span + .6, 7.35), point(span + .6, 9.25), point(-.6, 9.25))
    (x1, y1), (x2, y2) = point(-.3, 8.3), point(span + .3, 8.3)
    def along(share):
        return f"translate({(span - 1) * U[0] * share:.0f}px,{(span - 1) * U[1] * share:.1f}px)"

    legend = "".join(
        f'<rect x="{1000 + i * 26}" y="519" width="20" height="20" rx="4" fill="{paint[1]}"/>' for i, paint in enumerate(PAINT))

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d">
<title id="t">Commit city: {summary}</title><desc id="d">{detail} Each building is one day; taller means more contributions.</desc>
<style>
@font-face{{font-family:Overpass;font-weight:100 900;src:url(data:font/woff2;base64,{font}) format("woff2")}}
text{{font-family:Overpass,"Trebuchet MS",sans-serif;fill:#fff}}
.months text{{font-size:19px;font-weight:600;fill:#d5e6dd}}
.fast{{transform:{along(.62)}}}.slow{{transform:{along(.3)}}}
@media (prefers-reduced-motion:no-preference){{
.car{{animation:drive 16s linear infinite}}
.slow{{animation:drive 23s linear -9s infinite reverse}}
}}
@keyframes drive{{0%{{transform:translate(0,0);opacity:0}}4%,96%{{opacity:1}}100%{{transform:{along(1)};opacity:0}}}}
</style>
<rect width="{W}" height="{H}" rx="18" fill="#0b4f3a"/>
<text x="48" y="486" font-size="40" font-weight="800" letter-spacing="-1">{summary}</text>
<text x="48" y="521" font-size="23" fill="#d5e6dd">{detail}</text>
<path fill="#14654b" d="{"".join(ground)}"/>
{"".join(city)}
<path fill="#1d2224" d="{road}"/>
<path d="M{x1:.1f} {y1:.1f}L{x2:.1f} {y2:.1f}" stroke="#f7c600" stroke-width="3" stroke-dasharray="16 12"/>
{car("slow", 7.5, "#ffffff", "#b9c9bf")}{car("fast", 8.5, "#f7c600", "#c99f00")}
<g class="months">{"".join(months)}</g>
<text x="990" y="536" font-size="19" text-anchor="end">Less</text>{legend}<text x="1110" y="536" font-size="19">More</text>
</svg>
'''


if __name__ == "__main__":
    login = sys.argv[1] if len(sys.argv) > 1 else os.environ["GITHUB_REPOSITORY_OWNER"]
    (ROOT / "assets/city.svg").write_text(draw(fetch(login)), encoding="utf-8", newline="\n")
