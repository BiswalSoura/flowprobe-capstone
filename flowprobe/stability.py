"""Measure action ranking across independent training initializations."""
import argparse
from pathlib import Path
import statistics

from .benchmark import demonstrations, evaluate, fit, write_json
from .policies import ActionRanker
from .service import local_browser


def study():
    results = []
    with local_browser() as target:
        train = demonstrations(target, "train")
        validation = demonstrations(target, "validation")
        for seed in (7, 42, 89):
            best, history = fit(train, validation, seed, epochs=45, learning_rate=0.02)
            model = ActionRanker()
            model.load_state_dict(best[2])
            model.eval()
            benchmark = evaluate(target, model)
            results.append({
                "seed": seed, "validation_loss": best[0], "epoch": best[1],
                "validation_top1": history[best[1]-1]["validation_top1"],
                "held_out": {budget: policies["neural"]["overall"]
                             for budget, policies in benchmark["budgets"].items()},
            })
    return {"backend":"simulator", "learning_rate":0.02, "training_decisions":len(train),
            "validation_decisions":len(validation), "seeds":results,
            "mean_detection_rate":{budget:statistics.mean(
                r["held_out"][budget]["regressions_detected"]/r["held_out"][budget]["faulty_cases"]
                for r in results) for budget in ("4","8")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("artifacts/stability.json"))
    args = parser.parse_args()
    result = study()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.out, result)
    print(args.out)
