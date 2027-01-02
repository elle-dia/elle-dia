import unittest
from xml.etree import ElementTree as ET

from scripts.profile import render


def payload(*languages):
    repos = [
        {"stargazerCount": 5, "languages": {
            "totalSize": sum(mapping.values()),
            "edges": [{"node": {"name": name}, "size": size}
                      for name, size in mapping.items()],
        }} for mapping in languages
    ]
    return {"data": {"user": {
        "repositories": {"pageInfo": {"hasNextPage": False}, "nodes": repos},
        "contributionsCollection": {
            "totalCommitContributions": 0,
            "totalPullRequestContributions": 0,
            "totalIssueContributions": 0,
            "contributionCalendar": {"totalContributions": 0, "weeks": []},
        },
    }}}


class ProfileTest(unittest.TestCase):
    def test_language_share_uses_combined_bytes_and_groups_tail(self):
        data = payload({"A&B": 10, "B": 20, "C": 18}, {"A&B": 40, "D": 7, "E": 5})
        panel = ET.fromstring(render(data))
        labels = [node.text for node in panel.findall("{*}text")]
        start = labels.index("A&B")
        self.assertEqual(labels[start:start + 8],
                         ["A&B", "50%", "B", "20%", "C", "18%", "Other", "12%"])
        self.assertEqual(labels[-2:], ["Stars", "10"])

    def test_partial_first_week_places_saturday_below_sunday(self):
        data = payload()
        grid = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        grid["weeks"] = [{"contributionDays": [{
            "date": stamp, "weekday": weekday, "contributionCount": 0,
            "contributionLevel": "NONE",
        }]} for stamp, weekday in [("2026-01-03", 6), ("2026-01-04", 0)]]
        panel = ET.fromstring(render(data))
        self.assertIn("No language data", panel.itertext())
        sat, sun = [r for r in panel.findall("{*}rect") if r.find("{*}title") is not None]
        self.assertLess(float(sat.get("x")), float(sun.get("x")))
        self.assertGreater(float(sat.get("y")), float(sun.get("y")))

    def test_partial_api_response_is_not_published(self):
        with self.assertRaises(ValueError):
            render({**payload(), "errors": [{"message": "rate limited"}]})
