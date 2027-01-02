"""Render the public GitHub activity panel from GitHub GraphQL data."""
import argparse
import json
import os
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PURPLE = "#c499ff"
GRAY = "#aaaab6"
MONO = "Menlo, Consolas, monospace"


def contribution_window(now):
    """Include 365 complete calendar days ending today in Japan."""
    midnight = now.astimezone(timezone(timedelta(hours=9))).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start = midnight - timedelta(days=364)
    end = midnight + timedelta(days=1) - timedelta(seconds=1)
    return {key: value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            for key, value in (("from", start), ("to", end))}


def fetch():
    query = Path(__file__).with_suffix(".graphql").read_text()
    variables = contribution_window(datetime.now(timezone.utc))
    request = Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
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
    height = 692 + 54 * min(4, len(languages)) if languages else 622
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

    def mono(x, y, text, size, color="#f6f6f9"):
        label(x, y, text, size, color, weight="700").set("font-family", MONO)

    rect(0, 0, 800, height, "#0b0b10")
    # A two-tone pixel cat beside the shell prompt.
    cat = (
        "##          ##",
        "#+#        #+#",
        "#++########++#",
        "##############",
        "###  ####  ###",
        "###  ####  ###",
        "######++######",
        " ####+##+#### ",
        "  ##########  ",
    )
    for y, row in enumerate(cat):
        for x, cell in enumerate(row):
            if cell != " ":
                pixel = rect(36 + 7 * x, 42 + 7 * y, 7, 7, PURPLE if cell == "#" else "#8956bf")
                pixel.set("shape-rendering", "crispEdges")
    mono(164, 94, "kurieus", 58)
    rect(416, 89, 32, 7, PURPLE)
    label(764, 91, "GitHub", 27, GRAY, "end")

    mono(36, 184, f"{grid['totalContributions']:,}", 44, PURPLE)
    label(764, 181, "Contributions in the last year", 27, "#dedce6", "end")
    weeks = [week["contributionDays"] for week in grid["weeks"]]
    counts = [sum(day["contributionCount"] for day in days) for days in weeks]
    peak = max(counts, default=0)
    pitch = 728 / max(53, len(weeks))
    for i, (days, count) in enumerate(zip(weeks, counts)):
        x = 36 + i * pitch
        if count:
            h = max(9, 100 * count / peak)
            column = rect(x, 313 - h, pitch - 4, h, PURPLE, 2)
            ET.SubElement(column, "title").text = f"{days[0]['date']} – {days[-1]['date']}: {count}"
        else:
            rect(x, 304, pitch - 4, 9, "#393643", 2)
    if weeks:
        for days, x, anchor, index in [(weeks[0], 36, "start", 0), (weeks[-1], 764, "end", -1)]:
            stamp = date.fromisoformat(days[index]["date"])
            label(x, 354, stamp.strftime("%b %Y"), 25, GRAY, anchor)

    stats = [
        ("Commits", ("Own repos", own), ("Other repos", other)),
        ("Repositories", ("Personal", owners["User"]), ("Organization", owners["Organization"])),
    ]
    for i, (title, first, second) in enumerate(stats):
        x = 36 + 386 * i
        rect(x, 400, 342, 180, "#17151f", 12)
        label(x + 18, 448, title)
        total = first[1] + second[1]
        label(x + 324, 449, f"{total:,}", 36, PURPLE, "end")
        colors = (PURPLE, "#85829c")
        rect(x + 18, 471, 306, 12, colors[1] if total else "#393643")
        if first[1]:
            rect(x + 18, 471, 306 * first[1] / total, 12, colors[0])
        for j, (name, count) in enumerate((first, second)):
            y = 524 + 35 * j
            rect(x + 18, y - 16, 14, 14, colors[j])
            label(x + 44, y, f"{name} {count:,}", 25, "#c5c1d1")
    if languages:
        mono(36, 660, ">", 36, PURPLE)
        mono(76, 660, "languages", 36)
        label(764, 660, "by commit", 25, GRAY, "end")
        total = sum(languages.values())
        rows = languages.most_common(4)
        if len(languages) > 4:
            rows = rows[:3]
            rows.append(("Other", total - sum(size for _, size in rows)))
        for i, (name, size) in enumerate(rows):
            y = 720 + 54*i
            label(36, y, name if len(name) <= 14 else name[:13] + "…")
            ratio = size / total
            for tick in range(22):
                x = 290 + 17*tick
                rect(x, y - 20, 12, 21, "#302a3d", 2)
                fraction = min(1, ratio * 22 - tick)
                if fraction > 0:
                    rect(x, y - 20, 12 * fraction, 21, PURPLE, 2)
            label(764, y, "<1%" if ratio < .01 else f"{ratio:.0%}", anchor="end")
    ET.indent(svg)
    return ET.tostring(svg, encoding="unicode") + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, help="Saved GraphQL JSON response")
    args = parser.parse_args()
    result = render(json.loads(args.input.read_text()) if args.input else fetch())
    output = ROOT / "assets/terminal/activity.svg"
    output.parent.mkdir(exist_ok=True)
    output.write_text(result, encoding="utf-8")
