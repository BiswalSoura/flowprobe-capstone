"""Read-only evidence inspection and version-checked human triage."""
import json
import sqlite3

import streamlit as st

from .catalog import STATUSES
from .scenarios import GOALS


def show_history(store):
    st.header("Run history")
    st.caption("Completed runs and imported evidence from this workstation.")
    filters = st.columns(2)
    workflow = filters[0].selectbox("Filter by workflow", ["All", *GOALS])
    outcome = filters[1].selectbox("Filter by outcome", ["All", "pass", "regression", "inconclusive"])
    page_key = (workflow, outcome)
    if st.session_state.get("history_filters") != page_key:
        st.session_state.history_filters = page_key
        st.session_state.history_before = []
    boundaries = st.session_state.history_before
    rows = store.history(None if workflow == "All" else workflow, None if outcome == "All" else outcome,
                         boundaries[-1] if boundaries else None)
    if boundaries and st.button("Newer records"):
        boundaries.pop()
        st.rerun()
    if not rows:
        st.info("No matching runs.")
        return
    st.dataframe([{"Record": r["id"], "Workflow": r["workflow"], "Outcome": r["outcome"],
                   "Triage": r["status"] if r["outcome"] == "regression" else "—",
                   "Policy": r["policy"], "Backend": r["backend"], "Captured (UTC)": r["captured"]} for r in rows],
                 hide_index=True, use_container_width=True)
    if len(rows) == 50 and st.button("Older records"):
        boundaries.append(rows[-1]["id"])
        st.rerun()
    lookup = {r["id"]: r for r in rows}
    key = st.selectbox("Inspect record", list(lookup),
                       format_func=lambda i: f"#{i} · {lookup[i]['workflow']} · {lookup[i]['outcome']}")
    payload = store.evidence(key)
    report = json.loads(payload)
    st.subheader("Checkpoint evidence")
    st.text(report["detail"])
    st.caption(f"Source: {lookup[key]['source']} · {len(report['trace'])} of {report['budget']} actions · "
               f"Replay: { {True: 'reproduced', False: 'diverged', None: 'not performed'}[report['reproduced']] }")
    st.table([{"Field": k, "Expected": v, "Observed": report["actual"].get(k, "—")}
              for k, v in report["expected"].items()])
    with st.expander("Recorded decisions and ranking scores"):
        st.json(report["trace"])
    st.download_button("Download stored evidence", payload, file_name=f"flowprobe-{key}.json",
                       mime="application/json")
    if report["outcome"] != "regression":
        return
    st.subheader("Triage history")
    reviews = store.reviews(key)
    if reviews:
        st.table(reviews)
    else:
        st.caption("Open for review.")
    revision = len(reviews)
    with st.form(f"triage-{key}-{revision}"):
        state = st.selectbox("Review status", STATUSES,
                             index=STATUSES.index(reviews[-1]["status"]) if reviews else 0)
        note = st.text_area("Review note", max_chars=500)
        submitted = st.form_submit_button("Record review")
    if submitted:
        try:
            store.review(key, revision, state, note)
        except (ValueError, sqlite3.Error) as error:
            st.error(str(error))
        else:
            st.rerun()
