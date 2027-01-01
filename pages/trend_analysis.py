"""Rainfall Trend Analysis page — scheduled for Stage 3."""

import streamlit as st


def render() -> None:
    st.markdown(
        """
        <div class="ri-page-header">
            <div class="ri-hero-badge">Stage 3 &bull; Statistical Significance</div>
            <h1>Rainfall Trend Analysis</h1>
            <p>Linear regression trend, Mann-Kendall trend test, Sen's slope estimator, anomaly detection, and plain-English interpretation.</p>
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
        f"Active dataset ready: **{meta['filename']}** ({meta['year_count']} year(s) available). "
        "This module will be implemented in **Stage 3**."
    )
    st.markdown(
        """
        **Planned features for Stage 3:**
        - Ordinary least squares (OLS) linear trend analysis
        - Non-parametric Mann-Kendall trend test with exact p-value and significance level
        - Sen's slope estimator (mm/year)
        - Monthly & annual anomaly detection with plain-English scientific interpretation
        """
    )
