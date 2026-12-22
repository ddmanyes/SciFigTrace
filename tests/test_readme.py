"""Make sure the downloaded package has working examples in both languages."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Readme(unittest.TestCase):
    def test_both_languages_link_to_shipped_examples(self):
        sample = json.loads(
            (ROOT / "samples/expected.json").read_text(encoding="utf-8")
        )
        for filename, other in [
            ("README.md", "README.en.md"),
            ("README.en.md", "README.md"),
        ]:
            for directory in (ROOT, ROOT / "samples"):
                with self.subTest(filename=filename, folder=directory.name):
                    text = (directory / filename).read_text(encoding="utf-8")
                    self.assertIn("](" + other + ")", text)
                    self.assertIn("samples/mice.pdf", text)
                    for sample_name in (
                        "mirrored",
                        "scaled",
                        "edge",
                        "reverse",
                        "texture",
                        "insufficient",
                    ):
                        mode = (
                            "western-deep"
                            if sample_name in ("edge", "reverse")
                            else "western"
                        )
                        if sample_name in ("texture", "insufficient"):
                            mode = "western-texture"
                        command = f"samples/western-blot/{sample_name} --cross-review {mode} --out demo-{sample_name}"
                        self.assertIn(command, text)
                        self.assertTrue(
                            (ROOT / "samples/western-blot" / sample_name).is_dir()
                        )
                    if directory == ROOT:
                        self.assertIn("v" + sample["version"], text)
                        self.assertIn("install.py both --check", text)
                    for link in re.findall(r"\]\(([^)]+)\)", text):
                        path = link.split("#", 1)[0]
                        if path and "://" not in path:
                            self.assertTrue((directory / path).exists(), path)
