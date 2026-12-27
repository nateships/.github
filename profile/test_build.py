import datetime as dt
import re
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

import build


class ProfileTests(unittest.TestCase):
    today = dt.date(2026, 12, 14)

    def setUp(self):
        self.stats = {name: build.AppStats(0, "Go", "#00ADD8") for name, *_ in build.APPS}
        self.empty = {dt.date(2026, m, 1): 0 for m in range(1, 13)}

    def test_linked_images(self):
        files, readme = build.render(self.empty, self.today, {}, 0, self.stats)
        self.assertEqual(readme.count(build.SITE), 1)
        self.assertNotIn("nateships.dev", files["desk.svg"])
        self.assertNotIn("nateships.dev", files["desk-phone.svg"])
        references = re.findall(r'(?:srcset|src)="([^"]+)"', readme)
        self.assertCountEqual(references, [build.RAW + name for name in files])
        for repo, *_ in build.APPS + build.MORE:
            self.assertIn(f'href="{build.GITHUB}/{repo}"', readme)
        for name, content in files.items():
            with self.subTest(name=name):
                svg = ET.fromstring(content)
                self.assertEqual(svg.get("width"), "400" if "-phone" in name else "900")
                for node in svg.iter():
                    self.assertNotEqual(node.tag, f"{{{build.SVG}}}script")
                    self.assertTrue(node.get("href", "#").startswith(("#", "data:image/")))
                if "@keyframes" in content:
                    self.assertIn("prefers-reduced-motion", content)
                if name.startswith("desk"):
                    self.assertEqual(
                        content.count("data:image/webp"), 1 if name.endswith("-still.svg") else 2
                    )
                if name.endswith("-still.svg"):
                    self.assertNotIn("@keyframes", content)

    def test_updates_are_limited_to_the_affected_images(self):
        before, _ = build.render(self.empty, self.today, {}, 0, self.stats)
        after, readme = build.render(
            {**self.empty, dt.date(2026, 12, 1): 1}, self.today, {"rolle": "v1&2"}, 0, self.stats
        )
        self.assertIn("v1&amp;2", readme)
        self.assertIn("v1&amp;2", after["project-rolle.svg"])
        self.assertCountEqual(
            [k for k in after if after[k] != before[k]],
            [
                "skyline.svg",
                "skyline-phone.svg",
                "skyline-still.svg",
                "skyline-phone-still.svg",
                "project-rolle.svg",
                "project-rolle-phone.svg",
            ],
        )

    def test_ranking_and_accessible_stats(self):
        self.stats["rolle"] = build.AppStats(3, "Go", "#00ADD8")
        self.stats["sleepbar"] = build.AppStats(1, "Swift", "#F05138")
        self.stats["hemodiff"] = build.app_stats(
            "hemodiff", {"stargazerCount": 0, "primaryLanguage": {"name": "JavaScript"}}
        )
        files, readme = build.render(self.empty, self.today, {}, 0, self.stats)
        order = re.findall(r'href="https://github.com/nateships/([\w-]+)"', readme)
        self.assertEqual(order, ["rolle", "sleepbar", "hemodiff"] + [r[0] for r in build.MORE])
        for name, label in [
            ("rolle", "Go, 3 stars"),
            ("sleepbar", "Swift, 1 star"),
            ("hemodiff", "Blood, 0 stars"),
        ]:
            self.assertIn(label, readme)
            for suffix in (".svg", "-phone.svg"):
                self.assertIn(label, files["project-" + name + suffix])
        self.assertNotIn("stars", files["project-homelab.svg"])

    def test_ties_follow_catalog_order(self):
        _, readme = build.render(self.empty, self.today, {}, 0, self.stats)
        links = [readme.index(f'href="{build.GITHUB}/{repo}"') for repo, *_ in build.APPS]
        self.assertEqual(links, sorted(links))

    def test_missing_language_and_invalid_counts(self):
        self.assertEqual(
            build.app_stats("rolle", {"stargazerCount": 0, "primaryLanguage": None}).label, "0 stars"
        )
        with self.assertRaises(ValueError):
            build.app_stats("rolle", {"stargazerCount": None, "primaryLanguage": None})

    def test_current_streak(self):
        day = dt.timedelta(days=1)
        days = {self.today - i * day: n for i, n in enumerate([6, 1, 24, 0, 1])}
        self.assertEqual(build.current_streak(days, self.today), 3)
        days[self.today] = 0
        self.assertEqual(build.current_streak(days, self.today), 2)
        days[self.today - day] = 0
        self.assertEqual(build.current_streak(days, self.today), 0)
        days[self.today] = 1
        self.assertEqual(build.current_streak(days, self.today), 1)

    def test_streak_older_than_chart(self):
        day = dt.timedelta(days=1)
        days = {self.today - i * day: 1 for i in range(365)}
        previous = [
            {"date": (self.today - (365 + i) * day).isoformat(), "contributionCount": int(i < 2)}
            for i in range(365)
        ]
        calendar = {"totalContributions": 2, "weeks": [{"contributionDays": previous}]}
        with patch.object(build, "fetch_calendar", return_value=(calendar, {})) as load:
            self.assertEqual(build.current_streak(days, self.today), 367)
            load.assert_called_once()

    def test_streak_in_every_chart(self):
        for count, label in [(0, "No active streak"), (1, "1-day streak"), (1200, "1,200-day streak")]:
            files, readme = build.render(self.empty, self.today, {}, count, self.stats)
            self.assertIn(label, readme)
            for name, contents in files.items():
                if name.startswith("skyline"):
                    self.assertIn(label, contents)
                    self.assertEqual('class="ember"' in contents, count > 0)

    def test_leap_year_and_partial_month(self):
        today = dt.date(2024, 3, 5)
        start = build.calendar_start(today)
        self.assertEqual(start, dt.date(2023, 4, 1))
        count = (today - start).days + 1
        days = [
            {"date": (start + dt.timedelta(days=i)).isoformat(), "contributionCount": 1}
            for i in range(count)
        ]
        calendar = {"totalContributions": count, "weeks": [{"contributionDays": days}]}
        months = build.monthly_counts(build.daily_counts(calendar, start, today))
        self.assertEqual(len(months), 12)
        self.assertEqual(months[dt.date(2024, 2, 1)], 29)
        self.assertEqual(months[dt.date(2024, 3, 1)], 5)
        self.assertEqual(build.period(months, today), "Apr 1, 2023 – Mar 5, 2024")
        files, readme = build.render(months, today, {}, 1, self.stats)
        self.assertIn("Feb 29, Mar 5", readme)
        for name in ("skyline.svg", "skyline-phone.svg"):
            values = [node.text for node in ET.fromstring(files[name]).iter(f"{{{build.SVG}}}text")]
            self.assertEqual(values[-4:], ["29", "Feb", "5", "Mar"])
        calendar["totalContributions"] += 1
        with self.assertRaisesRegex(ValueError, "disagree"):
            build.daily_counts(calendar, start, today)
        days.pop()
        with self.assertRaisesRegex(ValueError, "No contribution count"):
            build.daily_counts(calendar, start, today)


if __name__ == "__main__":
    unittest.main()
