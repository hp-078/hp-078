"""Entry-point tests: what lands on disk when each data source succeeds or fails."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import build_stats  # noqa: E402
from net import FetchError  # noqa: E402
from test_cards import LEETCODE, profile  # noqa: E402

CARDS = {f"{card}-{mode}.svg" for card in ("overview", "languages", "leetcode") for mode in ("light", "dark")}


class MainTests(unittest.TestCase):
    def run_main(self, out_dir, github=None, leetcode=None, token="t"):
        env = {"GITHUB_TOKEN": token, "OUT_DIR": str(out_dir)}
        with mock.patch.dict(os.environ, env, clear=False), \
             mock.patch.object(build_stats, "fetch_github", **(github or {"return_value": profile()})), \
             mock.patch.object(build_stats, "fetch_leetcode", **(leetcode or {"return_value": LEETCODE})):
            return build_stats.main()

    def test_success_writes_all_six_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.run_main(Path(tmp)), 0)
            self.assertEqual({p.name for p in Path(tmp).iterdir()}, CARDS)

    def test_leetcode_outage_keeps_previous_leetcode_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "leetcode-light.svg"
            old.write_text("previous", encoding="utf-8")
            code = self.run_main(Path(tmp), leetcode={"side_effect": FetchError("down")})
            self.assertEqual(code, 0)
            self.assertEqual(old.read_text(encoding="utf-8"), "previous")
            self.assertTrue((Path(tmp) / "overview-dark.svg").exists())

    def test_github_outage_fails_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = self.run_main(Path(tmp), github={"side_effect": FetchError("down")})
            self.assertEqual(code, 1)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_missing_token_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.run_main(Path(tmp), token=" "), 2)


if __name__ == "__main__":
    unittest.main()
