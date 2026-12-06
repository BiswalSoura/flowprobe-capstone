from collections import Counter
import hashlib
import re

import torch
from torch import nn


FEATURE_VERSION = 1
HASH_SIZE = 64
FEATURES = 7 + HASH_SIZE
ALIASES = {
    "start": "create", "prepare": "create", "inspect": "view", "review": "view",
    "retrieve": "open", "resume": "open", "store": "save", "po": "reference",
    "modify": "change", "amend": "change", "item": "quantity", "count": "quantity",
    "units": "quantity", "unit": "quantity", "record": "save", "suspension": "hold",
    "pause": "hold", "paused": "hold", "suspend": "hold", "dispatch": "submit",
    "send": "submit", "submit": "submit", "place": "submit", "reference": "reference",
}
STOPWORDS = {"a", "an", "for", "the", "as", "is", "this", "with", "of", "to", "order"}


def _words(value, normalize=False):
    return {
        ALIASES.get(word, word) if normalize else word
        for word in re.findall(r"[a-z]+", value.casefold()) if word not in STOPWORDS
    }


def features(step, action):
    intent = _words(step.intent)
    label = _words(action.label)
    normalized_intent = _words(step.intent, normalize=True)
    normalized_label = _words(action.label, normalize=True)
    direct = len(intent & label)
    normalized = len(normalized_intent & normalized_label)
    vector = [
        float(direct), float(normalized), float(action.area.casefold() == "order actions"),
        float(action.kind == step.kind), float(len(label)), float(bool(action.value)),
        normalized / max(len(normalized_label), 1),
    ] + [0.0] * HASH_SIZE
    pairs = Counter(f"{a}|{b}" for a in sorted(normalized_intent) for b in sorted(normalized_label))
    for pair, count in pairs.items():
        digest = hashlib.blake2s(pair.encode("utf-8"), digest_size=2).digest()
        vector[7 + int.from_bytes(digest, "big") % HASH_SIZE] += count
    return vector


def rule_scores(step, choices):
    scores = []
    for action in choices:
        direct, normalized, primary, kind, _, _, precision = features(step, action)[:7]
        scores.append(2 * direct + 2 * normalized + 2 * primary + 4 * kind + precision)
    return scores


class ActionRanker(nn.Module):
    def __init__(self):
        super().__init__()
        self.network = nn.Sequential(nn.Linear(FEATURES, 32), nn.ReLU(), nn.Linear(32, 1))

    def forward(self, inputs):
        return self.network(inputs).squeeze(-1)

    def scores(self, step, choices):
        with torch.inference_mode():
            return self(torch.tensor([features(step, c) for c in choices], dtype=torch.float32)).tolist()


def load_ranker(path):
    payload = torch.load(path, map_location="cpu", weights_only=True)
    if payload["feature_version"] != FEATURE_VERSION:
        raise ValueError("The checkpoint and feature schema are incompatible.")
    model = ActionRanker()
    model.load_state_dict(payload["state"])
    model.eval()
    return model
