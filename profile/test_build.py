import datetime as dt
import re
import unittest
import xml.etree.ElementTree as ET

import build


class ProfileTests(unittest.TestCase):
    today = dt.date(2026, 12, 14)

    def setUp(self):
        self.empty = {dt.date(2026, m, 1): 0 for m in range(1, 13)}

    def test_linked_images(self):
        files, readme = build.render(self.empty, self.today, {})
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
        before, _ = build.render(self.empty, self.today, {})
        after, readme = build.render(
            {**self.empty, dt.date(2026, 12, 1): 1}, self.today, {"rolle": "v1&2"}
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
        months = build.monthly_counts(calendar, today)
        self.assertEqual(len(months), 12)
        self.assertEqual(months[dt.date(2024, 2, 1)], 29)
        self.assertEqual(months[dt.date(2024, 3, 1)], 5)
        self.assertEqual(build.period(months, today), "Apr 1, 2023 – Mar 5, 2024")
        files, readme = build.render(months, today, {})
        self.assertIn("Feb 29, Mar 5", readme)
        for name in ("skyline.svg", "skyline-phone.svg"):
            values = [node.text for node in ET.fromstring(files[name]).iter(f"{{{build.SVG}}}text")]
            self.assertEqual(values[-4:], ["29", "Feb", "5", "Mar"])
        calendar["totalContributions"] += 1
        with self.assertRaisesRegex(ValueError, "disagree"):
            build.monthly_counts(calendar, today)
        days.pop()
        with self.assertRaisesRegex(ValueError, "No contribution count"):
            build.monthly_counts(calendar, today)


if __name__ == "__main__":
    unittest.main()
