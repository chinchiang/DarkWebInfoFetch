import unittest
from pathlib import Path

from scripts.check_node import check


class NodeVersionTests(unittest.TestCase):
    def test_security_floor_and_lts(self):
        check("v24.24.0", "Krypton")
        for value, lts in [("v22.22.0", "Jod"), ("v24.22.3", "Krypton"),
                           ("v24.24.0", False), ("v26.1.0", "Other"),
                           ("v24.24.1-rc.1", "Krypton")]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                check(value, lts)

    def test_latest_filters_other_lines_and_compares_numerically(self):
        releases = [{"version": v, "lts": lts} for v, lts in [
            ("v26.0.0", "Other"), ("v24.24.9", "Krypton"),
            ("v24.25.0", False), ("v24.24.10", "Krypton")]]
        check("v24.24.10", "Krypton", releases)
        with self.assertRaises(ValueError):
            check("v24.24.9", "Krypton", releases)
        with self.assertRaises(ValueError):
            check("v24.24.10", "Krypton", [])

    def test_shared_workflow_policy(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("fetch", "publish", "validate"):
            with self.subTest(name=name):
                workflow = (root / ".github/workflows" / f"{name}.yml").read_text()
                self.assertIn("node-version-file: .node-version", workflow)
                self.assertIn("check-latest: true", workflow)
                self.assertNotIn("node-version:", workflow)
                if name == "validate":
                    self.assertIn("schedule:", workflow)
                    self.assertIn("scripts/check_node.py --latest", workflow)
