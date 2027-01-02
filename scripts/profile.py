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
    height = 406 + max(0, min(len(languages), 4) - 3) * 30
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width="800",
                     height=str(height), viewBox=f"0 0 800 {height}", role="img",
                     attrib={"font-family": "Arial, Helvetica, sans-serif"})
    ET.SubElement(svg, "title").text = "GitHub activity and public repositories of kurieus"

    def label(x, y, value, size=17, color="#f6f6f9", anchor="start", weight="400"):
        node = ET.SubElement(svg, "text", x=str(x), y=str(y), fill=color, attrib={
            "font-size": str(size), "text-anchor": anchor, "font-weight": weight})
        node.text = value
        return node

    def rect(x, y, w, h, fill, radius=0):
        return ET.SubElement(svg, "rect", x=f"{x:g}", y=str(y), width=f"{w:g}",
                             height=str(h), fill=fill, rx=str(radius))

    rect(0, 0, 800, height, "#0d0e12")
    label(28, 46, "GitHub", 26, weight="700")
    label(772, 46, "@kurieus", color=GRAY, anchor="end")
    count = grid["totalContributions"]
    noun = "contribution" if count == 1 else "contributions"
    label(28, 87, f"{count:,} {noun} in the last year", 21, weight="600")

    weeks = grid["weeks"]
    pitch = 746 / max(53, len(weeks))
    last_label = -50
    for column, week in enumerate(weeks):
        x = 28 + column * pitch
        for day in week["contributionDays"]:
            stamp = date.fromisoformat(day["date"])
            if stamp.day == 1 and x - last_label >= 42 and x <= 738:
                label(x, 121, calendar.month_abbr[stamp.month], color=GRAY)
                last_label = x
            square = rect(x, 136 + 14 * day["weekday"], pitch - 2, 12,
                          COLORS[day["contributionLevel"]], 2)
            ET.SubElement(square, "title").text = f"{stamp}: {day['contributionCount']}"

    label(28, 277, "Top languages by commit", 21, weight="700")
    label(456, 277, "Stats", 21, weight="700")
    total = sum(languages.values())
    if not total:
        label(28, 320, "No language data", color=GRAY)
    rows = languages.most_common(4)
    if sum(size for _, size in rows) < total:
        rows = rows[:3]
        rows.append(("Other", total - sum(size for _, size in rows)))
    for index, (name, size) in enumerate(rows):
        y = 313 + index * 30
        ratio = size / total
        label(28, y, name if len(name) <= 12 else name[:11] + "…")
        rect(174, y - 12, 156, 10, "#272731", 5)
        rect(174, y - 12, 156 * ratio, 10, PURPLE, 5)
        label(396, y, "<1%" if ratio < 0.01 else f"{ratio:.0%}", color=GRAY, anchor="end")

    stats = [
        ("Commits", own + other, f"{own:,} own · {other:,} other",
         "M1 10h5m10 0h5M16 10a5 5 0 1 1-10 0 5 5 0 1 1 10 0"),
        ("Repositories", len(repos["nodes"]),
         f"{owners['User']:,} personal · {owners['Organization']:,} organization",
         "M3 17V2h15v17H5a2 2 0 0 1 0-4h13M7 6v5"),
    ]
    for index, (title, value, detail, icon) in enumerate(stats):
        y = 313 + index * 54
        ET.SubElement(svg, "path", d=icon, transform=f"translate(455 {y - 16})",
                      fill="none", stroke=PURPLE, attrib={"stroke-width": "1.7"})
        label(486, y, title)
        label(772, y, f"{value:,}", anchor="end", weight="700")
        label(486, y + 21, detail, 16, GRAY)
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
