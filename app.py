import os
import uuid
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Load local .env file if present (never commit .env to version control)
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

# Check for statsmodels availability (for OLS trendlines)
try:
    import statsmodels.api as sm  # noqa: F401

    HAS_STATSMODELS = True
except ImportError:
    HAS_STATSMODELS = False

from auth import check_authentication, render_user_profile
from bq_connector import BigQueryAgentConnector, ConversationalAnalyticsAgent

# Page Configuration
st.set_page_config(
    page_title="AI Agent Observability & FinOps | Google Cloud",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Load Custom CSS Theme
if os.path.exists("style.css"):
    with open("style.css") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

# Enforce Authentication
if not check_authentication():
    st.stop()

# Environment Defaults
ENV_GCP_PROJECT = os.environ.get("GCP_PROJECT", "").strip()
ENV_BQ_DATASET = os.environ.get("BQ_DATASET", "adk_logs").strip()
ENV_BQ_TABLE = os.environ.get("BQ_TABLE", "agent_events").strip()
ENV_CA_AGENT_ID = os.environ.get("CA_DATA_AGENT_ID", "").strip()
ENV_CA_LOCATION = os.environ.get("CA_LOCATION", "global").strip()
ENV_DEMO_DEFAULT = os.environ.get("DEMO_MODE_DEFAULT", "true").strip().lower() in {"1", "true", "yes"}

# Sidebar Configuration
st.sidebar.image("https://www.gstatic.com/images/branding/product/2x/google_cloud_64dp.png", width=42)
st.sidebar.title("Agent Observability")
render_user_profile()
st.sidebar.markdown(f"**GCP BigQuery (`{ENV_BQ_DATASET}`)**")

st.sidebar.subheader("🔌 Connection Settings")
demo_mode = st.sidebar.toggle("Use Demo / Synthetic Mode", value=ENV_DEMO_DEFAULT)
gcp_project = st.sidebar.text_input(
    "GCP Project ID (blank = ADC Default)",
    value=ENV_GCP_PROJECT,
    placeholder="acme-prod-gcp",
)
bq_dataset = st.sidebar.text_input("BigQuery Dataset", value=ENV_BQ_DATASET)
bq_table = st.sidebar.text_input("BigQuery Table", value=ENV_BQ_TABLE)
date_days = st.sidebar.slider("Historical Window (Days)", min_value=7, max_value=90, value=30)

st.sidebar.markdown("---")

# Initialize BigQuery Connector
connector = BigQueryAgentConnector(
    project_id=gcp_project,
    dataset_id=bq_dataset,
    table_id=bq_table,
    use_mock=demo_mode,
)

# Render Security & ADC Authentication Status in Sidebar
if not demo_mode:
    st.sidebar.subheader("🔒 GCP Auth & Security")
    if connector.auth_error:
        st.sidebar.error(f"**Authentication Alert**:\n{connector.auth_error}")
        st.sidebar.info(
            """
        **To authenticate locally via ADC:**
        Run `gcloud auth application-default login` in your shell.
        """
        )
    else:
        st.sidebar.success(
            f"**Authenticated via ADC**\nIdentity: `{connector.auth_user}`\nProject: `{connector.resolved_project}`"
        )

st.sidebar.subheader("🤖 Active Agent Models")
st.sidebar.caption(
    "• Gemini 1.5 Pro ($3.50/1M Prompt)\n"
    "• Gemini 1.5 Flash ($0.075/1M Prompt)\n"
    "• Gemini 2.0 Flash ($0.10/1M Prompt)\n"
    "• Gemini 2.5 Flash ($0.075/1M Prompt)"
)

# Fetch Dataframe
df_events = connector.get_raw_events(days=date_days)

# Calculate Analytics Metrics Across Domains
routing_metrics = connector.get_routing_metrics(df_events)
latency_metrics = connector.get_latency_insights(df_events)
finops_metrics = connector.get_token_finops(df_events)
reliability_metrics = connector.get_reliability_metrics(df_events)
opt_metrics = connector.get_optimization_predictions(df_events, days=date_days)

# Header Section
active_project_text = (
    "Demo Mode (Synthetic Data)" if demo_mode else f"`{connector.resolved_project}.{bq_dataset}.{bq_table}`"
)
st.markdown(
    f"""
<div class="main-header">
    <h1>🤖 AI Agent Observability & FinOps Platform</h1>
    <p>Real-time architectural routing, turn latency, token expenditure, and SLA reliability analytics for <b>{active_project_text}</b></p>
</div>
""",
    unsafe_allow_html=True,
)

# Live Query Diagnostics Banner
if not demo_mode and connector.last_query_error:
    st.warning(f"⚠️ **BigQuery Live Data Notice**: {connector.last_query_error}")
    st.info(
        f"""
    **Troubleshooting Live BigQuery Connection**:
    1. Confirm that table **`{connector.resolved_project}.{bq_dataset}.{bq_table}`** exists in your GCP BigQuery Console.
    2. To populate your table with test schema data, run `python3 seed_bigquery.py --project {connector.resolved_project} --dataset {bq_dataset} --table {bq_table}`.
    3. Ensure your GCP user or Cloud Run service account has `roles/bigquery.dataViewer` and `roles/bigquery.jobUser` permissions.
    """
    )

# Top KPI Metric Row
col1, col2, col3, col4, col5 = st.columns(5)
with col1:
    st.metric("Total Sessions", f"{routing_metrics['total_sessions']:,}")
with col2:
    st.metric("Est. Total Spend", f"${finops_metrics['total_cost_usd']:,.2f}")
with col3:
    st.metric("p95 Latency", f"{latency_metrics['p95_latency']:,.0f} ms")
with col4:
    st.metric("SLA Uptime", f"{reliability_metrics['sla_uptime']}%")
with col5:
    st.metric("Loop Sessions", f"{routing_metrics['cycle_sessions_pct']}%")

st.markdown("---")

# Navigation Category Tabs
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
    [
        "🔀 Architectural Routing",
        "⚡ Performance & Latency",
        "💰 Financial & Tokens",
        "🛡️ Operational Reliability",
        "📈 Scaling & Predictions",
        "💬 Conversations",
    ]
)

# ==============================================================================
# TAB 1: Architectural Routing & Loop Analysis
# ==============================================================================
with tab1:
    st.subheader("1. Agent Transitions, Crawl & Loop Analysis")
    st.markdown("Detect recursive infinite loops, unnecessary sub-agent handoffs, and dead-end agents.")

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.metric(
            "Handoff Symmetrical Ratio",
            f"{routing_metrics['symmetrical_ratio']}%",
            help="Percentage of A->B handoffs that result in a B->A return transition.",
        )
    with m2:
        st.metric(
            "Cycles per Session Rate",
            f"{routing_metrics['cycle_sessions_pct']}%",
            help="Sessions containing ping-pong loops or multi-pass transitions.",
        )
    with m3:
        st.metric(
            "Avg Handoff Path Depth",
            f"{routing_metrics['avg_path_depth']} steps",
            help="Average number of agent transitions per conversational turn.",
        )
    with m4:
        st.metric(
            "Dead-End Agent Count",
            f"{len(routing_metrics['dead_ends'])} agents",
            help="Agents that receive handoffs but never return control.",
        )

    st.markdown("### 🕸️ Interactive Agent Handoff Flow (Sankey Diagram)")

    handoff_df = (
        df_events[df_events["event_type"].isin(["AGENT_TRANSFER", "HANDOFF"])].dropna(
            subset=["previous_agent", "agent_name"]
        )
        if "event_type" in df_events.columns
        and "previous_agent" in df_events.columns
        and "agent_name" in df_events.columns
        else pd.DataFrame()
    )
    if not handoff_df.empty:
        links = handoff_df.groupby(["previous_agent", "agent_name"]).size().reset_index(name="count")

        all_nodes = sorted(set(links["previous_agent"].tolist() + links["agent_name"].tolist()))
        node_map = {node: i for i, node in enumerate(all_nodes)}

        sources = [node_map[src] for src in links["previous_agent"]]
        targets = [node_map[tgt] for tgt in links["agent_name"]]
        values = links["count"].tolist()

        fig_sankey = go.Figure(
            data=[
                go.Sankey(
                    node=dict(
                        pad=15,
                        thickness=20,
                        line=dict(color="black", width=0.5),
                        label=all_nodes,
                        color="#38bdf8",
                    ),
                    link=dict(
                        source=sources,
                        target=targets,
                        value=values,
                        color="rgba(56, 189, 248, 0.3)",
                    ),
                )
            ]
        )
        fig_sankey.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=400,
            margin=dict(l=10, r=10, t=10, b=10),
        )
        st.plotly_chart(fig_sankey, use_container_width=True, key="plotly_sankey_routing")
    else:
        st.info("No handoff events recorded in the selected date window.")

    col_left, col_right = st.columns(2)
    with col_left:
        st.markdown("### ⚠️ Dead-End Agent Analysis")
        st.caption("Agents receiving handoffs without returning execution to Orchestrator")
        dead_end_df = pd.DataFrame(
            list(routing_metrics["dead_ends"].items()),
            columns=["Agent Name", "Dead-End Handoff Count"],
        ).sort_values(by="Dead-End Handoff Count", ascending=False)
        st.dataframe(dead_end_df, use_container_width=True)

    with col_right:
        st.markdown("### 📊 Session Turn Path Depth Distribution")
        path_counts = (
            df_events.groupby("session_id")["turn_number"].max().reset_index()
            if "session_id" in df_events.columns and not df_events.empty
            else pd.DataFrame({"turn_number": []})
        )
        if not path_counts.empty:
            fig_depth = px.histogram(
                path_counts,
                x="turn_number",
                nbins=20,
                title="Distribution of Conversational Turn Depth per Session",
                color_discrete_sequence=["#818cf8"],
                labels={"turn_number": "Turn Count per Session"},
            )
            fig_depth.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                height=320,
                title_font_size=13,
            )
            st.plotly_chart(fig_depth, use_container_width=True, key="plotly_turn_depth_hist")

# ==============================================================================
# TAB 2: Performance & Latency Observability
# ==============================================================================
with tab2:
    st.subheader("2. Performance & Latency Observability")
    st.markdown("Identify system bottlenecks, TTFT correlation with prompt length, and tool vs model execution delays.")

    p1, p2, p3, p4 = st.columns(4)
    with p1:
        st.metric("p50 Turn Latency", f"{latency_metrics['p50_latency']:,.0f} ms")
    with p2:
        st.metric("p95 Turn Latency", f"{latency_metrics['p95_latency']:,.0f} ms", delta="Critical SLA", delta_color="inverse")
    with p3:
        st.metric("p99 Turn Latency", f"{latency_metrics['p99_latency']:,.0f} ms")
    with p4:
        st.metric("Avg Time to First Token (TTFT)", f"{latency_metrics['avg_ttft']:,.0f} ms")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("### 🎯 TTFT vs. Prompt Token Length Correlation")
        if not df_events.empty:
            df_ttft_plot = (
                df_events[df_events["ttft_ms"] > 0]
                if "ttft_ms" in df_events.columns and not df_events[df_events["ttft_ms"] > 0].empty
                else df_events
            )
            scatter_kwargs = {
                "data_frame": df_ttft_plot,
                "x": "tokens_prompt",
                "y": "ttft_ms",
                "color": "model_id",
                "title": "Time to First Token (ms) vs. Prompt Token Window Size",
                "labels": {"tokens_prompt": "Prompt Tokens", "ttft_ms": "TTFT (ms)"},
                "color_discrete_sequence": ["#38bdf8", "#c084fc", "#34d399"],
                "render_mode": "svg",
            }
            if HAS_STATSMODELS and len(df_ttft_plot) > 2:
                scatter_kwargs["trendline"] = "ols"

            fig_ttft = px.scatter(**scatter_kwargs)
            fig_ttft.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                height=360,
                title_font_size=13,
            )
            st.plotly_chart(fig_ttft, use_container_width=True, key="plotly_ttft_scatter")

    with c2:
        st.markdown("### ⏱️ Latency Decomposition per Agent")
        if not df_events.empty and "agent_name" in df_events.columns:
            df_active_lat = (
                df_events[df_events["turn_latency_ms"] > 0]
                if not df_events[df_events["turn_latency_ms"] > 0].empty
                else df_events
            )
            turn_lat_agg = df_active_lat.groupby("agent_name", as_index=False)["turn_latency_ms"].mean()
            df_active_ttft = (
                df_events[df_events["ttft_ms"] > 0]
                if "ttft_ms" in df_events.columns
                else pd.DataFrame(columns=["agent_name", "ttft_ms"])
            )
            if not df_active_ttft.empty:
                ttft_agg = df_active_ttft.groupby("agent_name", as_index=False)["ttft_ms"].mean()
                latency_agg = pd.merge(ttft_agg, turn_lat_agg, on="agent_name", how="outer").fillna(0.0)
            else:
                latency_agg = turn_lat_agg.copy()
                latency_agg["ttft_ms"] = 0.0
            fig_decomp = px.bar(
                latency_agg,
                x="agent_name",
                y=["ttft_ms", "turn_latency_ms"],
                title="Average Latency Components per Agent (ms)",
                barmode="group",
                color_discrete_map={"ttft_ms": "#38bdf8", "turn_latency_ms": "#c084fc"},
            )
            fig_decomp.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                height=360,
                title_font_size=13,
            )
            st.plotly_chart(fig_decomp, use_container_width=True, key="plotly_latency_decomp_bar")

    st.markdown("### 🛑 Successful vs. Timeout/Error Tool Latency Comparison")
    if not df_events.empty and "status" in df_events.columns:
        fig_box = px.box(
            df_events,
            x="status",
            y="turn_latency_ms",
            color="status",
            title="Turn Latency Distribution by Execution Status",
            points="outliers",
            color_discrete_map={
                "SUCCESS": "#34d399",
                "TIMEOUT": "#fbbf24",
                "FAILED": "#f87171",
                "ABANDONED": "#9ca3af",
            },
        )
        fig_box.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=320,
            title_font_size=13,
        )
        st.plotly_chart(fig_box, use_container_width=True, key="plotly_status_latency_box")

# ==============================================================================
# TAB 3: Financial & Token Efficiency Insights
# ==============================================================================
with tab3:
    st.subheader("3. Financial & Token Efficiency Insights")
    st.markdown("Monitor API expenditure, prompt vs completion ratios, and payload context allocation.")

    f1, f2, f3, f4 = st.columns(4)
    with f1:
        st.metric("Total Cumulative Cost", f"${finops_metrics['total_cost_usd']:,.2f}")
    with f2:
        st.metric("Total Prompt Tokens", f"{finops_metrics['total_prompt_m']} M")
    with f3:
        st.metric("Total Completion Tokens", f"{finops_metrics['total_completion_m']} M")
    with f4:
        st.metric("Prompt-to-Completion Ratio", f"{finops_metrics['prompt_comp_ratio']} : 1")

    fc1, fc2 = st.columns(2)
    with fc1:
        st.markdown("### 🥧 Token Context Payload Allocation Breakdown")
        payload_data = pd.DataFrame(
            {
                "Payload Component": ["Static System Prompt", "Conversation History", "User Input Turn"],
                "Percentage": [finops_metrics["sys_pct"], finops_metrics["hist_pct"], finops_metrics["user_pct"]],
            }
        )
        fig_pie = px.pie(
            payload_data,
            names="Payload Component",
            values="Percentage",
            hole=0.4,
            title="Prompt Context Window Token Distribution",
            color_discrete_sequence=["#38bdf8", "#c084fc", "#34d399"],
        )
        fig_pie.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=360,
            title_font_size=13,
        )
        st.plotly_chart(fig_pie, use_container_width=True, key="plotly_payload_pie")

    with fc2:
        st.markdown("### 💸 Daily Token Cost Trend by Agent Model")
        if not df_events.empty and "timestamp" in df_events.columns:
            df_events["date"] = pd.to_datetime(df_events["timestamp"]).dt.date
            daily_cost = df_events.groupby(["date", "model_id"])["tokens_prompt"].sum().reset_index()
            fig_cost = px.area(
                daily_cost,
                x="date",
                y="tokens_prompt",
                color="model_id",
                title="Daily Prompt Token Volume by Model",
                color_discrete_sequence=["#38bdf8", "#818cf8", "#c084fc"],
            )
            fig_cost.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                height=360,
                title_font_size=13,
            )
            st.plotly_chart(fig_cost, use_container_width=True, key="plotly_daily_cost_area")

    st.markdown("### 🏆 Highest Token-to-Completed-Turn Ratio per Agent")
    st.dataframe(finops_metrics["agent_efficiency"], use_container_width=True)

# ==============================================================================
# TAB 4: Operational & System Reliability
# ==============================================================================
with tab4:
    st.subheader("4. Operational & System Reliability")
    st.markdown("Track tool exception failure rates, SLA uptime, and user abandonment thresholds.")

    r1, r2, r3 = st.columns(3)
    with r1:
        st.metric("System SLA Uptime", f"{reliability_metrics['sla_uptime']}%")
    with r2:
        st.metric("Total Execution Errors", f"{reliability_metrics['total_errors']:,}")
    with r3:
        abandoned_count = len(df_events[df_events["status"] == "ABANDONED"]) if "status" in df_events.columns else 0
        st.metric("Session Abandonments", f"{abandoned_count:,}")

    rc1, rc2 = st.columns(2)
    with rc1:
        st.markdown("### 🚨 Error Rate Breakdown by Agent")
        err_agent_df = pd.DataFrame(
            list(reliability_metrics["error_by_agent"].items()),
            columns=["Agent Name", "Error Count"],
        )
        if not err_agent_df.empty:
            fig_err = px.bar(
                err_agent_df,
                x="Agent Name",
                y="Error Count",
                color="Error Count",
                title="Total Errors Triggered per Agent",
                color_continuous_scale="Reds",
            )
            fig_err.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                height=360,
                title_font_size=13,
            )
            st.plotly_chart(fig_err, use_container_width=True, key="plotly_agent_error_bar")
        else:
            st.info("No errors recorded across agents.")

    with rc2:
        st.markdown("### 📉 Session Abandonment Latency Threshold")
        abandoned_df = df_events[df_events["status"] == "ABANDONED"] if "status" in df_events.columns else pd.DataFrame()
        if not abandoned_df.empty:
            fig_abandon = px.histogram(
                abandoned_df,
                x="turn_latency_ms",
                title="User Drop-Off Correlation with Turn Latency Spikes (ms)",
                color_discrete_sequence=["#f87171"],
            )
            fig_abandon.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                height=360,
                title_font_size=13,
            )
            st.plotly_chart(fig_abandon, use_container_width=True, key="plotly_abandonment_hist")
        else:
            st.info("No abandoned sessions recorded.")

    st.markdown("### 🔍 Top Tool Exception Messages & Taxonomy")
    if not df_events.empty and "error_message" in df_events.columns:
        err_msg_df = df_events[df_events["error_message"].notnull()][
            ["timestamp", "agent_name", "error_code", "error_message"]
        ].head(10)
        st.dataframe(err_msg_df, use_container_width=True)

# ==============================================================================
# TAB 5: Optimization & Scaling Predictions
# ==============================================================================
with tab5:
    st.subheader("5. Optimization & Scaling Predictions")
    st.markdown("Gemini Prompt Caching ROI simulator, turn depth performance degradation, and 6-month token volume forecasting.")

    o1, o2, o3 = st.columns(3)
    with o1:
        st.metric("Estimated Monthly Cache Savings", f"${opt_metrics['monthly_savings_usd']:,.2f}")
    with o2:
        st.metric("Cache Eligible Token Ratio", f"{opt_metrics['cache_eligibility_pct']}%")
    with o3:
        st.metric("Eligible Cached Tokens", f"{opt_metrics['eligible_cached_tokens_m']} M")

    oc1, oc2 = st.columns(2)
    with oc1:
        st.markdown("### 📈 History Growth Latency Slope")
        st.caption("How turn-around latency increases as conversation turn depth grows inside a session")
        if not df_events.empty and "turn_number" in df_events.columns:
            df_lat_slope = (
                df_events[df_events["turn_latency_ms"] > 0]
                if "turn_latency_ms" in df_events.columns and not df_events[df_events["turn_latency_ms"] > 0].empty
                else df_events
            )
            fig_slope = px.line(
                df_lat_slope.groupby("turn_number")["turn_latency_ms"].mean().reset_index(),
                x="turn_number",
                y="turn_latency_ms",
                title="Average Latency (ms) vs Conversational Turn Number",
                markers=True,
                color_discrete_sequence=["#38bdf8"],
            )
            fig_slope.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                height=360,
                title_font_size=13,
            )
            st.plotly_chart(fig_slope, use_container_width=True, key="plotly_slope_line")

    with oc2:
        st.markdown("### 🔮 6-Month Projected Token Volume Forecast")
        future_dates = [datetime.now() + timedelta(days=i * 15) for i in range(12)]
        base_tokens = (df_events["tokens_prompt"].sum() / max(int(date_days), 1)) if not df_events.empty else 100000
        projected_tokens = [base_tokens * (1.15**i) for i in range(12)]
        forecast_df = pd.DataFrame({"Projection Date": future_dates, "Projected Daily Tokens": projected_tokens})

        fig_forecast = px.line(
            forecast_df,
            x="Projection Date",
            y="Projected Daily Tokens",
            title="6-Month Token Volume Scaling Forecast (15% MoM Growth)",
            markers=True,
            color_discrete_sequence=["#c084fc"],
        )
        fig_forecast.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=360,
            title_font_size=13,
        )
        st.plotly_chart(fig_forecast, use_container_width=True, key="plotly_token_forecast_line")

# ==============================================================================
# TAB 6: Conversations & Free-Form BigQuery Query Workbench
# ==============================================================================
with tab6:
    st.subheader("🤖 BigQuery Conversational Analytics Agent")

    placeholder_projects = {"", "my-gcp-project", "my-gcp-project-123", "your-gcp-project", "unknown-project", "acme-prod-gcp"}
    clean_input_project = gcp_project.strip()
    clean_env_project = "" if ENV_GCP_PROJECT in placeholder_projects else ENV_GCP_PROJECT
    ca_project_id = (
        clean_input_project
        if clean_input_project and clean_input_project not in placeholder_projects
        else (
            connector.resolved_project
            if connector.resolved_project and connector.resolved_project not in placeholder_projects
            else clean_env_project
        )
    )

    with st.expander("⚙️ Conversational Analytics Configuration (Optional)", expanded=False):
        ca_agent_id_input = st.text_input(
            "Published Gemini Data Analytics Agent ID (optional — leave blank for automatic inline BigQuery mode)",
            value=ENV_CA_AGENT_ID,
            placeholder="Leave blank to query your BigQuery table directly",
            key="ca_agent_id_input",
        )

    ca_agent = ConversationalAnalyticsAgent(
        project_id=ca_project_id,
        agent_id=ca_agent_id_input,
        dataset_id=bq_dataset,
        table_id=bq_table,
        location=ENV_CA_LOCATION,
    )

    if demo_mode:
        target_display = (
            f"`{ca_agent.project_id}.{ca_agent.dataset_id}.{ca_agent.table_id}`"
            if ca_agent.project_id
            else f"`<your-gcp-project>.{ca_agent.dataset_id}.{ca_agent.table_id}`"
        )
        st.info(
            f"ℹ️ **Sidebar Demo Mode is ON** (Tabs 1–5 display synthetic data; SQL Workbench below runs locally via DuckDB). "
            f"Conversational Analytics queries live BigQuery via Gemini Data Analytics ({target_display}). "
            "Configure `GCP_PROJECT` and toggle off **Use Demo / Synthetic Mode** to align all tabs with live BigQuery."
        )

    if "ca_session_id" not in st.session_state:
        st.session_state["ca_session_id"] = f"session_adk_{uuid.uuid4().hex[:8]}"
    if "ca_messages" not in st.session_state:
        st.session_state["ca_messages"] = []

    st_c1, st_c2, st_c3 = st.columns([3, 2, 1])
    with st_c1:
        if ca_agent.uses_published_data_agent:
            st.caption(f"**Data Agent Resource**: `{ca_agent.agent_resource}`")
        else:
            proj_label = ca_agent.project_id or "<set-gcp-project>"
            st.caption(f"**Inline BigQuery Table**: `{proj_label}.{ca_agent.dataset_id}.{ca_agent.table_id}`")
    with st_c2:
        st.caption(f"**Active Session ID**: `{st.session_state['ca_session_id']}`")
    with st_c3:
        if st.button("🆕 New Session"):
            st.session_state["ca_session_id"] = f"session_adk_{uuid.uuid4().hex[:8]}"
            st.session_state["ca_messages"] = []
            st.rerun()

    st.markdown("**⚡ Quick Analytic Prompts:**")
    qp1, qp2, qp3, qp4 = st.columns(4)
    selected_quick_prompt = None
    with qp1:
        if st.button("⏱️ TTFT & Latency Analysis"):
            selected_quick_prompt = "What is the average Time to First Token (TTFT) by agent?"
    with qp2:
        if st.button("💰 Token Expenditure"):
            selected_quick_prompt = "Break down token spend and Gemini Prompt Caching savings."
    with qp3:
        if st.button("🛡️ SLA & Reliability"):
            selected_quick_prompt = "What is our SLA uptime and error status distribution?"
    with qp4:
        if st.button("🔀 Session Handoff Paths"):
            selected_quick_prompt = "Show agent execution volume and session transition patterns."

    prompt_from_input = st.text_input(
        "💬 Converse with BigQuery ADK logs:",
        value=selected_quick_prompt if selected_quick_prompt else "",
        placeholder="e.g. 'Show me average time to first token per agent' or 'Calculate Gemini prompt caching ROI'",
        key="ca_prompt_input_box",
    )

    send_chat_btn = st.button("💬 Send to Conversational Agent", type="primary")

    active_prompt = None
    if send_chat_btn and prompt_from_input:
        active_prompt = prompt_from_input
    elif selected_quick_prompt:
        active_prompt = selected_quick_prompt

    if active_prompt:
        prior_history = list(st.session_state["ca_messages"])
        st.session_state["ca_messages"].append({"role": "user", "content": active_prompt})

        with st.spinner("🤖 Conversational Agent querying BigQuery via DataChatServiceClient..."):
            agent_response = ca_agent.ask_data_agent(
                user_prompt=active_prompt,
                session_id=st.session_state["ca_session_id"],
                history=prior_history,
            )
            st.session_state["ca_messages"].append({"role": "assistant", "response": agent_response})

    if st.session_state["ca_messages"]:
        st.markdown("### 💬 Conversation Stream")
        for idx, msg in enumerate(st.session_state["ca_messages"]):
            if msg["role"] == "user":
                st.markdown(f"**👤 User**: {msg['content']}")
            elif msg["role"] == "assistant":
                res = msg["response"]
                with st.container():
                    st.markdown("---")
                    st.markdown("#### 🤖 Agent Response & Multimodal Insights")

                    if res.get("error"):
                        st.error(
                            f"❌ **Live Conversational Analytics Error**: {res['error']}\n\n"
                            "Verify `geminidataanalytics.googleapis.com` is enabled, ADC credentials are valid, "
                            "and the service account has `roles/geminidataanalytics.dataAgentUser` and BigQuery viewer/jobUser access."
                        )

                    if res.get("text_summary"):
                        st.markdown(res["text_summary"])

                    reasoning_steps = res.get("reasoning", [])
                    if reasoning_steps:
                        with st.expander("🧠 View Agent Chain-of-Thought Reasoning Steps"):
                            for step in reasoning_steps:
                                st.markdown(f"- {step}")

                    vega_charts = res.get("vega_charts", [])
                    for chart_idx, vega_spec in enumerate(vega_charts):
                        st.vega_lite_chart(
                            vega_spec,
                            use_container_width=True,
                            key=f"vega_chat_chart_{idx}_{chart_idx}",
                        )

                    chart_payload = res.get("chart_payload")
                    if chart_payload:
                        chart_type = chart_payload.get("chart_type", "bar")
                        title = chart_payload.get("title", "Agent Analytics Visualization")
                        if chart_type == "bar":
                            fig = px.bar(
                                x=chart_payload.get("x", []),
                                y=chart_payload.get("y", []),
                                labels={"x": "Category", "y": "Value"},
                                title=title,
                                color_discrete_sequence=["#38bdf8", "#c084fc", "#34d399"],
                                template="plotly_dark",
                            )
                            fig.update_layout(
                                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", title_font_size=13
                            )
                            st.plotly_chart(fig, use_container_width=True, key=f"plotly_chat_bar_{idx}")
                        elif chart_type == "pie":
                            fig = px.pie(
                                names=chart_payload.get("names", []),
                                values=chart_payload.get("values", []),
                                title=title,
                                color_discrete_sequence=["#34d399", "#f87171", "#38bdf8"],
                                template="plotly_dark",
                            )
                            fig.update_layout(
                                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", title_font_size=13
                            )
                            st.plotly_chart(fig, use_container_width=True, key=f"plotly_chat_pie_{idx}")

                    data_tables = res.get("data_tables", [])
                    for tbl_idx, tbl in enumerate(data_tables):
                        rows = tbl.get("rows") or []
                        if rows:
                            with st.expander(
                                f"📊 Query Result Table: {tbl.get('name', f'Result {tbl_idx + 1}')} ({len(rows)} rows)",
                                expanded=not vega_charts,
                            ):
                                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

                    gen_sql = res.get("generated_sql")
                    if gen_sql:
                        st.markdown("**💻 Generated BigQuery SQL Query:**")
                        st.code(gen_sql, language="sql")
                        if st.button("▶️ Load Generated SQL into Query Workbench Below", key=f"load_sql_btn_{idx}"):
                            st.session_state["free_form_sql"] = gen_sql
                            st.session_state["sql_editor_area"] = gen_sql
                            st.success("✅ Loaded SQL into Free-Form SQL Editor below!")

                    disambig_options = res.get("disambiguation_options", [])
                    if disambig_options:
                        st.info("💡 **Suggested Follow-Up Questions**: Select a question to continue the conversation:")
                        opt_cols = st.columns(min(len(disambig_options), 4))
                        for opt_idx, option_text in enumerate(disambig_options):
                            with opt_cols[opt_idx % len(opt_cols)]:
                                if st.button(f"👉 {option_text}", key=f"disambig_{idx}_{opt_idx}"):
                                    prior_history = list(st.session_state["ca_messages"])
                                    st.session_state["ca_messages"].append({"role": "user", "content": option_text})
                                    with st.spinner(f"Refining query for '{option_text}'..."):
                                        refined_res = ca_agent.ask_data_agent(
                                            user_prompt=option_text,
                                            session_id=st.session_state["ca_session_id"],
                                            history=prior_history,
                                        )
                                        st.session_state["ca_messages"].append(
                                            {"role": "assistant", "response": refined_res}
                                        )
                                        st.rerun()

    st.markdown("---")

    # ==============================================================================
    # Free-Form BigQuery / DuckDB Query Workbench
    # ==============================================================================
    st.subheader("💻 BigQuery Free-Form Query Workbench")
    target_table_fqn = f"{connector.resolved_project}.{bq_dataset}.{bq_table}"
    engine_label = "DuckDB Local SQL (Demo Mode)" if demo_mode else f"BigQuery Live (`{target_table_fqn}`)"
    st.caption(f"Active Query Engine: **{engine_label}**")

    with st.expander("📋 View Table Schema & Available Columns Reference", expanded=False):
        schema_df = pd.DataFrame(
            [
                {"Column Name": "timestamp", "Type": "TIMESTAMP", "Description": "Event creation timestamp"},
                {
                    "Column Name": "event_type",
                    "Type": "STRING",
                    "Description": "Event type (LLM_RESPONSE, TOOL_CALL, AGENT_TRANSFER, HANDOFF, ERROR)",
                },
                {
                    "Column Name": "agent / agent_name",
                    "Type": "STRING",
                    "Description": "Agent identifier (Orchestrator_Agent, Customer_Support_Agent, etc.)",
                },
                {"Column Name": "session_id", "Type": "STRING", "Description": "Session identifier"},
                {"Column Name": "status", "Type": "STRING", "Description": "Status (SUCCESS/OK, FAILED, TIMEOUT, ABANDONED)"},
                {
                    "Column Name": "latency_ms / turn_latency_ms, ttft_ms",
                    "Type": "JSON / FLOAT64",
                    "Description": "Turn latency & Time to First Token (ms)",
                },
                {
                    "Column Name": "attributes / tokens_prompt, model_id",
                    "Type": "JSON / INT64",
                    "Description": "Model version and token counts (prompt, completion, cached prefix)",
                },
                {"Column Name": "content", "Type": "JSON", "Description": "LLM text content, handoff source/target, or tool results"},
                {"Column Name": "error_message", "Type": "STRING", "Description": "Exception message on error"},
            ]
        )
        st.dataframe(schema_df, use_container_width=True, hide_index=True)

    if demo_mode:
        default_starter_query = f"""SELECT
  timestamp,
  event_type,
  agent_name,
  session_id,
  status,
  ttft_ms,
  turn_latency_ms,
  tokens_prompt
FROM `{bq_table}`
ORDER BY timestamp DESC
LIMIT 25;"""

        sql_templates = {
            "Custom Blank Query": f"SELECT * FROM `{bq_table}` LIMIT 20;",
            "1. Recent Events & Latency/Tokens": default_starter_query,
            "2. TTFT & Turn Latency Averages by Agent": f"""SELECT
  agent_name,
  COUNT(*) AS total_events,
  ROUND(AVG(ttft_ms), 1) AS avg_ttft_ms,
  ROUND(AVG(turn_latency_ms), 1) AS avg_turn_latency_ms
FROM `{bq_table}`
GROUP BY agent_name
ORDER BY avg_turn_latency_ms DESC;""",
            "3. Total Token Usage & Model Distribution": f"""SELECT
  agent_name,
  model_id,
  SUM(tokens_prompt) AS total_prompt_tokens,
  SUM(tokens_completion) AS total_completion_tokens,
  SUM(tokens_cached_prefix) AS total_cached_tokens
FROM `{bq_table}`
GROUP BY agent_name, model_id
ORDER BY total_prompt_tokens DESC;""",
            "4. Top Sessions by Turn Depth & Errors": f"""SELECT
  session_id,
  COUNT(DISTINCT agent_name) AS distinct_agents,
  MAX(turn_number) AS max_turns,
  SUM(CASE WHEN status != 'SUCCESS' THEN 1 ELSE 0 END) AS error_events
FROM `{bq_table}`
GROUP BY session_id
ORDER BY max_turns DESC
LIMIT 20;""",
        }
    else:
        default_starter_query = f"""SELECT
  timestamp,
  event_type,
  COALESCE(agent_name, agent) AS agent_name,
  session_id,
  status,
  COALESCE(ttft_ms, SAFE_CAST(JSON_VALUE(latency_ms, '$.time_to_first_token_ms') AS FLOAT64)) AS ttft_ms,
  COALESCE(turn_latency_ms, SAFE_CAST(JSON_VALUE(latency_ms, '$.total_ms') AS FLOAT64)) AS turn_latency_ms,
  COALESCE(tokens_prompt, SAFE_CAST(JSON_VALUE(attributes, '$.usage_metadata.prompt_token_count') AS INT64)) AS prompt_tokens
FROM `{target_table_fqn}`
ORDER BY timestamp DESC
LIMIT 50;"""

        sql_templates = {
            "Custom Blank Query": f"SELECT * FROM `{target_table_fqn}` LIMIT 20;",
            "1. Recent Events & Latency/Tokens Extracted": default_starter_query,
            "2. TTFT & Turn Latency Averages by Agent": f"""SELECT
  COALESCE(agent_name, agent) AS agent,
  COUNT(*) AS total_events,
  ROUND(AVG(COALESCE(ttft_ms, SAFE_CAST(JSON_VALUE(latency_ms, '$.time_to_first_token_ms') AS FLOAT64))), 1) AS avg_ttft_ms,
  ROUND(AVG(COALESCE(turn_latency_ms, SAFE_CAST(JSON_VALUE(latency_ms, '$.total_ms') AS FLOAT64))), 1) AS avg_turn_latency_ms
FROM `{target_table_fqn}`
GROUP BY agent
ORDER BY total_events DESC;""",
            "3. Total Token Usage & Model Distribution": f"""SELECT
  COALESCE(agent_name, agent) AS agent,
  COALESCE(model_id, JSON_VALUE(attributes, '$.model_version')) AS model_id,
  SUM(COALESCE(tokens_prompt, SAFE_CAST(JSON_VALUE(attributes, '$.usage_metadata.prompt_token_count') AS INT64))) AS total_prompt_tokens,
  SUM(COALESCE(tokens_completion, SAFE_CAST(JSON_VALUE(attributes, '$.usage_metadata.candidates_token_count') AS INT64))) AS total_completion_tokens
FROM `{target_table_fqn}`
GROUP BY agent, model_id
ORDER BY total_prompt_tokens DESC;""",
            "4. Session Turn Sequence & Agent Transitions": f"""SELECT
  session_id,
  COUNT(DISTINCT COALESCE(agent_name, agent)) AS distinct_agents,
  COUNT(*) AS total_turns,
  ARRAY_AGG(COALESCE(agent_name, agent) ORDER BY timestamp) AS agent_sequence
FROM `{target_table_fqn}`
GROUP BY session_id
ORDER BY total_turns DESC
LIMIT 20;""",
        }

    st.markdown("#### ✍️ Free-Form SQL Editor")

    col_sel, col_reset = st.columns([3, 1])
    with col_sel:
        preset_choice = st.selectbox(
            "Load Starter Query Template (Optional):",
            list(sql_templates.keys()),
            index=1,
        )
    with col_reset:
        st.write("")
        st.write("")
        if st.button("🔄 Reset Editor"):
            st.session_state["free_form_sql"] = sql_templates[preset_choice]
            st.session_state["sql_editor_area"] = sql_templates[preset_choice]

    mode_key = f"{demo_mode}:{preset_choice}"
    if (
        "free_form_sql" not in st.session_state
        or "sql_editor_area" not in st.session_state
        or mode_key != st.session_state.get("last_preset_key")
    ):
        st.session_state["free_form_sql"] = sql_templates[preset_choice]
        st.session_state["sql_editor_area"] = sql_templates[preset_choice]
        st.session_state["last_preset_key"] = mode_key

    user_sql = st.text_area(
        "Edit or write your custom SQL query below:",
        height=200,
        key="sql_editor_area",
        help="Write BigQuery Standard SQL (Live Mode) or DuckDB SQL (Demo Mode).",
    )

    col_exec, _ = st.columns([1, 3])
    with col_exec:
        run_query_btn = st.button("▶️ Execute SQL Query", type="primary")

    if run_query_btn:
        st.markdown("### 📊 Query Execution Results")
        with st.spinner("Executing custom SQL query..."):
            if demo_mode:
                st.info("💡 Running free-form query in Demo Mode via DuckDB local SQL engine.")
                try:
                    import duckdb

                    con = duckdb.connect()
                    con.register("agent_events", df_events)
                    con.register(bq_table, df_events)

                    clean_sql = user_sql.replace(f"`{target_table_fqn}`", bq_table)
                    clean_sql = clean_sql.replace("`", "")

                    res_df = con.execute(clean_sql).df()
                    st.success(f"✅ Query returned {len(res_df):,} rows.")
                    st.dataframe(res_df, use_container_width=True)
                except Exception as e:
                    st.warning(f"DuckDB Local SQL Execution Note: {e}")
                    st.write("Displaying raw events preview:")
                    st.dataframe(df_events.head(30), use_container_width=True)
            else:
                try:
                    import time
                    import google.auth
                    from google.cloud import bigquery

                    start_time = time.time()
                    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
                    client = bigquery.Client(credentials=credentials, project=connector.resolved_project)

                    query_job = client.query(user_sql)
                    results_df = query_job.to_dataframe()
                    elapsed_time = time.time() - start_time

                    res_c1, res_c2 = st.columns(2)
                    with res_c1:
                        st.success(f"✅ Executed in {elapsed_time:.2f}s")
                    with res_c2:
                        st.metric("Rows Returned", f"{len(results_df):,}")

                    st.dataframe(results_df, use_container_width=True)

                    csv_data = results_df.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        label="📥 Download Results as CSV",
                        data=csv_data,
                        file_name="bigquery_query_results.csv",
                        mime="text/csv",
                    )
                except Exception as e:
                    st.error(f"❌ BigQuery Execution Error:\n`{str(e)}`")
