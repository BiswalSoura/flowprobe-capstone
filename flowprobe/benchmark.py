from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from statistics import mean

import torch
from torch import nn

from .data_analysis import validate_decisions
from .engine import replay, run, step_for
from .policies import ActionRanker, FEATURE_VERSION, features, rule_scores
from .scenarios import Case, EXPERT, GOALS, SPLITS


CONTROL_KEYS = ("new", "existing", "reference", "saveDraft", "reopen", "submit",
                "hold", "reason", "confirmHold", "adjust", "quantity", "saveQuantity")


def cases(split, variants, include_faults=False):
    fault_values = (False, True) if include_faults else (False,)
    return [
        Case(workflow, family, variant, faulty)
        for family in SPLITS[split] for workflow in GOALS for variant in range(variants)
        for faulty in fault_values
    ]


def demonstrations(browser, split, variants=5):
    groups = []
    for case in cases(split, variants):
        goal = GOALS[case.workflow]
        browser.load(case.path)
        for key in EXPERT[case.workflow]:
            obs = browser.observe()
            step = step_for(goal, obs)
            if step is None:
                raise RuntimeError(f"Expert reached an unexpected state in {case.id}.")
            choices = [action for action in obs.actions if action.kind == step.kind]
            index = CONTROL_KEYS.index(key)
            target = f"control-{(index + 2 + 17 * case.family + 23 * case.variant) % 101}"
            label = next(i for i, action in enumerate(choices) if action.key == target)
            groups.append({"case": case.id, "screen": obs.screen, "target_index": label,
                           "candidate_labels": [a.label for a in choices],
                           "vectors": [features(step, a) for a in choices]})
            browser.perform(obs, choices[label], step.value)
        end = browser.observe()
        if end.screen != goal.checkpoint or any(end.fields.get(k) != v for k, v in goal.expected.items()):
            raise RuntimeError(f"The expert demonstration failed its independent assertions in {case.id}.")
    return groups


def _prepared(groups):
    return [(torch.tensor(g["vectors"], dtype=torch.float32), g["target_index"]) for g in groups]


def _batch(groups):
    values = nn.utils.rnn.pad_sequence([row[0] for row in groups], batch_first=True)
    positions = torch.arange(values.shape[1])[None, :]
    lengths = torch.tensor([len(row[0]) for row in groups])[:, None]
    return values, positions >= lengths, torch.tensor([row[1] for row in groups])


def _measure(model, batch):
    values, mask, labels = batch
    predictions = model(values).masked_fill(mask, -1e6)
    loss = nn.functional.cross_entropy(predictions, labels)
    accuracy = (predictions.argmax(dim=1) == labels).float().mean().item()
    return loss, accuracy


def fit(train, validation, seed, epochs, learning_rate):
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    model = ActionRanker()
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)
    train_batch = _batch(_prepared(train))
    val_batch = _batch(_prepared(validation))
    best = None
    history = []
    for epoch in range(1, epochs + 1):
        model.train()
        optimizer.zero_grad(set_to_none=True)
        loss, accuracy = _measure(model, train_batch)
        loss.backward()
        optimizer.step()
        model.eval()
        with torch.no_grad():
            validation_loss, validation_accuracy = _measure(model, val_batch)
        point = {"epoch": epoch, "train_loss": loss.item(), "train_top1": accuracy,
                 "validation_loss": validation_loss.item(), "validation_top1": validation_accuracy}
        history.append(point)
        if best is None or point["validation_loss"] < best[0]:
            best = (point["validation_loss"], epoch, {k: v.clone() for k, v in model.state_dict().items()})
    return best, history


def write_json(path, contents):
    Path(path).write_text(json.dumps(contents, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                          encoding="utf-8")


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def train_model(browser, out, seed=42):
    train = demonstrations(browser, "train")
    validation = demonstrations(browser, "validation")
    for split in (train, validation):
        validate_decisions(split)
    write_json(out / "demonstrations.json", {"train": train, "validation": validation})
    experiments = []
    for rate in (0.001, 0.006, 0.02):
        best, history = fit(train, validation, seed, epochs=45, learning_rate=rate)
        experiments.append((best, rate, history))
    best, rate, _ = min(experiments, key=lambda e: e[0][0])
    model = out / "ranker.pt"
    torch.save({"feature_version": FEATURE_VERSION, "state": best[2]}, model)
    metadata = {
        "seed": seed, "feature_version": FEATURE_VERSION, "split_families": SPLITS,
        "train_decisions": len(train), "validation_decisions": len(validation),
        "train_candidate_rows": sum(len(g["candidate_labels"]) for g in train),
        "validation_candidate_rows": sum(len(g["candidate_labels"]) for g in validation),
        "train_screen_counts": dict(Counter(g["screen"] for g in train)),
        "validation_screen_counts": dict(Counter(g["screen"] for g in validation)),
        "selected_learning_rate": rate, "selected_epoch": best[1],
        "model_sha256": fingerprint(model),
        "demonstrations_sha256": fingerprint(out / "demonstrations.json"),
        "runs": [{"learning_rate": lr, "epochs": history} for _, lr, history in experiments],
    }
    write_json(out / "training.json", metadata)
    return metadata


RECORDED_SCRIPT = {
    "new create add order": "New order",
    "reference customer order": "Customer reference",
    "save keep draft": "Save draft",
    "reopen view open draft": "Reopen draft",
    "open view existing order": "Open existing order",
    "hold pause suspend order": "Place on hold",
    "reason note hold": "Hold reason",
    "confirm apply activate hold": "Confirm hold",
    "adjust edit change quantity": "Edit quantity",
    "quantity units count": "Quantity",
    "save apply update quantity": "Save quantity",
    "submit send place order": "Place order",
}


def _trial(browser, case, policy, model, budget):
    browser.load(case.path)
    goal = GOALS[case.workflow]
    if policy == "recorded":
        outcome = _walk_recorded(browser, goal, budget)
    else:
        scorer = {"rules": rule_scores, "neural": model.scores}[policy]
        outcome = run(browser, goal, scorer, budget)
    reproduced = None
    if outcome.outcome == "regression":
        browser.load(case.path)
        rerun = replay(browser, goal, outcome.trace)
        reproduced = bool(rerun and rerun.outcome == outcome.outcome and rerun.actual == outcome.actual)
    return {"scenario": asdict(case), "outcome": outcome.outcome, "actions": len(outcome.trace),
            "replayed": reproduced}


def _walk_recorded(browser, goal, budget):
    from .engine import Result, check_result, signature

    trace = []
    for _ in range(budget):
        obs = browser.observe()
        end = check_result(goal, obs, trace)
        if end:
            return end
        step = step_for(goal, obs)
        matched = [a for a in obs.actions if step and a.kind == step.kind and
                   a.label == RECORDED_SCRIPT.get(step.intent)]
        if len(matched) != 1:
            return Result("inconclusive", "Recorded visible label did not match.", goal.expected, {}, trace)
        action = matched[0]
        value = step.value if action.kind == "fill" else ""
        browser.perform(obs, action, value)
        trace.append({"ordinal": len(trace) + 1, "state": signature(obs),
                      "action": asdict(action), "input": value})
    end = check_result(goal, browser.observe(), trace)
    return end or Result("inconclusive", "Action budget exhausted.", goal.expected, {}, trace)


def _ratios(rows):
    bad = [r for r in rows if r["scenario"]["faulty"]]
    good = [r for r in rows if not r["scenario"]["faulty"]]
    detections = [r for r in bad if r["outcome"] == "regression"]
    reports = [r for r in rows if r["outcome"] == "regression"]
    return {
        "cases": len(rows), "faulty_cases": len(bad), "clean_cases": len(good),
        "regressions_detected": len(detections),
        "clean_false_reports": sum(r["outcome"] == "regression" for r in good),
        "clean_passes": sum(r["outcome"] == "pass" for r in good),
        "inconclusive": sum(r["outcome"] == "inconclusive" for r in rows),
        "replayed_reports": sum(r["replayed"] is True for r in reports),
        "reports": len(reports),
        "mean_actions_to_detection": mean(r["actions"] for r in detections) if detections else None,
    }


def evaluate(browser, model, variants=3, budgets=(4, 8)):
    held_out = cases("test", variants, True)
    metrics = {}
    for budget in budgets:
        metrics[str(budget)] = {}
        for policy in ("recorded", "rules", "neural"):
            rows = [_trial(browser, case, policy, model, budget) for case in held_out]
            metrics[str(budget)][policy] = {
                "overall": _ratios(rows),
                "by_workflow": {
                    name: _ratios([r for r in rows if r["scenario"]["workflow"] == name])
                    for name in GOALS
                },
                "trials": rows,
            }
    return {"held_out_families": SPLITS["test"], "variants_per_family": variants, "budgets": metrics}
