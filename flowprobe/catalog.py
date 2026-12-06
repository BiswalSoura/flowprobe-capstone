"""Durable, workstation-local evidence and triage for the built-in QA workflows."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3


DEFAULT_RUNS = Path(__file__).resolve().parents[1] / "artifacts/runs"
STATUSES = ("Open", "Investigating", "Closed")
SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL UNIQUE,
    captured TEXT NOT NULL,
    workflow TEXT NOT NULL,
    policy TEXT NOT NULL,
    backend TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('pass','regression','inconclusive')),
    digest TEXT NOT NULL,
    payload BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS reports_workflow_outcome ON reports(workflow, outcome, id);
CREATE TABLE IF NOT EXISTS reviews (
    report_id INTEGER NOT NULL REFERENCES reports(id),
    revision INTEGER NOT NULL CHECK(revision > 0),
    status TEXT NOT NULL CHECK(status IN ('Open','Investigating','Closed')),
    note TEXT NOT NULL,
    recorded TEXT NOT NULL,
    PRIMARY KEY(report_id, revision)
);
"""


def timestamp():
    return datetime.now(timezone.utc).isoformat()


class Catalog:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / "catalog.sqlite3"
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise ValueError("Unsupported evidence catalog version.")
            if version == 0:
                for statement in SCHEMA.split(";"):
                    if statement.strip():
                        db.execute(statement)
                for table in ("reports", "reviews"):
                    for action in ("UPDATE", "DELETE"):
                        db.execute(f"CREATE TRIGGER immutable_{table}_{action} BEFORE {action} ON {table} "
                                   "BEGIN SELECT RAISE(ABORT, 'Evidence records are append-only'); END")
                db.execute("PRAGMA user_version=1")

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    def record(self, source, path):
        with Path(path).open("rb") as stream:
            data = stream.read(2_000_001)
        if len(data) > 2_000_000:
            raise ValueError("Report exceeds the evidence size limit.")
        report = json.loads(data)
        if not isinstance(report, dict) or not isinstance(report.get("scenario"), dict):
            raise ValueError("Evidence must contain a report and scenario.")
        required = {"schema_version", "trace", "outcome", "backend", "policy", "budget",
                    "actual", "expected", "detail", "reproduced"}
        if not required.issubset(report):
            raise ValueError("Evidence is missing required fields.")
        workflow = report["scenario"].get("workflow")
        if (type(report["schema_version"]) is not int or report["schema_version"] != 1 or not isinstance(workflow, str) or not 1 <= len(workflow) <= 100
                or report["outcome"] not in ("pass", "regression", "inconclusive")
                or report["backend"] not in ("visible-browser", "simulator", "chromium")
                or report["policy"] not in ("neural", "rules")
                or type(report["budget"]) is not int or not 1 <= report["budget"] <= 100
                or not isinstance(report["trace"], list) or len(report["trace"]) > report["budget"]
                or not isinstance(report["detail"], str)
                or (report["reproduced"] is not None and type(report["reproduced"]) is not bool)
                or not isinstance(report["actual"], dict) or not isinstance(report["expected"], dict)):
            raise ValueError("Report does not match the supported Orchard evidence format.")
        digest = hashlib.sha256(data).hexdigest()
        if source is None:
            source = "import/" + digest
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT id,digest FROM reports WHERE source=?", (source,)).fetchone()
            if previous:
                if previous["digest"] != digest:
                    raise ValueError(f"Source changed after capture: {source}")
                return previous["id"]
            cursor = db.execute(
                "INSERT INTO reports(source,captured,workflow,policy,backend,outcome,digest,payload) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (source, timestamp(), workflow, report["policy"], report["backend"],
                 report["outcome"], digest, data))
            return cursor.lastrowid

    def history(self, workflow=None, outcome=None, before=None):
        query = """SELECT id,source,captured,workflow,backend,policy,outcome,
                   COALESCE((SELECT status FROM reviews WHERE report_id=id
                   ORDER BY revision DESC LIMIT 1),'Open') AS status FROM reports"""
        conditions, values = [], []
        for column, value in (("workflow", workflow), ("outcome", outcome)):
            if value is not None:
                conditions.append(column + "=?")
                values.append(value)
        if before is not None:
            conditions.append("id<?")
            values.append(before)
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        with self.connection() as db:
            return [dict(row) for row in db.execute(query + " ORDER BY id DESC LIMIT 50", values)]

    def evidence(self, report_id):
        with self.connection() as db:
            row = db.execute("SELECT digest,payload FROM reports WHERE id=?", (report_id,)).fetchone()
            if row is None:
                raise ValueError("Unknown evidence record.")
            if hashlib.sha256(row["payload"]).hexdigest() != row["digest"]:
                raise ValueError("Stored evidence failed its SHA-256 check.")
            return row["payload"]

    def reviews(self, report_id):
        with self.connection() as db:
            return [dict(row) for row in db.execute("SELECT revision,status,note,recorded FROM reviews "
                                                    "WHERE report_id=? ORDER BY revision", (report_id,))]

    def review(self, report_id, revision, status, note):
        if status not in STATUSES or not 1 <= len(note.strip()) <= 500:
            raise ValueError("Choose a status and enter a note of 1 to 500 characters.")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT outcome FROM reports WHERE id=?", (report_id,)).fetchone()
            if row is None or row["outcome"] != "regression":
                raise ValueError("Triage requires a regression report.")
            current = db.execute("SELECT COUNT(*) FROM reviews WHERE report_id=?", (report_id,)).fetchone()[0]
            if revision != current:
                raise ValueError("Another review was saved. Refresh and read it before retrying.")
            db.execute("INSERT INTO reviews VALUES(?,?,?,?,?)",
                       (report_id, current + 1, status, note.strip(), timestamp()))

    def backup(self, path):
        path = Path(path)
        # Reserve a fresh destination so an existing backup cannot be replaced.
        with path.open("xb"):
            pass
        try:
            with self.connection() as db, closing(sqlite3.connect(path)) as target:
                db.backup(target)
                if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Backup failed SQLite integrity check.")
        except Exception:
            path.unlink()
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=DEFAULT_RUNS)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sync", help="Capture completed local runner reports, including older evidence.")
    add = commands.add_parser("import-report", help="Capture an explicitly selected browser evidence file.")
    add.add_argument("report", type=Path)
    commands.add_parser("verify", help="Check database integrity and every stored report digest.")
    backup = commands.add_parser("backup")
    backup.add_argument("destination", type=Path)
    args = parser.parse_args()
    store = Catalog(args.runs)
    if args.command == "sync":
        paths = sorted(p for p in args.runs.glob("*/report.json") if not p.parent.name.startswith("."))
        for path in paths:
            store.record("run/" + path.parent.name, path)
        print(f"Checked {len(paths)} completed runner reports.")
    elif args.command == "import-report":
        print("Evidence record", store.record(None, args.report))
    elif args.command == "backup":
        store.backup(args.destination)
        print("Backup verified:", args.destination)
    else:
        with store.connection() as db:
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Catalog consistency check failed.")
            count = 0
            for row in db.execute("SELECT digest,payload FROM reports"):
                if hashlib.sha256(row["payload"]).hexdigest() != row["digest"]:
                    raise ValueError("Evidence digest mismatch.")
                count += 1
        print(f"Verified {count} report digests and SQLite integrity.")


if __name__ == "__main__":
    main()
