# Architecture and integration

## Execution flow

A workflow goal defines screen-level action intents, approved values, and the final business assertions. The adapter returns a typed observation. The engine enumerates eligible actions, ranks them, executes one action, and observes the new state. A visited-state and attempted-action ledger stops repeated selections on the same observation. A hard action budget ends each run.

The policy selects actions. The independent checkpoint evaluator compares visible values against the workflow goal. A failed assertion at the intended checkpoint is a regression. An exhausted budget, missing route, or lack of eligible actions yields an inconclusive outcome. The distinction keeps navigation failures separate from verified business discrepancies. Infrastructure exceptions fail the run and surface as errors.

Replay starts from a fresh instance of the same scenario. The runner requires an identical observation fingerprint before every action, checks that each action is present, and reconstructs approved input values from the workflow goal. A failure is reproduced only if the terminal outcome and observed values also match.

## Local security boundaries

| Boundary | Implementation |
|---|---|
| Target | The CLI and dashboard accept only built-in fixture cases. There is no arbitrary URL entry point. |
| Dashboard and fixture server | Loopback bindings. The Streamlit configuration enables CORS and XSRF protection. The fixture serves fixed assets with a restrictive Content Security Policy and validates the host header. |
| Chromium | A fresh temporary browser profile is used. The existing Chrome session and user folders are outside this adapter. The debugger endpoint is ephemeral and loopback-only. Request interception admits only GET requests to approved fixture assets at the expected origin. |
| Actions | Only visible, enumerated click and text-fill operations are supported. Each operation checks the current observation again and uses serialized values. Page text never becomes executable code or instructions to change policy. |
| Results | Each completed run writes its report and checkpoint into a unique directory. Simulator evidence consists of structured observations. Chromium mode can attach a PNG. The bundled data contains fictional values. |
| Models | Checkpoints are loaded on CPU with `weights_only=True`. The feature schema is versioned and report evidence records the model hash. Load artifacts from trusted sources. |

The Chromium path assumes a trusted local workstation. Its loopback debugging endpoint and the local dashboard are development interfaces. Service authentication, tenant isolation, evidence redaction, secret rotation, and production deployment controls are outside the verified demo.

## WebPortal adoption

The transferable boundary is the `BrowserAdapter` protocol and the engine's goal and assertion types. The bundled Chromium adapter is intentionally coupled to Orchard Supply's observation contract. A WebPortal integration would add a separate adapter and a separate set of workflow specifications. It would neither import fixture identifiers nor assume demo-trained weights generalize directly.

| Integration step | Evidence to verify |
|---|---|
| Add a WebPortal adapter in an authorized staging environment | Map accessible labels, roles, nearby headings, stable identifiers, and container context into typed observations. Validate target origin and element identity. |
| Author a workflow catalog from approved specifications and existing QA scenarios | Keep business preconditions, test fixture setup, expected checkpoints, actions, and cleanup explicit. Begin with one isolated workflow. |
| Add deployment controls | Use dedicated staging test accounts, approved test data, audit logging, evidence redaction, and per-run authorization. Handle business side effects with explicit permissions and cleanup. |
| Run policy comparisons on approved traces | Measure wrong-action rate, workflow completion, replay fidelity, and action cost on representative staging layouts before enabling independent runs. |
| Add operational reporting | Publish reports to an approved destination after triage. Add access control, retention limits, and human review for cases with side effects. |

No WebPortal adapter, access credentials, project data, or measured WebPortal results are included in this build.
