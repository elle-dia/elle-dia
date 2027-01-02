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

    def label(x, y, value, size=27, color="#f6f6f9", anchor="start"):
        node = ET.SubElement(svg, "text", x=str(x), y=str(y), fill=color, attrib={
            "font-size": str(size), "text-anchor": anchor})
        node.text = value
        return node

    def rect(x, y, w, h, fill):
        return ET.SubElement(svg, "rect", x=f"{x:g}", y=str(y), width=f"{w:g}",
                             height=str(h), fill=fill)

    def number(x, y, value, size=27):
        label(x, y, value, size, anchor="end").set("font-family", MONO)

    def bar(x, y, width, ratio, track="#302e39"):
        rect(x, y, width, 8, track)
        if ratio:
            rect(x, y, width * ratio, 8, PURPLE)

    rect(0, 0, 800, height, "#0b0b10")
    name = label(36, 91, "kurieus", 60)
    ET.SubElement(name, "tspan", fill=PURPLE).text = "_"
    rect(36, 124, 728, 1, "#292930")
    label(36, 184, "Contributions in the last year")
    number(764, 184, f"{grid['totalContributions']:,}", 38)
    rect(36, 313, 728, 1, "#393643")
    weeks = [week["contributionDays"] for week in grid["weeks"]]
    counts = [sum(day["contributionCount"] for day in days) for days in weeks]
    peak = max(counts, default=0)
    pitch = 728 / max(53, len(weeks))
    for i, (days, count) in enumerate(zip(weeks, counts)):
        x = 36 + i * pitch
        if count:
            h = max(9, 100 * count / peak)
            column = rect(x, 313 - h, pitch - 4, h, PURPLE)
            ET.SubElement(column, "title").text = f"{days[0]['date']} – {days[-1]['date']}: {count}"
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
        label(x, 442, title, 30)
        total = first[1] + second[1]
        number(x + 342, 442, f"{total:,}", 34)
        bar(x, 467, 342, first[1] / total if total else 0, "#85829c" if total else "#302e39")
        for j, (name, count) in enumerate((first, second)):
            y = 521 + 39 * j
            label(x, y, name, 25, GRAY)
            number(x + 342, y, f"{count:,}", 25)
    if languages:
        rect(36, 600, 728, 1, "#292930")
        label(36, 660, "Languages", 36)
        label(764, 660, "by commit", 25, GRAY, "end")
        total = sum(languages.values())
        rows = languages.most_common(4)
        if len(languages) > 4:
            rows = rows[:3]
            rows.append(("Other", total - sum(size for _, size in rows)))
        for i, (name, size) in enumerate(rows):
            y = 720 + 54 * i
            label(36, y, name if len(name) <= 14 else name[:13] + "…")
            ratio = size / total
            bar(290, y - 13, 370, ratio)
            number(764, y, "<1%" if ratio < .01 else f"{ratio:.0%}")
    ET.indent(svg)
    return ET.tostring(svg, encoding="unicode") + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, help="Saved GraphQL JSON response")
    args = parser.parse_args()
    result = render(json.loads(args.input.read_text()) if args.input else fetch())
    output = ROOT / "assets/overview/activity.svg"
    output.parent.mkdir(exist_ok=True)
    output.write_text(result, encoding="utf-8")
