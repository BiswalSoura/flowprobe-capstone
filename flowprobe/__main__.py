import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .benchmark import evaluate, fingerprint, train_model, write_json
from .engine import replay
from .policies import load_ranker
from .scenarios import Case, GOALS, SPLITS
from .service import local_browser, run_case


def main():
    parser = argparse.ArgumentParser(description="Evaluate functional workflow regressions on a local demo portal.")
    commands = parser.add_subparsers(dest="command", required=True)
    train = commands.add_parser("train")
    train.add_argument("--out", type=Path, default=Path("artifacts/training"))
    train.add_argument("--seed", type=int, default=42)
    trained_model = Path("artifacts/training/ranker.pt")
    default_model = trained_model if trained_model.is_file() else Path(__file__).resolve().parents[1] / "evidence/ranker.pt"
    evaluation = commands.add_parser("evaluate")
    evaluation.add_argument("--model", type=Path, default=default_model)
    evaluation.add_argument("--out", type=Path, default=Path("artifacts/benchmark.json"))
    demo = commands.add_parser("run")
    demo.add_argument("workflow", choices=GOALS)
    demo.add_argument("--regression", action="store_true")
    demo.add_argument("--family", type=int, choices=sum(SPLITS.values(), ()), default=5)
    demo.add_argument("--variant", type=int, choices=range(5), default=0)
    demo.add_argument("--budget", type=int, choices=range(1, 21), default=8)
    demo.add_argument("--policy", choices=("rules", "neural"), default="rules")
    demo.add_argument("--model", type=Path, default=default_model)
    demo.add_argument("--out", type=Path, default=Path("artifacts/runs"))
    reproduction = commands.add_parser("replay")
    reproduction.add_argument("report", type=Path)
    for command in (train, evaluation, demo, reproduction):
        command.add_argument("--backend", choices=("simulator", "chromium"),
                             default=None if command is reproduction else "simulator")
    args = parser.parse_args()
    if args.command == "run":
        case = Case(args.workflow, args.family, args.variant, args.regression)
        result, folder = run_case(case, args.policy, args.budget, args.model, args.out, args.backend)
        print(f"{result['outcome'].upper()}: {result['detail']} Evidence: {folder}")
        return
    if args.command == "replay":
        if args.report.stat().st_size > 2_000_000:
            parser.error("Report is larger than the replay input limit.")
        report = json.loads(args.report.read_text(encoding="utf-8"))
        case = Case(**report["scenario"])
        if (report.get("schema_version") != 1 or len(report["trace"]) > 100 or
                case.workflow not in GOALS or case.family not in sum(SPLITS.values(), ())
                or not 0 <= case.variant <= 4 or type(case.faulty) is not bool):
            parser.error("Report does not describe a valid fixture replay.")
        backend = args.backend or report["backend"]
        if backend == "visible-browser":
            backend = "simulator"
        with local_browser(backend) as browser:
            browser.load(case.path)
            outcome = replay(browser, GOALS[case.workflow], report["trace"])
        if not outcome or outcome.outcome != report["outcome"] or outcome.actual != report["actual"]:
            raise SystemExit("Replay did not reproduce the recorded terminal outcome.")
        print(f"Reproduced {outcome.outcome}: {outcome.detail}")
        return
    with local_browser(args.backend) as browser:
        if args.command == "train":
            if args.out.exists():
                parser.error("Training destination already exists. Pass a new --out path.")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=args.out.parent) as staging:
                candidate = Path(staging) / "training"
                candidate.mkdir()
                result = train_model(browser, candidate, args.seed)
                candidate.rename(args.out)
            print(f"Trained on {result['train_decisions']} decisions. Checkpoint: {args.out / 'ranker.pt'}")
            return
        result = evaluate(browser, load_ranker(args.model))
    result["model_sha256"] = fingerprint(args.model)
    result["backend"] = args.backend
    args.out.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.out, result)
    print(f"Held-out benchmark written to {args.out}")


if __name__ == "__main__":
    main()
