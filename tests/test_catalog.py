import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from flowprobe.catalog import Catalog
from flowprobe.scenarios import Case
from flowprobe.targets import OrchardTarget
from flowprobe.service import run_case


class EvidenceCatalogTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.store = Catalog(self.root)
        self.fixture = Path(__file__).resolve().parents[1] / "evidence/example-regression/report.json"

    def test_parallel_capture_and_changed_source(self):
        def capture(_):
            return self.store.record("run/example", self.fixture)
        with ThreadPoolExecutor(max_workers=4) as workers:
            self.assertEqual(set(workers.map(capture, range(8))), {1})
        changed = self.root / "changed.json"
        changed.write_bytes(self.fixture.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.store.record("run/example", changed)
        self.assertEqual(self.store.evidence(1), self.fixture.read_bytes())

    def test_revision_conflict_backup_and_restore(self):
        key = self.store.record(None, self.fixture)
        self.store.review(key, 0, "Investigating", "Checked draft reference.")
        with self.assertRaisesRegex(ValueError, "Another review"):
            self.store.review(key, 0, "Closed", "Older browser tab.")
        self.store.review(key, 1, "Closed", "Verified in the fictional scenario.")
        self.assertEqual(self.store.history("draft", "regression")[0]["status"], "Closed")
        self.assertEqual(self.store.history("quantity"), [])
        restored = self.root / "restore"
        restored.mkdir()
        path = restored / "catalog.sqlite3"
        self.store.backup(path)
        with self.assertRaises(FileExistsError):
            self.store.backup(path)
        copy = Catalog(restored)
        self.assertEqual(copy.evidence(key), self.fixture.read_bytes())
        self.assertEqual(copy.reviews(key), self.store.reviews(key))

    def test_append_only_and_invalid_import(self):
        self.store.record(None, self.fixture)
        with self.assertRaises(sqlite3.IntegrityError), self.store.connection() as db:
            db.execute("UPDATE reports SET outcome='pass'")
        broken = self.root / "invalid.json"
        broken.write_text(json.dumps({"scenario": {}}))
        with self.assertRaises(ValueError):
            self.store.record(None, broken)
        self.assertEqual(len(self.store.history()), 1)

    def test_recover_report_after_catalog_failure(self):
        class Unavailable:
            def record(self, source, path):
                raise OSError("Test storage outage")

        with self.assertRaisesRegex(RuntimeError, "Completed evidence is safe"):
            run_case(Case("quantity", 5), "rules", 8, Path("unused"), self.root, recorder=Unavailable())
        path, = self.root.glob("*/report.json")
        key = self.store.record("run/" + path.parent.name, path)
        self.assertEqual(json.loads(self.store.evidence(key))["outcome"], "pass")

    def test_target_reset_recreates_starting_state(self):
        case = Case("quantity", 5, 0, True)
        target = OrchardTarget()
        with target.session(case, "simulator") as session:
            initial = session.browser.observe()
            open_order = next(a for a in initial.actions if a.label == "Review order #108")
            session.browser.perform(initial, open_order, "")
            self.assertNotEqual(session.browser.observe(), initial)
            session.reset()
            self.assertEqual(session.browser.observe(), initial)
        with self.assertRaises(ValueError):
            target.goal(Case("unknown", 5, 0, True))
