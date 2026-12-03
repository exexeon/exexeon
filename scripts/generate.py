"""Generates monochrome profile SVGs (header + contribution grid) in dark and light variants.
Runs daily via GitHub Actions. Needs GITHUB_TOKEN and GH_USER env vars."""
import datetime as dt, json, os, urllib.request
from xml.sax.saxutils import escape

USER = os.environ.get("GH_USER", "exexeon")
TOKEN = os.environ["GITHUB_TOKEN"]
OUT = os.path.join(os.path.dirname(__file__), "..", "assets")
FONT = "ui-monospace,SFMono-Regular,'JetBrains Mono',Menlo,Consolas,monospace"

THEMES = {
    "dark":  {"bg": "#000000", "fg": "#FFFFFF", "mute": "#6E6E6E", "line": "#1F1F1F",
              "levels": ["#111111", "#3A3A3A", "#7A7A7A", "#BDBDBD", "#FFFFFF"]},
    "light": {"bg": "#FFFFFF", "fg": "#000000", "mute": "#8A8A8A", "line": "#E6E6E6",
              "levels": ["#F0F0F0", "#C8C8C8", "#8C8C8C", "#474747", "#000000"]},
}

def fetch():
    q = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
      totalContributions weeks{contributionDays{date contributionCount}}}}}}"""
    req = urllib.request.Request("https://api.github.com/graphql",
        data=json.dumps({"query": q, "variables": {"u": USER}}).encode(),
        headers={"Authorization": "bearer " + TOKEN, "Content-Type": "application/json"})
    cal = json.load(urllib.request.urlopen(req))["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = [[(d["date"], d["contributionCount"]) for d in w["contributionDays"]] for w in cal["weeks"]]
    return cal["totalContributions"], weeks

def stats(days):
    counts = [c for _, c in days]
    longest = cur = 0
    for c in counts:
        cur = cur + 1 if c else 0
        longest = max(longest, cur)
    streak = 0
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0: i -= 1          # today not counted yet is fine
    while i >= 0 and counts[i]: streak += 1; i -= 1
    best = max(days, key=lambda d: d[1]) if days else ("-", 0)
    active = sum(1 for c in counts if c)
    return streak, longest, best, active

def thresholds(days):
    nz = sorted(c for _, c in days if c)
    if not nz: return [1, 1, 1]
    q = lambda p: nz[min(len(nz) - 1, int(p * len(nz)))]
    return [q(.25), q(.5), q(.8)]   # percentile buckets: one huge day can't wash out the rest

def level(c, th):
    if c == 0: return 0
    return 1 if c <= th[0] else 2 if c <= th[1] else 3 if c <= th[2] else 4

def grid_svg(total, weeks, t):
    days = [d for w in weeks for d in w]
    streak, longest, best, active = stats(days)
    th = thresholds(days)
    cell, gap, left, top = 12, 3, 40, 128
    W = left + len(weeks) * (cell + gap) + 24
    H = top + 7 * (cell + gap) + 54
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">',
         f'<style>.c{{opacity:0;animation:f .5s ease forwards}}@keyframes f{{to{{opacity:1}}}}'
         f'.l{{fill:{t["mute"]};font-size:10px;letter-spacing:1px}}.k{{fill:{t["mute"]};font-size:10px;letter-spacing:2px}}'
         f'.v{{fill:{t["fg"]};font-size:26px;font-weight:700}}</style>',
         f'<rect width="{W}" height="{H}" fill="{t["bg"]}"/>',
         f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" fill="none" stroke="{t["line"]}"/>',
         f'<text x="24" y="34" fill="{t["fg"]}" font-size="12" font-weight="700" letter-spacing="3">CONTRIBUTIONS</text>',
         f'<text x="{W-24}" y="34" class="l" text-anchor="end">LAST 12 MONTHS / @{escape(USER).upper()}</text>',
         f'<line x1="24" y1="48" x2="{W-24}" y2="48" stroke="{t["line"]}"/>']
    tiles = [("TOTAL", f"{total:,}"), ("CURRENT STREAK", f"{streak}d"), ("LONGEST STREAK", f"{longest}d"),
             ("ACTIVE DAYS", str(active)), ("BEST DAY", str(best[1]))]
    tw = (W - 48) / len(tiles)
    for i, (k, v) in enumerate(tiles):
        x = 24 + i * tw
        if i: o.append(f'<line x1="{x:.1f}" y1="60" x2="{x:.1f}" y2="104" stroke="{t["line"]}"/>')
        o.append(f'<text x="{x + (12 if i else 0):.1f}" y="74" class="k">{k}</text>')
        o.append(f'<text x="{x + (12 if i else 0):.1f}" y="102" class="v">{v}</text>')
    last_m, last_wi = None, -9
    for wi, w in enumerate(weeks):
        m = dt.date.fromisoformat(w[-1][0]).strftime("%b").upper()
        if m != last_m:
            if wi - last_wi >= 3 and wi < len(weeks) - 2:
                o.append(f'<text x="{left + wi*(cell+gap)}" y="{top-8}" class="l">{m}</text>')
                last_wi = wi
            last_m = m
    for r, name in ((1, "MON"), (3, "WED"), (5, "FRI")):
        o.append(f'<text x="8" y="{top + r*(cell+gap) + 10}" class="l">{name}</text>')
    for wi, w in enumerate(weeks):
        for date, c in w:
            di = (dt.date.fromisoformat(date).weekday() + 1) % 7
            x, y = left + wi * (cell + gap), top + di * (cell + gap)
            o.append(f'<rect class="c" style="animation-delay:{wi*14}ms" x="{x}" y="{y}" width="{cell}" height="{cell}" '
                     f'fill="{t["levels"][level(c, th)]}"><title>{date}: {c}</title></rect>')
    ly = top + 7 * (cell + gap) + 22
    lx = W - 24 - 5 * (cell + gap) - 70
    o.append(f'<text x="{lx}" y="{ly+10}" class="l">LESS</text>')
    for i, col in enumerate(t["levels"]):
        o.append(f'<rect x="{lx + 40 + i*(cell+gap)}" y="{ly}" width="{cell}" height="{cell}" fill="{col}"/>')
    o.append(f'<text x="{lx + 44 + 5*(cell+gap)}" y="{ly+10}" class="l">MORE</text>')
    o.append(f'<text x="24" y="{ly+10}" class="l">UPDATED {dt.date.today().isoformat()}</text>')
    o.append('</svg>')
    return "\n".join(o)

def header_svg(t):
    W, H = 900, 220
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">
<style>.t{{opacity:0;animation:in .9s cubic-bezier(.2,.7,.2,1) forwards}}@keyframes in{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
.cur{{animation:b 1s steps(1) infinite}}@keyframes b{{50%{{opacity:0}}}}</style>
<rect width="{W}" height="{H}" fill="{t["bg"]}"/>
<rect x=".5" y=".5" width="{W-1}" height="{H-1}" fill="none" stroke="{t["line"]}"/>
<g stroke="{t["line"]}">{"".join(f'<line x1="{x}" y1="0" x2="{x}" y2="{H}"/>' for x in range(60, W, 60))}</g>
<rect x="24" y="24" width="10" height="10" fill="{t["fg"]}"/>
<text x="44" y="33" fill="{t["mute"]}" font-size="11" letter-spacing="3">EXEXEON / README.MD</text>
<text x="{W-24}" y="33" fill="{t["mute"]}" font-size="11" letter-spacing="3" text-anchor="end">● ONLINE</text>
<g class="t"><text x="24" y="122" fill="{t["fg"]}" font-size="62" font-weight="800" letter-spacing="-1">AHMED ASKER</text></g>
<g class="t" style="animation-delay:.25s"><text x="28" y="160" fill="{t["mute"]}" font-size="15" letter-spacing="2">BUILDING TOOLS · SYSTEMS · AUTOMATION <tspan class="cur" fill="{t["fg"]}">█</tspan></text></g>
<line x1="24" y1="190" x2="{W-24}" y2="190" stroke="{t["line"]}"/>
<rect x="24" y="188" width="120" height="4" fill="{t["fg"]}"/>
</svg>'''

if __name__ == "__main__":
    total, weeks = fetch()
    os.makedirs(OUT, exist_ok=True)
    for name, t in THEMES.items():
        open(os.path.join(OUT, f"contributions-{name}.svg"), "w", encoding="utf-8").write(grid_svg(total, weeks, t))
        open(os.path.join(OUT, f"header-{name}.svg"), "w", encoding="utf-8").write(header_svg(t))
    print("total", total)
