"""Render the public GitHub activity panel from GitHub GraphQL data."""
import argparse
import calendar
import json
import os
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PURPLE = "#c499ff"
GRAY = "#aaaab6"
COLORS = {
    "NONE": "#24242c",
    "FIRST_QUARTILE": "#50386d",
    "SECOND_QUARTILE": "#7853a0",
    "THIRD_QUARTILE": "#a173dc",
    "FOURTH_QUARTILE": PURPLE,
}


def fetch():
    query = Path(__file__).with_suffix(".graphql").read_text()
    request = Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                 "Content-Type": "application/json"},
    )
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def render(payload):
    if payload.get("errors"):
        raise ValueError(payload["errors"])
    user = payload["data"]["user"]
    repos = user["repositories"]
    if repos["pageInfo"]["hasNextPage"]:
        raise ValueError("More than 100 repositories. Pagination required.")
    activity = user["contributionsCollection"]
    grid = activity["contributionCalendar"]
    languages = Counter()
    own = other = 0
    for entry in activity["commitContributionsByRepository"]:
        repo = entry["repository"]
        commits = entry["contributions"]["totalCount"]
        if repo["owner"]["login"].lower() == "kurieus":
            own += commits
        else:
            other += commits
        if repo["primaryLanguage"]:
            languages[repo["primaryLanguage"]["name"]] += commits
    if own + other != activity["totalCommitContributions"]:
        raise ValueError("Incomplete repository breakdown for commits")
    owners = Counter(repo["owner"]["__typename"] for repo in repos["nodes"])
    stats_y = 398 + max(1, min(len(languages), 4)) * 46
    height = stats_y + 155
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width="800",
                     height=str(height), viewBox=f"0 0 800 {height}", role="img",
                     attrib={"font-family": "Arial, Helvetica, sans-serif"})
    ET.SubElement(svg, "title").text = "GitHub activity and public repositories of kurieus"

    def label(x, y, value, size=27, color="#f6f6f9", anchor="start", weight="400"):
        node = ET.SubElement(svg, "text", x=str(x), y=str(y), fill=color, attrib={
            "font-size": str(size), "text-anchor": anchor, "font-weight": weight})
        node.text = value
        return node

    def rect(x, y, w, h, fill, radius=0):
        return ET.SubElement(svg, "rect", x=f"{x:g}", y=str(y), width=f"{w:g}",
                             height=str(h), fill=fill, rx=str(radius))

    rect(0, 0, 800, height, "#0d0e12")
    label(28, 62, "GitHub", 42, weight="700")
    label(772, 62, "@kurieus", 25, color=GRAY, anchor="end")
    count = grid["totalContributions"]
    noun = "contribution" if count == 1 else "contributions"
    label(28, 116, f"{count:,} {noun} in the last year", 27, weight="600")

    weeks = grid["weeks"]
    pitch = 746 / max(53, len(weeks))
    last_label = -50
    for column, week in enumerate(weeks):
        x = 28 + column * pitch
        for day in week["contributionDays"]:
            stamp = date.fromisoformat(day["date"])
            if stamp.day == 1 and x - last_label >= 50 and x <= 721:
                label(x, 161, calendar.month_abbr[stamp.month], 25, color=GRAY)
                last_label = x
            square = rect(x, 178 + 14 * day["weekday"], pitch - 2, 12,
                          COLORS[day["contributionLevel"]], 2)
            ET.SubElement(square, "title").text = f"{stamp}: {day['contributionCount']}"

    label(28, 334, "Top languages by commit", 28, weight="700")
    label(28, stats_y, "Stats", 28, weight="700")
    total = sum(languages.values())
    if not total:
        label(28, 380, "No language data", color=GRAY)
    rows = languages.most_common(4)
    if sum(size for _, size in rows) < total:
        rows = rows[:3]
        rows.append(("Other", total - sum(size for _, size in rows)))
    for index, (name, size) in enumerate(rows):
        y = 380 + index * 46
        ratio = size / total
        label(28, y, name if len(name) <= 12 else name[:11] + "…")
        rect(277, y - 18, 390, 14, "#272731", 7)
        rect(277, y - 18, 390 * ratio, 14, PURPLE, 7)
        label(772, y, "<1%" if ratio < 0.01 else f"{ratio:.0%}", color=GRAY, anchor="end")

    stats = [
        ("Commits", own + other, f"{own:,} own · {other:,} other",
         "M1 10h5m10 0h5M16 10a5 5 0 1 1-10 0 5 5 0 1 1 10 0"),
        ("Repositories", len(repos["nodes"]),
         f"{owners['User']:,} personal · {owners['Organization']:,} organization",
         "M3 17V2h15v17H5a2 2 0 0 1 0-4h13M7 6v5"),
    ]
    for index, (title, value, detail, icon) in enumerate(stats):
        y = stats_y + 60 + index * 66
        ET.SubElement(svg, "path", d=icon, transform=f"translate(28 {y - 22}) scale(1.3)",
                      fill="none", stroke=PURPLE, attrib={"stroke-width": "1.7"})
        label(70, y, title)
        label(772, y, f"{value:,}", 38, anchor="end", weight="700")
        label(277, y, detail, 25, GRAY)
    ET.indent(svg)
    return ET.tostring(svg, encoding="unicode") + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, help="Saved GraphQL JSON response")
    args = parser.parse_args()
    result = render(json.loads(args.input.read_text()) if args.input else fetch())
    output = ROOT / "assets/activity.svg"
    output.parent.mkdir(exist_ok=True)
    output.write_text(result, encoding="utf-8")
