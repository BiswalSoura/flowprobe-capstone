# Capstone experimental notes

## Research question

With the same action budget, can learned action ranking improve functional regression discovery over a hand-written policy? The use case is a QA engineer exploring a known web workflow whose labels and control order vary across layouts. The primary unit is a scenario run, and the primary measure is planted regression discovery under a fixed action budget.

## Dataset

Orchard Supply has four workflows covering draft persistence, hold reason persistence, quantity and total calculation, and required-field validation. Seven layout families vary labels, control order, and help controls. Four families supply training data, one supplies validation data, and two are held out for testing. Each training and validation case is a clean workflow and supplies the action selected by an independently recorded expert route. The training command enumerates valid controls directly from the fixture, validates the expert terminal outcome, and excludes internal control identifiers and planted-defect flags from model features.

The collected dataset has **280 training decisions and 70 validation decisions**. These yield **1,020 training and 255 validation candidate rows**. Decisions with a single eligible action are included and contribute no ranking signal. The data contains repeated paths across variants, so run counts should not be interpreted as independent samples. Training metadata records screen counts and regenerates feature rows for further exploratory analysis.

## Methods

A randomly initialized MLP scores each candidate using lexical overlap, hand-authored word normalization, control context, action type, text length, fill state, and hashed token-pair features. The model has a 32-unit ReLU hidden layer. A masked per-decision softmax cross-entropy loss trains prediction of the expert action. Training compares three AdamW learning rates over 45 epochs, with seed 42. The selected configuration used a learning rate of 0.02 and epoch 45, based on validation loss. Its final recorded training loss was approximately 0.000006 and validation loss approximately 0.000014. Very low validation loss is consistent with a small structured fixture and should be interpreted in that context.

Comparison policies are a recorded exact-label route from the reference layout and a rules policy that uses the same action filters and lexical signals. The neural and rule policies share the runner and assertions. The recorded route is a narrow reference for a brittle visible-label test. A production Playwright suite with stable selectors would be a stronger additional comparator.

## Results and conclusion

The held-out set contains 24 faulty and 24 clean runs per policy and budget. At four actions, rules found 24 faulty scenarios and the neural ranker found 22. The two missed cases were draft-persistence regressions, with two matched clean scenarios also ending inconclusively. At eight actions, both adaptive policies found all 24 faulty cases and passed all 24 clean cases. The rules averaged 3.50 actions per detection at the higher budget and the neural policy averaged 3.58. All reported regressions replayed. The exact-label route was inconclusive in both test layouts.

The experiment did not support the hypothesis that learned ranking improves discovery over the rules matcher on this benchmark. The most relevant trade-off was wasted actions under a tight budget. Further work should test independently authored applications, navigation changes beyond label and layout shifts, and a stable-selector baseline. All measurements here used the shared fixture simulator. Browser acceptance results are documented below. Cross-site and production performance remain unmeasured.

## Course milestone mapping

| Module | Evidence for this project |
|---|---|
| 1 | QA workflow problem, target user, research question, and independent dataset source |
| 2 | Scope, owners, planned review and recording time in the standalone project plan |
| 3 | Data source, split manifest, feature descriptions, dataset counts, and the training command that regenerates raw decisions |
| 4 | Literature review to complete with verified sources on model-based GUI testing, action ranking, and reproducible regression evidence |
| 5 | Network architecture, randomly initialized training, objective, optimization settings, and training logs |
| 6 | Held-out comparisons, replay evidence, error analysis, and limitations |
| 7 | Repository, evidence, and dashboard to support the final report and recording |

These engineering notes summarize the experiments and supporting evidence for the capstone report.

## December 2026 local verification

A separate seed-42 training run regenerated the packaged checkpoint byte for byte. The independent simulator rerun on held-out families 5 and 6 matched the original benchmark. The benchmark in the Results section measures the simulator. A separate desktop Chrome check used the released neural policy on family 5, variant 0. At eight actions, each of the four clean workflows passed and each of the four planted regressions reproduced. At one action, the quantity workflow ended inconclusively before reaching the assertion. These nine selected browser cases verify the visible review path on the synthetic application. They do not estimate detection performance across applications.

Primary project records are in `artifacts/desktop-verification-20261201/`. The benchmark JSON identifies the checkpoint and contains the policy comparisons. Each browser report records the selected actions, eligible rankings, inputs, assertion values, and replay outcome. The enterprise-portal subfolder contains reports from the expanded buyer workspace.
