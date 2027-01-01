"""Historical Rainfall Analysis page — scheduled for Stage 3."""

import streamlit as st


def render() -> None:
    st.markdown(
        """
        <div class="ri-page-header">
            <div class="ri-hero-badge">Stage 3 &bull; Statistical Module</div>
            <h1>Historical Rainfall Analysis</h1>
            <p>Annual, monthly, and seasonal totals, standard deviation, coefficient of variation, anomalies, heatmaps, and station-wise comparisons.</p>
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
        f"Active dataset ready: **{meta['filename']}** ({meta['row_count']:,} rows, "
        f"{meta['year_count']} year(s), {meta['station_count']} station(s)). "
        "This module will be implemented in **Stage 3**."
    )
    st.markdown(
        """
        **Planned features for Stage 3:**
        - Annual, monthly, and seasonal rainfall totals (Winter, Pre-Monsoon, Monsoon, Post-Monsoon)
        - Mean, max, min, standard deviation, and coefficient of variation (CV%)
        - Standardized rainfall anomalies & monthly rainfall heatmap
        - Year and station filters with CSV/chart exports
        """
    )
