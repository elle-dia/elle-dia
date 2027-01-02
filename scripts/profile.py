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
TONES = (PURPLE, "#b6b4c2", "#868492", "#605e6e")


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
    stats_y = 607 + ((min(len(languages), 4) + 1) // 2) * 50 if languages else 426
    height = stats_y + 335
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

    def rule(y):
        rect(30, y, 740, 1, "#292930")

    def bar(y, values):
        total = sum(values)
        x = 30
        if not total:
            rect(x, y, 740, 12, "#292930")
        for value, color in zip(values, TONES):
            if value:
                width = 740 * value / total
                rect(x, y, width, 12, color)
                x += width

    rect(0, 0, 800, height, "#0b0b10")
    label(30, 80, "GitHub", 42, "#f1f1f5", weight="500")
    label(770, 80, "@kurieus", 25, GRAY, "end")
    rule(108)
    label(30, 168, "Contributions in the last year", color="#c9c9d1")
    label(770, 168, f"{grid['totalContributions']:,}", anchor="end")

    weeks = [week["contributionDays"] for week in grid["weeks"]]
    counts = [sum(day["contributionCount"] for day in days) for days in weeks]
    peak = max(counts, default=0)
    pitch = 740 / max(53, len(weeks))
    rule(310)
    last_month = -50
    for i, (days, count) in enumerate(zip(weeks, counts)):
        x = 30 + i * pitch
        if count:
            h = max(2, 115 * count / peak)
            column = rect(x + 2, 310 - h, pitch - 4, h, PURPLE)
            ET.SubElement(column, "title").text = f"{days[0]['date']} – {days[-1]['date']}: {count}"
        for day in days:
            stamp = date.fromisoformat(day["date"])
            if stamp.day == 1 and x - last_month > 40 and x <= 740:
                label(x, 350, str(stamp.month), 25, GRAY)
                last_month = x

    if languages:
        rule(380)
        label(30, 427, "Top languages by commit", color="#c9c9d1")
        total = sum(languages.values())
        rows = languages.most_common(4)
        if len(languages) > 4:
            rows = rows[:3]
            rows.append(("Other", total - sum(size for _, size in rows)))
        bar(455, [size for _, size in rows])
        for i, (name, size) in enumerate(rows):
            x, y = 30 + 390 * (i % 2), 526 + 50 * (i // 2)
            rect(x, y - 17, 16, 16, TONES[i])
            label(x + 27, y, name if len(name) <= 14 else name[:13] + "…")
            ratio = size / total
            label(x + 350, y, "<1%" if ratio < .01 else f"{ratio:.0%}", color=GRAY, anchor="end")

    rule(stats_y - 46)
    label(30, stats_y, "Stats", color="#c9c9d1")
    stats = [
        ("Commits", ("Own repos", own), ("Other repos", other)),
        ("Repositories", ("Personal", owners["User"]), ("Organization", owners["Organization"])),
    ]
    for i, (title, first, second) in enumerate(stats):
        y = stats_y + 71 + i * 150
        if i:
            rule(y - 53)
        label(30, y, title, color="#c9c9d1")
        label(770, y, f"{first[1] + second[1]:,}", 38, anchor="end")
        bar(y + 23, [first[1], second[1]])
        for j, (name, count) in enumerate((first, second)):
            x = 30 + 340 * j
            rect(x, y + 58, 14, 14, TONES[j])
            label(x + 25, y + 73, f"{name} {count:,}", 25, "#c9c9d1")
    ET.indent(svg)
    return ET.tostring(svg, encoding="unicode") + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, help="Saved GraphQL JSON response")
    args = parser.parse_args()
    result = render(json.loads(args.input.read_text()) if args.input else fetch())
    output = ROOT / "assets/profile/activity.svg"
    output.parent.mkdir(exist_ok=True)
    output.write_text(result, encoding="utf-8")
