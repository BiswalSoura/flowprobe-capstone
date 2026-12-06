import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from flowprobe.benchmark import cases, demonstrations, fit
from flowprobe.browser import ChromeFixture
from flowprobe.engine import replay, run
from flowprobe.fixture import serve_fixture
from flowprobe.policies import rule_scores
from flowprobe.scenarios import Case, GOALS, SPLITS
from flowprobe.service import local_browser, run_case


class ProjectTests(unittest.TestCase):
    def test_disjoint_split_groups(self):
        combined = [family for families in SPLITS.values() for family in families]
        self.assertEqual(len(set(combined)), len(combined))
        self.assertEqual(len(cases("test", 3, True)), 48)

    def test_external_origin_is_rejected(self):
        for origin in ["https://example.com", "http://127.0.0.1:71/elsewhere",
                       "http://127.0.0.1:71@other.example"]:
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                ChromeFixture(origin)

    def test_fixture_server_has_asset_and_restricts_request_paths(self):
        with serve_fixture() as origin:
            with urlopen(origin + "/fixture-core.js") as response:
                self.assertIn("default-src 'none'", response.headers["Content-Security-Policy"])
                self.assertIn(b"createFixture", response.read())
            for request, code in [
                (Request(origin + "/README.md"), 404),
                (Request(origin + "/", headers={"Host": "example.com"}), 403),
            ]:
                with self.assertRaises(HTTPError) as error:
                    urlopen(request)
                self.assertEqual(error.exception.code, code)


@unittest.skipUnless(shutil.which("node"), "Node.js is required for the simulator")
class SimulatorTests(unittest.TestCase):
    def test_rule_policy_replays_all_planted_regressions(self):
        with local_browser() as browser:
            for name, goal in GOALS.items():
                for faulty in (True, False):
                    with self.subTest(workflow=name, faulty=faulty):
                        case = Case(name, 0, 0, faulty)
                        browser.load(case.path)
                        result = run(browser, goal, rule_scores, 8)
                        self.assertEqual(result.outcome, "regression" if faulty else "pass")
                        browser.load(case.path)
                        rerun = replay(browser, goal, result.trace)
                        self.assertEqual((result.actual, result.outcome), (rerun.actual, rerun.outcome))

    def test_inconclusive_and_stale_actions(self):
        case = Case("draft", 0)
        with local_browser() as browser:
            browser.load(case.path)
            before = browser.observe()
            result = run(browser, GOALS["draft"], rule_scores, 1)
            self.assertEqual(result.outcome, "inconclusive")
            with self.assertRaises(ValueError):
                browser.perform(before, before.actions[0], "")

    def test_fitting_changes_loss_and_evidence_persists(self):
        with local_browser() as browser:
            train = demonstrations(browser, "train", variants=1)
            validation = demonstrations(browser, "validation", variants=1)
        best, history = fit(train, validation, seed=42, epochs=8, learning_rate=0.02)
        self.assertEqual(len(best[2]), 4)
        self.assertLess(history[-1]["train_loss"], history[0]["train_loss"])
        with TemporaryDirectory() as folder:
            case = Case("draft", 0, 0, True)
            report, path = run_case(case, "rules", 8, Path("unused.pt"), folder)
            self.assertTrue(report["reproduced"])
            self.assertTrue((path / "checkpoint.json").is_file())
            self.assertFalse((path / "checkpoint.png").exists())
            self.assertEqual(json.loads((path / "report.json").read_text()), report)


@unittest.skipUnless(os.getenv("FLOWPROBE_TEST_CHROMIUM") == "1", "Enable for a local Chromium smoke test")
class ChromiumTests(unittest.TestCase):
    def test_chromium_regression_and_png(self):
        case = Case("draft", 5, 0, True)
        with TemporaryDirectory() as folder:
            report, path = run_case(case, "rules", 8, Path("unused.pt"), folder, "chromium")
            self.assertEqual(report["outcome"], "regression")
            self.assertTrue(report["reproduced"])
            self.assertTrue((path / "checkpoint.png").read_bytes().startswith(b"\x89PNG"))
