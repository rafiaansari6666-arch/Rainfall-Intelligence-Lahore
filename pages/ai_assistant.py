"""AI Rainfall Assistant page — scheduled for Stage 6."""

import streamlit as st


def render() -> None:
    st.markdown(
        """
        <div class="ri-page-header">
            <div class="ri-hero-badge">Stage 6 &bull; Grounded Q&amp;A</div>
            <h1>AI Rainfall Assistant</h1>
            <p>Ask natural-language questions answered strictly from your uploaded rainfall dataset and computed statistics.</p>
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
        "The AI Rainfall Assistant (working offline without an API key, with optional LLM support) "
        "will be implemented in **Stage 6**."
    )
