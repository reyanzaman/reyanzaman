"""Refresh a profile SVG with GitHub's contribution calendar.

Never include repository names, private activity details, or tokens in the image.
Only the public-facing contribution calendar counts are rendered.
"""
import datetime as dt
import html
import json
import os
import pathlib
import urllib.request

USER = "reyanzaman"
TOKEN = os.environ.get("GITHUB_TOKEN")
QUERY = """query($login: String!) { user(login: $login) {
  contributionsCollection {
    contributionCalendar {
      totalContributions
      weeks { contributionDays { date contributionCount weekday } }
    }
  }
}}"""
def load_calendar():
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN is required")
    payload = json.dumps({"query": QUERY, "variables": {"login": USER}}).encode()
    request = urllib.request.Request("https://api.github.com/graphql", data=payload, headers={
        "Authorization": "Bearer " + TOKEN, "Content-Type": "application/json",
        "User-Agent": "kauz-profile-activity",
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors") or not result.get("data", {}).get("user"):
        raise RuntimeError("GitHub did not return a contribution calendar")
    return result["data"]["user"]["contributionsCollection"]["contributionCalendar"]

def render(calendar):
    weeks = calendar["weeks"]
    total = calendar["totalContributions"]
    days = [d for w in weeks for d in w["contributionDays"]]
    active = sum(d["contributionCount"] > 0 for d in days)
    peak = max((d["contributionCount"] for d in days), default=0)
    if not weeks or len(weeks) > 54 or any(d["weekday"] not in range(7) for d in days):
        raise ValueError("Unexpected calendar layout")
    colors = ["#0c2117", "#1c4930", "#2c8051", "#56f2a5", "#74e5dc"]
    def level(n):
        if not n: return 0
        if n <= 2: return 1
        if n <= 5: return 2
        if n <= 9: return 3
        return 4
    def label(x,y,value,size,fill="#d5f3dd",weight=400):
        return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}">{html.escape(str(value))}</text>'
    pieces = ['<svg xmlns="http://www.w3.org/2000/svg" width="920" height="310" viewBox="0 0 920 310" role="img" aria-label="GitHub contribution calendar"><title>GitHub contribution activity</title><defs><linearGradient id="bg" x2="1" y2="1"><stop stop-color="#07130f"/><stop offset="1" stop-color="#030906"/></linearGradient><style>text{font-family:Consolas,monospace}</style></defs><rect x="1" y="1" width="918" height="308" rx="9" fill="url(#bg)" stroke="#22553d"/>']
    pieces.append(label(32,40,"GitHub contribution activity",24,weight=700))
    pieces.append(label(32,64,"Last year · refreshed " + dt.datetime.now(dt.timezone.utc).strftime("%d %b %Y"),14,"#8eb2a1"))
    pieces.append('<path d="M32 80H888" stroke="#22553d"/><path d="M32 80h72" stroke="#74e5dc" stroke-width="3"/>')
    for x,value,name in [(32,total,"Contributions"),(325,active,"Active days"),(605,peak,"Peak day")]:
        pieces.append(label(x,118,value,28,"#74e5dc",700))
        pieces.append(label(x,139,name,14,"#8eb2a1"))
    left, top, step = 60, 173, 15
    last_month = None
    for col,week in enumerate(weeks):
        for d in week["contributionDays"]:
            date = dt.date.fromisoformat(d["date"])
            if d["weekday"] == 0 and date.month != last_month:
                pieces.append(label(left + col*step,163,date.strftime("%b"),11,"#8eb2a1"))
                last_month = date.month
            x, y = left + col*step, top + d["weekday"]*step
            pieces.append(f'<rect x="{x}" y="{y}" width="12" height="12" rx="2" fill="{colors[level(d["contributionCount"])]}"><title>{date}: {d["contributionCount"]} contributions</title></rect>')
    for row,name in [(1,"Mon"),(3,"Wed"),(5,"Fri")]:
        pieces.append(label(32,top+row*step+10,name,10,"#8eb2a1"))
    pieces.append(f'<rect x="{left}" y="{top-2}" width="2" height="106" rx="1" fill="#74e5dc" opacity=".5"><animate attributeName="x" values="{left};{left+(len(weeks)-1)*step};{left}" dur="12s" repeatCount="indefinite"/></rect>')
    pieces.append(label(32,293,"Daily GitHub activity",12,"#8eb2a1"))
    pieces.append(label(702,293,"Less",12,"#8eb2a1"))
    for i,color in enumerate(colors):
        pieces.append(f'<rect x="{737+i*16}" y="282" width="12" height="12" rx="2" fill="{color}"/>')
    pieces.append(label(825,293,"More",12,"#8eb2a1"))
    pieces.append("</svg>")
    return "".join(pieces)

if __name__ == "__main__":
    image = render(load_calendar())
    destination = pathlib.Path("assets/terminal/activity.svg")
    destination.write_text(image + "\n", encoding="utf-8")
