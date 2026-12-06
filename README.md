# FlowProbe AI

FlowProbe AI explores a defined business workflow, verifies the resulting application state, and produces evidence QA engineers can replay. The bundled target is Orchard Supply, an independently built order portal. All workflows, data, and planted regressions are fictional.

## Open the order website
Open this folder in VS Code. Choose **Orchard Supply - local website** under Run and Debug and press F5, or open the integrated terminal and run:

```powershell
python -m flowprobe.portal --open
```

Open http://127.0.0.1:8674/ for the order workspace. **Workflow review** displays the actual page alongside the recorded actions, expected values, and replay outcome. Choose **Planted regression** to see a failed assertion and a second run through the same browser controls. Browser review uses the bundled model and the same assertion engine as the command line. The order register in the main workspace persists within this browser. Review runs use isolated temporary records. To release the port, stop the terminal with Ctrl+C.

## Quick start on Windows

Use Python 3.12 and Node.js 20 or later. The tested environment used Python 3.12, Node.js 24, and CPU PyTorch. Run these commands from the project root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flowprobe run draft --regression --policy neural --model evidence/ranker.pt
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
```

Open the local URL printed by Streamlit. Choose a clean or faulty version, an action budget, and a policy. The dashboard reports pass, regression, or inconclusive and shows the actions and assertions behind the outcome. The simulator runs the same JavaScript fixture logic as the demo portal and records a structured checkpoint. A Chromium run also writes a browser screenshot.

Use Chrome or Microsoft Edge with the optional Chromium backend. Set `FLOWPROBE_CHROME` to the absolute executable path if autodetection finds a different browser. Run the smoke test before relying on browser-mode results.

```powershell
.\.venv\Scripts\python.exe -m flowprobe run draft --regression --backend chromium
$env:FLOWPROBE_TEST_CHROMIUM = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The Chromium smoke test exercises a planted regression and checks the saved PNG checkpoint.

## Reproduce the experiment

```powershell
.\.venv\Scripts\python.exe -m flowprobe train --out artifacts/retraining
.\.venv\Scripts\python.exe -m flowprobe evaluate --model artifacts/retraining/ranker.pt
.\.venv\Scripts\python.exe -m flowprobe replay evidence/example-regression/report.json
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Training reconstructs the raw demonstrations and records the decision features, split identifiers, learning curves, and hashes. The experiment selects a checkpoint using validation loss before evaluating it against the held-out layouts. The generated benchmark JSON includes individual trial outcomes, grouped metrics, replay counts, and the model hash.

| Action budget | Recorded visible labels | Rules | Neural ranker |
|---|---:|---:|---:|
| 4 | 0 / 24 | 24 / 24 | 22 / 24 |
| 8 | 0 / 24 | 24 / 24 | 24 / 24 |

Results are regression detections on the **simulator backend**. Each policy also ran against 24 matched clean cases per budget. The experiment recorded no false defect reports on those cases. The recorded-label baseline returned inconclusive on all held-out cases. Every reported regression was replayed successfully. The rules matched or outperformed the neural ranker on this benchmark. See [the experimental notes](docs/CAPSTONE.md) for the setup and limits.

## Data preparation and exploratory analysis

Regenerate the quality profile and training figure with `python -m flowprobe.data_analysis --out artifacts/data-analysis`. Choose a fresh output folder for each run. The command uses the same expert demonstrations and feature extraction as training. It reports candidate counts, screen frequencies, expert versus alternative feature means, and pairwise correlations for the seven interpretable features. Constant features have undefined correlations, recorded as JSON null. Held-out layouts are reserved for evaluation.

Each decision contains one correct control among the currently eligible actions. Feature extraction case-folds text, tokenizes labels, filters stop words and normalizes a fixed alias vocabulary. Training validates label/vector alignment, expert indices, vector width and finite values before fitting. Repeated paths across controlled variants are retained. The trials measure transfer across layouts of this fictional application.

The [training figure](evidence/data-analysis/training-decisions.png) and [numeric profile](evidence/data-analysis/profile.json) are included. Of 280 training decisions, 60 had a single eligible control. Expert choices averaged 1.54 normalized tokens in common with the intent, versus 0.03 for the alternatives. This strong lexical signal helps explain why hand-written rules are competitive on this fixture. The alias vocabulary is hand-authored and shared by both adaptive policies. Holding out layout families tests transfer within this fixture; it does not establish transfer to independently authored websites.

## Repository map

| Path | Responsibility |
|---|---|
| `dashboard.py`, `.streamlit/config.toml` | Local dashboard and loopback server settings |
| `flowprobe/__main__.py` | Commands for training, evaluation, runs, and report replay |
| `flowprobe/domain.py`, `flowprobe/engine.py` | Typed observations, approved steps, action selection, assertions, and replay |
| `flowprobe/scenarios.py` | Workflow goals, expert route labels, and data splits |
| `flowprobe/policies.py` | Feature schema, rules baseline, neural ranker, and checkpoint loading |
| `flowprobe/benchmark.py` | Demonstration generation, dataset profiling, training, model selection, and held-out evaluation |
| `flowprobe/browser.py`, `flowprobe/fixture.py` | Isolated Chromium runner and restricted demo HTTP server |
| `flowprobe/simulator.py`, `flowprobe/fixture_engine.cjs` | Local simulator adapter and Node worker |
| `flowprobe/static/` | Demo portal and shared workflow logic |
| `flowprobe/service.py` | Backend selection, one-run orchestration, and evidence persistence |
| `tests/test_flowprobe.py` | Unit and integration checks, plus an opt-in Chromium smoke test |
| `evidence/ranker.pt`, `evidence/training.json` | Verified sample weights and training logs |
| `evidence/benchmark.json`, `evidence/example-regression/` | Held-out result rows and an example replayable simulator report |
| `docs/ARCHITECTURE.md`, `docs/CAPSTONE.md` | Engineering boundaries, integration design, and experimental notes |
| `flowprobe/data_analysis.py` | Dataset validation, exploratory statistics and plots. Tests are in `tests/test_data_analysis.py`. |
| `flowprobe/targets.py`, `flowprobe/catalog.py`, `flowprobe/history_ui.py` | Target lifecycle, SQLite evidence storage and triage interface |
| `flowprobe/portal.py`, `.vscode/launch.json` | Visible-review scoring service and launch profiles |
| `flowprobe/stability.py`, `evidence/stability.json` | Three-seed sensitivity study and results |
| `tests/test_catalog.py`, `tests/test_portal.py` | Persistence, recovery and visible-review contract tests |
| `docs/TESTING-PLATFORM.html` | System and verification report |
| `requirements.txt`, `.gitignore`, `flowprobe/__init__.py` | Dependencies, local output exclusions and package entry |
 
Source changes and generated artifacts are independent of any Git repository. Review the code and licensing choices before publishing.

## Buyer workspace

Order management shows the order register and counts for all orders, drafts, and holds. Select a count to filter the register, or search by order number, buyer reference, or status. Open an order by its number. Catalog & pricing supports searches by SKU, product name, and category. Account stores receiving instructions for the fictional Northline Markets account in the current browser. Workflow review runs use isolated records.

## Testing operations

Launch **FlowProbe - testing workspace** in VS Code or run `python -m streamlit run dashboard.py` from the project root. Open Run history to inspect stored evidence and record a regression review. Use `python -m flowprobe.catalog sync` to recover completed run folders and `python -m flowprobe.catalog verify` to check the database and report digests. The [system and verification report](docs/TESTING-PLATFORM.html) includes database backup and recovery commands, architecture, results, and staging integration guidance.

## Course context

This project is part of the University of San Diego AAI-590 capstone. See the experimental notes in `docs/CAPSTONE.md` and the measured results in `evidence/`.
