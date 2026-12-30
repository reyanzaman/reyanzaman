"""Render a summary of Reyan's real GitHub contribution data.

The workflow reads the same public contribution calendar as GitHub profiles.
The headline is GitHub's displayed total; daily metrics use the actual calendar cells.
If the two temporarily differ, the graphic labels the discrepancy. No private
repository details or access tokens are used to fetch contribution data.
A failed validation leaves the previous image untouched.
"""
import argparse
import datetime as dt
import html
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
import time
import urllib.request

USER = "reyanzaman"
ASSET = Path("assets/terminal/activity-summary.svg")

def fetch(url):
    headers = {
        "User-Agent": "kauz-profile-activity",
        "Accept-Language": "en-US",
        "Cache-Control": "no-cache",
    }
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()

def validated_days(days):
    counts = {}
    for item in days:
        date = dt.date.fromisoformat(item["date"])
        count = item["contributionCount"]
        if type(count) is not int or count < 0 or date in counts:
            raise ValueError("Invalid or duplicate contribution entry")
        counts[date] = count
    ordered = sorted(counts.items())
    # GitHub's rolling-year calendar can start on a week boundary, adding
    # up to six padding days to the nominal year. Preserve the actual dates
    # GitHub returns so the headline and weekly chart use the same calendar.
    if not 364 <= len(ordered) <= 373:
        period = f"{ordered[0][0]} through {ordered[-1][0]}" if ordered else "empty"
        raise ValueError(f"Expected a complete annual calendar; got {len(ordered)} days ({period})")
    if (ordered[-1][0] - ordered[0][0]).days != len(ordered) - 1:
        raise ValueError("Calendar is missing days")
    return ordered

class PublicCalendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = []
        self.labels = {}
        self.tooltip = None
        self.headings = []
        self.heading = None

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag in ("h2", "h3"):
            self.heading = []
        if tag == "td" and values.get("data-date"):
            self.cells.append((values["data-date"], values.get("id"), values.get("aria-labelledby")))
        if tag == "tool-tip":
            self.tooltip = (values.get("for"), values.get("id"), [])

    def handle_data(self, data):
        if self.heading is not None:
            self.heading.append(data)
        if self.tooltip:
            self.tooltip[2].append(data)

    def handle_endtag(self, tag):
        if tag in ("h2", "h3") and self.heading is not None:
            self.headings.append(" ".join("".join(self.heading).split()))
            self.heading = None
        if tag == "tool-tip" and self.tooltip:
            target, identifier, chunks = self.tooltip
            label = " ".join("".join(chunks).split())
            if target:
                self.labels[target] = label
            if identifier:
                self.labels[identifier] = label
            self.tooltip = None

def parse_public_calendar(document):
    parser = PublicCalendar()
    parser.feed(document)
    entries = []
    for date, target, label_id in parser.cells:
        label = parser.labels.get(target) or parser.labels.get(label_id) or ""
        if label.startswith("No contributions "):
            count = 0
        else:
            match = re.match(r"^([\d,]+) contributions?\b", label)
            if not match:
                raise ValueError("Missing GitHub contribution count")
            count = int(match.group(1).replace(",", ""))
        entries.append({"date": date, "contributionCount": count})
    days = validated_days(entries)
    totals = [re.search(r"([\d,]+) contributions? in the last year", heading) for heading in parser.headings]
    totals = [int(match.group(1).replace(",", "")) for match in totals if match]
    actual = sum(count for _, count in days)
    if not totals:
        raise ValueError(f"GitHub profile total not found; parsed {actual} contributions across {len(days)} days")
    if len(set(totals)) != 1:
        raise ValueError("Conflicting totals in GitHub profile headings")
    headline_total = totals[0]
    if headline_total != actual:
        print(f"GitHub displays {headline_total}; calendar cells sum to {actual}")
    return days, headline_total

def load_calendar():
    # GitHub can transiently return a partial or cached calendar. Retry before
    # failing; never replace the current asset with incomplete data.
    for attempt in range(3):
        try:
            document = fetch(f"https://github.com/users/{USER}/contributions").decode("utf-8")
            days, total = parse_public_calendar(document)
            return days, total, "GitHub profile calendar"
        except (OSError, ValueError) as exc:
            if attempt == 2:
                raise
            print(f"Calendar fetch attempt {attempt + 1} failed: {exc}; retrying")
            time.sleep(10 * (attempt + 1))

def render(days, source, profile_total=None):
    daily_total = sum(count for _, count in days)
    total = daily_total if profile_total is None else profile_total
    active = sum(count > 0 for _, count in days)
    peak = max(count for _, count in days)
    longest = streak = 0
    for _, count in days:
        streak = streak + 1 if count else 0
        longest = max(longest, streak)

    # The native GitHub calendar already displays individual days.
    # Aggregate by calendar week and show only the waveform and summary metrics.
    week_totals = {}
    for day, count in days:
        start = day - dt.timedelta(days=(day.weekday() + 1) % 7)
        week_totals[start] = week_totals.get(start, 0) + count
    weeks = list(week_totals.items())
    upper = max(5, math.ceil(max(week_totals.values()) / 5) * 5)
    left, right, top, bottom = 65, 888, 202, 302
    def x(index):
        return left + index * (right - left) / max(1, len(weeks) - 1)
    def y(value):
        return bottom - (bottom - top) * value / upper
    def label(x_pos, y_pos, value, size, color="#d5f3dd", weight=400, anchor="start"):
        return f'<text x="{x_pos}" y="{y_pos}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{html.escape(str(value))}</text>'
    pieces = ['<svg xmlns="http://www.w3.org/2000/svg" width="920" height="350" viewBox="0 0 920 350" role="img" aria-label="GitHub contribution telemetry"><title>Real GitHub contribution telemetry: annual totals, activity days, longest streak and peak day</title><defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#07130f"/><stop offset="1" stop-color="#030906"/></linearGradient><linearGradient id="wave" x2="0" y2="1"><stop stop-color="#36ba77" stop-opacity=".48"/><stop offset="1" stop-color="#36ba77" stop-opacity="0"/></linearGradient><pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke="#6be5af" stroke-opacity=".035"/></pattern><style>text{font-family:Consolas,Liberation Mono,monospace}</style></defs><rect x="1" y="1" width="918" height="348" rx="9" fill="url(#bg)" stroke="#22553d"/><rect x="2" y="2" width="916" height="346" rx="8" fill="url(#grid)"/>']
    pieces.append(label(32,40,"Contribution telemetry",24,"#e0ffec",700))
    pieces.append(label(32,64,f"{source} · {days[0][0]:%d %b %Y} – {days[-1][0]:%d %b %Y}",14,"#8eb2a1"))
    pieces.append('<path d="M32 80H888" stroke="#22553d"/><path d="M32 80h72" stroke="#56f2a5" stroke-width="3"/>')
    for i,(value,name) in enumerate([(total,"Contributions"),(active,"Active days"),(longest,"Longest streak (days)"),(peak,"Busiest day")]):
        xp = 32 + i * 219
        pieces.append(f'<rect x="{xp}" y="94" width="208" height="70" rx="4" fill="#0b2117" stroke="#22553d"/>')
        pieces.append(label(xp + 12,127,value,28,"#74e5dc",700))
        pieces.append(label(xp + 12,149,name,13,"#a3c8b3"))
    pieces.append(label(32,187,"WEEKLY CONTRIBUTIONS",13,"#56f2a5",700))
    for value in [0, upper / 2, upper]:
        y_pos = y(value)
        pieces.append(f'<path d="M{left} {y_pos:.1f}H{right}" stroke="#22553d" stroke-opacity=".7"/>')
        pieces.append(label(left - 9,y_pos + 4,f"{value:g}",11,"#8eb2a1",anchor="end"))
    points = " ".join(f"{x(i):.1f},{y(v):.1f}" for i,(_,v) in enumerate(weeks))
    pieces.append(f'<polygon points="{left},{bottom} {points} {right},{bottom}" fill="url(#wave)"/>')
    pieces.append(f'<polyline points="{points}" stroke="#56f2a5" stroke-width="2.2" fill="none" stroke-linejoin="round" stroke-linecap="round"/>')
    for i,(day,value) in enumerate(weeks):
        if i and day.month != weeks[i-1][0].month and day.month in (1,3,5,7,9,11):
            pieces.append(label(x(i),322,day.strftime("%b"),11,"#8eb2a1",anchor="middle"))
        if value:
            pieces.append(f'<circle cx="{x(i):.1f}" cy="{y(value):.1f}" r="2.2" fill="#74e5dc"><title>Week of {day}: {value} contributions</title></circle>')
    pieces.append(label(32,340,(f"Daily cells: {daily_total} · GitHub headline: {total}" if daily_total != total else "Same rolling window as GitHub profile"),11,"#8eb2a1"))
    pieces.append(label(888,340,"Refreshes daily",11,"#56f2a5",anchor="end"))
    pieces.append("</svg>")
    return "".join(pieces)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, help="Render a verified calendar JSON snapshot for testing")
    args = parser.parse_args()
    if args.snapshot:
        entries = json.loads(args.snapshot.read_text(encoding="utf-8"))
        days, source = validated_days(entries), "GitHub profile calendar"
        profile_total = sum(n for _, n in days)
    else:
        days, profile_total, source = load_calendar()
    print(f"GitHub profile total {profile_total}; daily cells {sum(n for _, n in days)} from {days[0][0]} through {days[-1][0]}")
    # Do not overwrite a newer profile snapshot with a cached or older date range.
    if ASSET.exists() and not args.snapshot:
        previous = ASSET.read_text(encoding="utf-8")
        match = re.search(r"(?:through | – )(\d{2} [A-Za-z]{3} \d{4})", previous)
        if match:
            previous_end = dt.datetime.strptime(match.group(1), "%d %b %Y").date()
            if days[-1][0] < previous_end:
                print(f"Retaining newer snapshot through {previous_end}")
                raise SystemExit(0)
    image = render(days, source, profile_total)
    ASSET.parent.mkdir(parents=True, exist_ok=True)
    ASSET.write_text(image + "\n", encoding="utf-8")
