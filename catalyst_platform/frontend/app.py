import streamlit as st
import requests
import plotly.express as px
import pandas as pd

API_BASE = "http://127.0.0.1:8000/api"

st.set_page_config(page_title="CatalystAI", layout="wide", page_icon="⚗️")

st.markdown("""
    <style>
    .main { background-color: #0e1117; }
    .stButton>button { background-color: #1f77b4; color: white; border-radius: 8px; }
    .metric-card { background-color: #1e2130; padding: 1rem; border-radius: 10px; }
    </style>
""", unsafe_allow_html=True)

st.title("⚗️ CatalystAI Platform")
st.caption("AI-powered catalyst discovery for sustainable fuel production")

st.sidebar.header("🔬 Target Reaction")
reaction = st.sidebar.selectbox(
    "Select Reaction",
    ["co2_to_methanol", "syngas_to_ethanol", "ethanol_to_jet", "co2_hydrogenation"],
    format_func=lambda x: {
        "co2_to_methanol": "CO₂ + H₂ → Methanol",
        "syngas_to_ethanol": "Syngas → Ethanol",
        "ethanol_to_jet": "Ethanol → Jet Fuel",
        "co2_hydrogenation": "CO₂ Hydrogenation"
    }[x]
)

tab1, tab2, tab3 = st.tabs(["🔍 Search & Generate", "📊 Compare Candidates", "🧪 Log Experiment"])

with tab1:
    col1, col2 = st.columns(2)

    with col1:
        if st.button("🔍 Retrieve Known Catalysts", use_container_width=True):
            with st.spinner("Fetching from Materials Project..."):
                r = requests.get(f"{API_BASE}/search", params={"reaction": reaction})
                if r.status_code == 200:
                    data = r.json()
                    st.session_state["known"] = data["catalysts"]
                    st.success(f"Retrieved {data['total_retrieved']} known catalysts")
                else:
                    st.error(r.json().get("detail", "Search failed"))

    with col2:
        if st.button("⚡ Generate Novel Candidates", use_container_width=True):
            with st.spinner("Generating novel candidates with AI..."):
                r = requests.get(f"{API_BASE}/generate", params={"reaction": reaction})
                if r.status_code == 200:
                    data = r.json()
                    st.session_state["novel"] = data["candidates"]
                    st.success(f"Generated {data['novel_candidates_count']} novel candidates")
                else:
                    st.error(r.json().get("detail", "Generation failed. Run search first."))

    if "known" in st.session_state:
        st.subheader("📋 Known Catalysts")
    df = pd.DataFrame(st.session_state["known"])
    if not df.empty and "material_id" in df.columns:
        st.dataframe(df[["material_id", "formula", "predicted_activity",
                         "predicted_stability", "predicted_selectivity"]],
                    use_container_width=True)
    else:
        st.warning("No catalyst data returned. Try a different reaction.")

    if "novel" in st.session_state:
        st.subheader("🧬 Novel Candidates")
        for c in st.session_state["novel"]:
            with st.expander(f"**{c['formula']}** — Activity: {c['predicted_activity']}"):
                st.write(f"**Source:** {c['source']}")
                st.write(f"**Modification:** {c.get('modification', 'N/A')}")
                st.write(f"**Rationale:** {c.get('rationale', 'N/A')}")
                col_a, col_b, col_c = st.columns(3)
                col_a.metric("Activity", c["predicted_activity"])
                col_b.metric("Stability", c["predicted_stability"])
                col_c.metric("Selectivity", c["predicted_selectivity"])

with tab2:
    all_candidates = []
    if "known" in st.session_state:
        all_candidates += st.session_state["known"]
    if "novel" in st.session_state:
        all_candidates += st.session_state["novel"]

    if all_candidates:
        df_all = pd.DataFrame(all_candidates)
        st.subheader("📊 Activity vs Stability")
        fig = px.scatter(
            df_all,
            x="predicted_stability",
            y="predicted_activity",
            color="source",
            hover_data=["formula"],
            size_max=15,
            title="Catalyst Performance Map",
            labels={
                "predicted_stability": "Stability Score",
                "predicted_activity": "Activity Score"
            }
        )
        fig.update_traces(marker=dict(size=12))
        st.plotly_chart(fig, use_container_width=True)

        st.subheader("🏆 Full Rankings")
        df_ranked = df_all[["formula", "source", "predicted_activity",
                            "predicted_stability", "predicted_selectivity"]].sort_values(
            "predicted_activity", ascending=False
        ).reset_index(drop=True)
        df_ranked.index += 1
        st.dataframe(df_ranked, use_container_width=True)
    else:
        st.info("Run Search and Generate first to see comparisons.")

with tab3:
    st.subheader("🧪 Log Experimental Results")

    all_ids = []
    if "known" in st.session_state:
        all_ids += [c["material_id"] for c in st.session_state["known"]]
    if "novel" in st.session_state:
        all_ids += [c["material_id"] for c in st.session_state["novel"]]

    if all_ids:
        catalyst_id = st.selectbox("Select Catalyst Tested", all_ids)
        researcher = st.text_input("Researcher Name")
        col1, col2, col3 = st.columns(3)
        measured_activity = col1.slider("Measured Activity", 0.0, 1.0, 0.5)
        measured_selectivity = col2.slider("Measured Selectivity", 0.0, 1.0, 0.5)
        measured_yield = col3.slider("Measured Yield", 0.0, 1.0, 0.5)
        notes = st.text_area("Observations / Notes")

        if st.button("📤 Submit Results", use_container_width=True):
            payload = {
                "catalyst_id": catalyst_id,
                "researcher_name": researcher,
                "measured_activity": measured_activity,
                "measured_selectivity": measured_selectivity,
                "measured_yield": measured_yield,
                "notes": notes
            }
            r = requests.post(f"{API_BASE}/feedback", json=payload)
            if r.status_code == 200:
                data = r.json()
                st.success("Results logged successfully!")
                if data.get("flags"):
                    st.warning(f"⚠️ Discrepancies detected: {', '.join(data['flags'])}")
                if data.get("hypothesis"):
                    st.info(f"💡 Hypothesis: {data['hypothesis']}")
                if data.get("retrain_triggered"):
                    st.success(f"🔄 Model retrained to version {data['new_model_version']}!")
            else:
                st.error("Failed to log results.")
    else:
        st.info("Run Search and Generate first to load catalyst IDs.")

    st.divider()
    st.subheader("📈 Prediction vs Reality")
    if st.button("Load Feedback Summary"):
        r = requests.get(f"{API_BASE}/feedback/summary")
        if r.status_code == 200:
            data = r.json()
            if data["feedback_entries"]:
                df_fb = pd.DataFrame(data["feedback_entries"])
                fig2 = px.scatter(
                    df_fb,
                    x="predicted_activity",
                    y="measured_activity",
                    hover_data=["formula", "researcher"],
                    title="Predicted vs Measured Activity",
                    labels={
                        "predicted_activity": "AI Predicted",
                        "measured_activity": "Lab Measured"
                    }
                )
                fig2.add_shape(type="line", x0=0, y0=0, x1=1, y1=1,
                              line=dict(dash="dash", color="gray"))
                st.plotly_chart(fig2, use_container_width=True)

                if data["model_versions"]:
                    st.subheader("🔄 Model Version History")
                    st.dataframe(pd.DataFrame(data["model_versions"]), use_container_width=True)
            else:
                st.info("No feedback logged yet.")