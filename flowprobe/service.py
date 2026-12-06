from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import os
import re
import sqlite3
from typing import Protocol
from uuid import uuid4

from .benchmark import fingerprint, write_json
from .catalog import Catalog
from .engine import replay, run
from .policies import load_ranker, rule_scores
from .targets import OrchardTarget, WorkflowTarget, local_browser


class EvidenceRecorder(Protocol):
    def record(self, source: str, path: Path) -> int: ...


def run_case(case, policy, budget, model_path, destination, backend="simulator", *,
             target: WorkflowTarget | None = None, recorder: EvidenceRecorder | None = None):
    target = target if target is not None else OrchardTarget()
    goal = target.goal(case)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", case.id):
        raise ValueError("Case identifier must be safe for local evidence storage.")
    if type(budget) is not int or not 1 <= budget <= 20:
        raise ValueError("Choose an action budget from 1 to 20.")
    if policy == "neural":
        score = load_ranker(model_path).scores
        model_hash = fingerprint(model_path)
    elif policy == "rules":
        score = rule_scores
        model_hash = None
    else:
        raise ValueError("Choose the rules or neural policy.")
    with target.session(case, backend) as session:
        browser = session.browser
        result = run(browser, goal, score, budget)
        screenshot = browser.screenshot()
        checkpoint = browser.observe()
        reproduced = None
        if result.outcome == "regression":
            session.reset()
            rerun = replay(browser, goal, result.trace)
            reproduced = bool(rerun and rerun.outcome == result.outcome and rerun.actual == result.actual)
    report = {
        "schema_version": 1, "target": target.name, "target_version": target.version, "goal": goal.title, "case_id": case.id, "scenario": asdict(case),
        "policy": policy, "backend": backend, "budget": budget, "model_sha256": model_hash,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "reproduced": reproduced, **asdict(result),
    }
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=True)
    name = f"{case.id}-{uuid4().hex[:10]}"
    pending = root / f".{name}.tmp"
    pending.mkdir()
    try:
        if screenshot is not None:
            (pending / "checkpoint.png").write_bytes(screenshot)
        write_json(pending / "checkpoint.json", asdict(checkpoint))
        write_json(pending / "report.json", report)
        os.rename(pending, root / name)
    finally:
        if pending.exists():
            for path in pending.iterdir():
                path.unlink()
            pending.rmdir()
    try:
        store = recorder if recorder is not None else Catalog(root)
        store.record("run/" + name, root / name / "report.json")
    except (OSError, ValueError, sqlite3.Error) as error:
        raise RuntimeError(f"Completed evidence is safe at {root / name}. "
                           f"Repair the catalog and run python -m flowprobe.catalog --runs \"{root}\" sync.") from error
    return report, root / name
