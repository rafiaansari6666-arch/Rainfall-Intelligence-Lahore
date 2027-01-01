"""Spatial Interpolation page — scheduled for Stage 4."""

import streamlit as st


def render() -> None:
    st.markdown(
        """
        <div class="ri-page-header">
            <div class="ri-hero-badge">Stage 4 &bull; Geostatistics</div>
            <h1>Spatial Interpolation</h1>
            <p>IDW, Thin-Plate Spline (RBF), and Ordinary Kriging interpolation with cross-validation (RMSE, MAE, Mean Error) and GeoTIFF export.</p>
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

    if not meta.get("has_coordinates", False):
        st.error(
            "Spatial interpolation is **disabled** because the uploaded file does not contain "
            "Longitude and Latitude coordinates."
        )
        return

    st.info(
        f"Active dataset ready: **{meta['filename']}** ({meta['station_count']} station(s)). "
        "IDW, SciPy Thin-Plate Spline RBF, Ordinary Kriging (Spherical, Exponential, Gaussian), "
        "variance mapping, cross-validation, and GeoTIFF export will be implemented in **Stage 4**."
    )
