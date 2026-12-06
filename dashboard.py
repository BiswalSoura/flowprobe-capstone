from pathlib import Path

import streamlit as st

from flowprobe.catalog import Catalog, DEFAULT_RUNS
from flowprobe.history_ui import show_history
from flowprobe.scenarios import Case, GOALS
from flowprobe.service import run_case


ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "evidence/ranker.pt"
if (ROOT / "artifacts/training/ranker.pt").is_file():
    MODEL = ROOT / "artifacts/training/ranker.pt"


st.set_page_config(page_title="FlowProbe AI", layout="wide")
st.title("FlowProbe AI")
st.caption("Business workflow regression testing · Orchard Supply demo portal")

view = st.sidebar.radio("Testing workspace", ("Test runner", "Run history"))
if view == "Run history":
    show_history(Catalog(DEFAULT_RUNS))
    st.stop()

with st.sidebar.form("configuration"):
    st.header("Run configuration")
    workflow = st.selectbox("Workflow", tuple(GOALS), format_func=lambda name: GOALS[name].title)
    policy = st.selectbox("Exploration policy", ("neural", "rules") if MODEL.is_file() else ("rules",))
    family = st.selectbox("Layout family", (5, 6, 0, 1, 2, 3, 4))
    variant = st.slider("Layout variant", 0, 4, 0)
    budget = st.slider("Action budget", 1, 20, 8)
    regression = st.checkbox("Use version with a planted regression")
    backend = st.selectbox("Execution backend", ("simulator", "chromium"))
    submitted = st.form_submit_button("Run workflow", type="primary", use_container_width=True)

if submitted:
    st.session_state.pop("last_run", None)
    try:
        with st.spinner("Exploring the workflow and checking the outcome…"):
            st.session_state.last_run = run_case(Case(workflow, family, variant, regression),
                                                 policy, budget, MODEL, ROOT / "artifacts/runs", backend)
    except (RuntimeError, OSError, ValueError, TimeoutError) as error:
        st.error(str(error))

previous = st.session_state.get("last_run")
if previous is None:
    st.info("Choose a workflow and run it to inspect its checkpoint assertions and action history.")
    st.stop()

report, directory = previous
st.subheader(report["goal"])
outcome_labels = {"pass": "Passed", "regression": "Regression found", "inconclusive": "Inconclusive"}
outcome = outcome_labels[report["outcome"]]
{"pass": st.success, "regression": st.error, "inconclusive": st.warning}[report["outcome"]](
    f"{outcome}. {report['detail']}"
)
metrics = st.columns(3)
metrics[0].metric("Actions used", f"{len(report['trace'])} / {report['budget']}")
metrics[1].metric("Policy", report["policy"].title())
metrics[2].metric("Replay", {True: "Reproduced", False: "Diverged", None: "—"}[report["reproduced"]])
st.caption(f"{report['case_id']} · {report['backend']}")
st.subheader("Checkpoint assertions")
st.table([{"Field": key, "Expected": value, "Observed": report["actual"].get(key, "—")}
          for key, value in report["expected"].items()])
st.subheader("Action history")
for event in report["trace"]:
    with st.expander(f"{event['ordinal']}. {event['action']['label']}"):
        st.write(event["intent"])
        st.table(event["ranking"])
if (directory / "checkpoint.png").is_file():
    st.image(str(directory / "checkpoint.png"), caption="Browser checkpoint")
st.download_button("Download JSON evidence", (directory / "report.json").read_bytes(),
                   file_name="flowprobe-report.json", mime="application/json")
