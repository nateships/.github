import re
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

import build


class ProfileTests(unittest.TestCase):
    def test_linked_images(self):
        files, readme = build.render(0, [0] * 364, {})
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
        before, _ = build.render(0, [0] * 364, {})
        after, readme = build.render(1, [0] * 363 + [1], {"rolle": "v1&2"})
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

    def test_missing_days_abort_before_writing(self):
        with (
            patch.object(build, "fetch", return_value={"total": 0, "levels": [0] * 363, "releases": {}}),
            patch.object(build.Path, "write_text") as write,
        ):
            with self.assertRaises(ValueError):
                build.main()
            write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
