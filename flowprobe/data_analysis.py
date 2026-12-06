"""Quality checks and descriptive analysis for the synthetic ranking decisions."""
import argparse
from collections import Counter
from math import isfinite
from pathlib import Path
from statistics import correlation, mean
from tempfile import TemporaryDirectory

from .policies import FEATURES

FEATURE_NAMES = ("Exact token overlap", "Normalized token overlap", "Order action section",
                 "Matching action type", "Label token count", "Existing field value",
                 "Normalized label coverage")


def validate_decisions(groups):
    """Reject malformed expert decisions. Repeated paths across variants are intentional."""
    if not groups:
        raise ValueError("Empty demonstration split.")
    for group in groups:
        labels, vectors, target = group["candidate_labels"], group["vectors"], group["target_index"]
        if (not labels or len(labels) != len(vectors) or type(target) is not int
                or not 0 <= target < len(labels) or not all(label.strip() for label in labels)):
            raise ValueError(f"Invalid candidates or expert index in {group['case']}.")
        for vector in vectors:
            if len(vector) != FEATURES or not all(isfinite(value) for value in vector):
                raise ValueError(f"Invalid feature vector in {group['case']}.")


def summarize(groups):
    validate_decisions(groups)
    sizes = Counter(len(group["vectors"]) for group in groups)
    selected, other = [], []
    for group in groups:
        for index, vector in enumerate(group["vectors"]):
            (selected if index == group["target_index"] else other).append(vector)
    rows = selected + other
    columns = [[row[i] for row in rows] for i in range(len(FEATURE_NAMES))]
    # A constant feature has undefined correlation. Keep this distinct from zero.
    pairs = {}
    for i, left in enumerate(columns):
        for j in range(i):
            variable = len(set(left)) > 1 and len(set(columns[j])) > 1
            pairs[f"{FEATURE_NAMES[i]} / {FEATURE_NAMES[j]}"] = correlation(left, columns[j]) if variable else None
    return {
        "decisions": len(groups), "candidates": len(rows), "candidates_per_decision": dict(sorted(sizes.items())),
        "screen_counts": dict(sorted(Counter(g["screen"] for g in groups).items())),
        "expert_mean": {name: mean(row[i] for row in selected) for i, name in enumerate(FEATURE_NAMES)},
        "other_mean": {name: mean(row[i] for row in other) if other else None for i, name in enumerate(FEATURE_NAMES)},
        "feature_correlations": pairs,
    }


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from .benchmark import demonstrations, write_json
    from .targets import local_browser

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("artifacts/data-analysis"))
    destination = parser.parse_args().out
    if destination.exists():
        parser.error("Choose a new output directory.")
    with local_browser() as browser:
        profiles = {split: summarize(demonstrations(browser, split)) for split in ("train", "validation")}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as staging:
        folder = Path(staging) / "analysis"
        folder.mkdir()
        write_json(folder / "profile.json", profiles)
        train = profiles["train"]
        sizes = train["candidates_per_decision"]
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), layout="constrained")
        axes[0].bar(list(sizes), list(sizes.values()), color="#235644")
        axes[0].set(title="Controls available per decision", xlabel="Eligible controls",
                    ylabel="Training decisions", xticks=list(sizes))
        names = FEATURE_NAMES[:2]
        for offset, key, label in [(-0.19, "expert_mean", "Expert choice"), (0.19, "other_mean", "Other controls")]:
            axes[1].bar([i + offset for i in range(2)], [train[key][n] for n in names], 0.38, label=label)
        axes[1].set(title="Label agreement with workflow intent", ylabel="Mean shared tokens",
                    xticks=[0, 1], xticklabels=["Exact overlap", "Normalized overlap"])
        axes[1].legend()
        fig.savefig(folder / "training-decisions.png", dpi=160)
        plt.close(fig)
        folder.rename(destination)
    print(f"Analysis written to {destination}")


if __name__ == "__main__":
    main()
