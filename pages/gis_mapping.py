"""GIS Rainfall Mapping page — scheduled for Stage 4."""

import streamlit as st


def render() -> None:
    st.markdown(
        """
        <div class="ri-page-header">
            <div class="ri-hero-badge">Stage 4 &bull; Geospatial Module</div>
            <h1>GIS Rainfall Mapping</h1>
            <p>Interactive station-based rainfall maps for Lahore using uploaded station coordinates (WGS 84 / UTM Zone 43N, EPSG:32643 for distance calculations).</p>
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
            "Spatial mapping is **disabled** because the active dataset does not contain "
            "valid Longitude and Latitude coordinates. Statistical modules remain fully usable."
        )
        return

    st.info(
        f"Coordinates detected in **{meta['filename']}** ({meta['station_count']} station(s)). "
        "Interactive Folium station mapping will be implemented in **Stage 4**. "
        "No external Lahore boundary shapefile is required — maps will be clearly labeled as station-based visualizations."
    )
