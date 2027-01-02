import unittest
from datetime import datetime
from xml.etree import ElementTree as ET

from scripts.profile import render, contribution_window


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
    def test_year_window_rolls_at_midnight_in_japan(self):
        for instant, start, end in [
            ("2027-01-02T14:59:59+00:00", "2026-01-02", "2027-01-02"),
            ("2027-01-02T15:00:00+00:00", "2026-01-03", "2027-01-03"),
            ("2024-02-29T00:00:00+09:00", "2023-03-01", "2024-02-29"),
        ]:
            with self.subTest(instant=instant):
                self.assertEqual(contribution_window(datetime.fromisoformat(instant)), {
                    "from": start + "T15:00:00Z", "to": end + "T14:59:59Z",
                })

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
        labels = [node.text for node in panel.findall("{*}text")]
        for name, expected in [("Own repos", "3"), ("Other repos", "2"),
                               ("Personal", "1"), ("Organization", "1")]:
            self.assertEqual(labels[labels.index(name) + 1], expected)

    def test_weekly_totals_include_partial_weeks_and_skip_empty_weeks(self):
        data = payload()
        grid = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        grid["totalContributions"] = 6
        grid["weeks"] = [{"contributionDays": [
            {"date": f"2026-01-{day:02}", "contributionCount": count}
            for day, count in week
        ]} for week in [[(3, 2)], [(4, 0)], [(11, 1), (12, 3)]]]
        panel = ET.fromstring(render(data))
        self.assertNotIn("by commit", panel.itertext())
        columns = panel.findall("{*}rect/{*}title")
        self.assertEqual([node.text for node in columns],
                         ["2026-01-03 – 2026-01-03: 2", "2026-01-11 – 2026-01-12: 4"])

    def test_partial_api_response_is_not_published(self):
        with self.assertRaises(ValueError):
            render({**payload(), "errors": [{"message": "rate limited"}]})

    def test_incomplete_commit_breakdown_is_not_published(self):
        data = payload(("kurieus", "Rust", 1))
        data["data"]["user"]["contributionsCollection"]["totalCommitContributions"] = 2
        with self.assertRaises(ValueError):
            render(data)
