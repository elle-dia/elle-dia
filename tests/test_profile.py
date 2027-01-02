import unittest
from xml.etree import ElementTree as ET

from scripts.profile import render


def payload(*commits):
    contributions = [
        {
            "repository": {
                "owner": {"login": owner},
                "primaryLanguage": {"name": language} if language else None,
            },
            "contributions": {"totalCount": count},
        }
        for owner, language, count in commits
    ]
    return {"data": {"user": {
        "repositories": {"pageInfo": {"hasNextPage": False}, "nodes": []},
        "contributionsCollection": {
            "totalCommitContributions": sum(count for _, _, count in commits),
            "commitContributionsByRepository": contributions,
            "contributionCalendar": {"totalContributions": 0, "weeks": []},
        },
    }}}


class ProfileTest(unittest.TestCase):
    def test_language_share_uses_commits_with_known_primary_languages(self):
        data = payload(("kurieus", "A&B", 10), ("org", "B", 20), ("org", "C", 18),
                       ("other", "A&B", 40), ("kurieus", "D", 7), ("org", "E", 5),
                       ("kurieus", None, 25))
        panel = ET.fromstring(render(data))
        labels = [node.text for node in panel.findall("{*}text")]
        start = labels.index("A&B")
        self.assertEqual(labels[start:start + 8],
                         ["A&B", "50%", "B", "20%", "C", "18%", "Other", "12%"])

    def test_commit_ownership_includes_unclassified_repositories(self):
        data = payload(("kurieus", None, 3), ("other", "Python", 2))
        data["data"]["user"]["repositories"]["nodes"] = [
            {"owner": {"login": "kurieus", "__typename": "User"}},
            {"owner": {"login": "org", "__typename": "Organization"}},
        ]
        panel = ET.fromstring(render(data))
        self.assertIn("3 own · 2 other", panel.itertext())
        self.assertIn("1 personal · 1 organization", panel.itertext())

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

    def test_incomplete_commit_breakdown_is_not_published(self):
        data = payload(("kurieus", "Rust", 1))
        data["data"]["user"]["contributionsCollection"]["totalCommitContributions"] = 2
        with self.assertRaises(ValueError):
            render(data)
