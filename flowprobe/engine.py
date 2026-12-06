from collections import defaultdict
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from typing import Literal

Outcome = Literal["pass", "regression", "inconclusive"]


@dataclass
class Result:
    outcome: Outcome
    detail: str
    expected: dict[str, str]
    actual: dict[str, str]
    trace: list[dict]


def step_for(goal, observation):
    filled = any(action.value and action.kind == "fill" for action in observation.actions)
    state = observation.screen + ("#filled" if filled else "")
    return goal.steps.get(state)


def signature(observation):
    state = json.dumps(asdict(observation), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


def check_result(goal, observation, trace):
    if observation.screen != goal.checkpoint:
        return None
    missing = sorted(set(goal.expected) - set(observation.fields))
    actual = {field: observation.fields[field] for field in goal.expected if field in observation.fields}
    if missing:
        return Result("regression", f"Checkpoint is missing required fields: {', '.join(missing)}.",
                      goal.expected, actual, trace)
    unequal = [field for field in goal.expected if goal.expected[field] != actual[field]]
    if unequal:
        return Result("regression", f"Unexpected values: {', '.join(unequal)}.",
                      goal.expected, actual, trace)
    return Result("pass", "All checkpoint assertions passed.", goal.expected, actual, trace)


def run(browser, goal, score, budget):
    if not 1 <= budget <= 100:
        raise ValueError("Action budget must be between 1 and 100.")
    trace = []
    attempted = defaultdict(set)
    for _ in range(budget):
        observation = browser.observe()
        terminal = check_result(goal, observation, trace)
        if terminal:
            return terminal
        fingerprint = signature(observation)
        step = step_for(goal, observation)
        # Recover from an off-workflow view by returning through the visible navigation control.
        if step is None:
            choices = [a for a in observation.actions
                       if a.kind == "click" and a.area == "Page navigation"
                       and a.key not in attempted[fingerprint]]
        else:
            choices = [a for a in observation.actions if a.kind == step.kind
                       and a.key not in attempted[fingerprint]]
        if not choices:
            return Result("inconclusive", "No untried eligible action remained.", goal.expected, {}, trace)
        scores = score(step, choices) if step else [0.0] * len(choices)
        if len(scores) != len(choices) or not all(math.isfinite(s) for s in scores):
            raise ValueError("Action policy returned invalid scores.")
        ranked = sorted(zip(choices, scores), key=lambda entry: -entry[1])
        action = ranked[0][0]
        attempted[fingerprint].add(action.key)
        value = step.value if action.kind == "fill" else ""
        browser.perform(observation, action, value)
        trace.append({
            "ordinal": len(trace) + 1, "screen": observation.screen, "state": fingerprint,
            "intent": step.intent if step else "return through visible navigation",
            "action": asdict(action), "input": value,
            "ranking": [{"label": option.label, "score": round(raw, 5)} for option, raw in ranked],
        })
    terminal = check_result(goal, browser.observe(), trace)
    return terminal or Result("inconclusive", "Action budget exhausted.", goal.expected, {}, trace)


def replay(browser, goal, trace):
    for row in trace:
        observation = browser.observe()
        if signature(observation) != row["state"]:
            raise ValueError(f"Replay diverged before action {row['ordinal']}.")
        action = next((item for item in observation.actions if asdict(item) == row["action"]), None)
        if action is None:
            raise ValueError(f"Replay action {row['ordinal']} no longer exists.")
        step = step_for(goal, observation)
        expected_value = step.value if step and action.kind == "fill" else ""
        if row["input"] != expected_value:
            raise ValueError("Recorded input differs from the approved goal input.")
        browser.perform(observation, action, expected_value)
    return check_result(goal, browser.observe(), trace)
