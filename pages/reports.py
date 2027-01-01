"""Research Reports page — scheduled for Stage 6."""

import streamlit as st


def render() -> None:
    st.markdown(
        """
        <div class="ri-page-header">
            <div class="ri-hero-badge">Stage 6 &bull; ReportLab PDF Engine</div>
            <h1>Research Reports</h1>
            <p>Generate downloadable PDF research reports containing data-quality summaries, historical statistics, trend tests, maps, ML metrics, and limitations.</p>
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
        f"Active dataset ready: **{meta['filename']}**. "
        "Automated ReportLab PDF report generation with embedded charts and maps will be implemented in **Stage 6**."
    )
