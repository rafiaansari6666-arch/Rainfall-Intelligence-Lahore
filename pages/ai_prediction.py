"""AI Rainfall Prediction page — scheduled for Stage 5."""

import streamlit as st


def render() -> None:
    st.markdown(
        """
        <div class="ri-page-header">
            <div class="ri-hero-badge">Stage 5 &bull; Machine Learning</div>
            <h1>AI Rainfall Prediction</h1>
            <p>Chronological time-series forecasting using Baseline, Random Forest Regression, and Gradient Boosting Regression.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    meta = st.session_state.get("dataset_meta")
    if not meta:
        st.warning("No dataset uploaded yet. Go to **Upload Rainfall Data** to load your Excel or CSV file.")
        if st.button("Upload Rainfall Data", type="primary"):
            st.session_state["nav_page"] = "Upload Rainfall Data"
            st.rerun()
        return

    st.info(
        f"Active dataset ready: **{meta['filename']}** "
        f"({meta['temporal_resolution']} resolution, {meta['year_count']} year(s)). "
        "Machine-learning forecasting with strict chronological train/test splits and "
        "small-sample reliability checks will be implemented in **Stage 5**."
    )
    if meta["temporal_resolution"] == "Annual" and meta["year_count"] <= 15:
        st.warning(
            f"Note: Your dataset currently contains only **{meta['year_count']} annual observations**. "
            "Stage 5 will explicitly warn about reliability limits for complex ML models on small annual series."
        )
