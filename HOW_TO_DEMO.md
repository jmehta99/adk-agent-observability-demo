# How to Use & Demo — AI Agent Observability & FinOps Platform

This guide provides both an **operator quick-use reference** and a **15-minute live customer/executive demo playbook** for the AI Agent Observability & FinOps Dashboard built for Google Cloud **Agent Development Kit (ADK)**, **BigQuery**, and **Gemini Data Analytics**.

---

## Part 1: How to Use the Dashboard

### 1. Signing In
Open your deployed Cloud Run URL (or `http://localhost:8501` locally) and sign in with the credentials configured during `./deploy.sh` (or in your local `.env` file).

- **Password Mode (default):** Enter your configured `APP_USERNAME` and password.
- **Email Domain Mode:** Enter a corporate email matching `ALLOWED_EMAIL_DOMAINS`.

### 2. Switching Between Demo Mode & Live BigQuery Mode
Use the **left sidebar** (`🔌 Connection Settings`) at any time:

| Setting | Purpose |
| :--- | :--- |
| **Use Demo / Synthetic Mode** | **ON** = loads 320 deterministic synthetic ADK multi-agent sessions (`mock_generator.py`) and runs Tab 6 SQL locally via DuckDB. **OFF** = queries live Google BigQuery via Application Default Credentials (ADC). |
| **GCP Project ID** | Target Google Cloud project containing your BigQuery ADK telemetry dataset (defaults to `GCP_PROJECT` env var or ADC default project). |
| **BigQuery Dataset** | Target dataset name (default: `adk_logs`). |
| **BigQuery Table** | Target ADK events table (default: `agent_events`). Supports both native ADK nested JSON columns (`attributes`, `latency_ms`, `content`) and flat schema columns. |
| **Historical Window (Days)** | Rolling lookback window (`7` to `90` days) applied to telemetry queries and charts. |

### 3. Exploring the 6 Analytical Tabs

1. **🔀 Architectural Routing** — Inspect multi-agent handoff flows (Sankey diagram), detect ping-pong loops (`Cycles per Session Rate`), measure `Handoff Symmetrical Ratio`, identify `Dead-End Agents`, and check turn-depth histograms.
2. **⚡ Performance & Latency** — Track p50 / p95 / p99 turn latency and average Time to First Token (TTFT), inspect the OLS regression of **TTFT vs. Prompt Token Length**, compare per-agent latency decomposition, and contrast `SUCCESS` vs. `TIMEOUT` / `FAILED` / `ABANDONED` latency distributions.
3. **💰 Financial & Tokens** — Monitor cumulative LLM spend, prompt vs. completion token totals, **Context Payload Allocation** (`Static System Prompt` vs. `Conversation History` vs. `User Input Turn`), daily token volume trends by Gemini model, and per-agent token efficiency.
4. **🛡️ Operational Reliability** — Review SLA uptime %, total execution errors, session abandonments, per-agent error counts, latency-vs-abandonment correlation, and top exception messages.
5. **📈 Scaling & Predictions** — Quantify **Gemini Prompt Caching ROI** (eligible cached tokens and projected monthly USD savings), inspect the **History Growth Latency Slope** (how latency degrades as conversation turn count increases), and forecast 6-month daily token volume.
6. **💬 Conversations & Query Workbench** — Ask natural-language questions against your BigQuery ADK table via **Gemini Data Analytics (`DataChatServiceClient`)** to receive narrative insights, chain-of-thought reasoning, Vega-Lite charts, result tables, and generated SQL—then load that SQL directly into the **Free-Form SQL Workbench** below to refine, execute, and export CSV results.

---

## Part 2: 15-Minute Live Demo Playbook

### Pre-Demo Checklist (2 Minutes Before Presenting)
1. **Verify the Cloud Run URL loads** and sign in ahead of time (or keep the login screen open for 10 seconds to showcase the built-in auth gate).
2. **Decide your data mode:**
   - **Zero-dependency / offline-safe demo:** Leave **Use Demo / Synthetic Mode** toggled **ON**. All 5 telemetry tabs + DuckDB SQL Workbench render rich, realistic multi-agent anomalies immediately.
   - **Full Live BigQuery + Conversational Analytics demo:** Seed your BigQuery table once with `python3 seed_bigquery.py --project <YOUR_PROJECT> --dataset adk_logs --table agent_events`, verify `geminidataanalytics.googleapis.com` is enabled, and toggle **Use Demo / Synthetic Mode** **OFF**.
3. **Set browser zoom to 90%–100%** on a widescreen (`1440px+`) display so the 5 top-level KPI cards and dual-column Plotly charts align cleanly without wrapping.

---

### Demo Narrative Arc & Talk Track

#### Opening Hook (1 Minute) — *Why Agent Observability Differs from Traditional APM*
> *"Traditional APM tools tell you whether an HTTP endpoint returned `200 OK`. They cannot tell you whether your multi-agent system spent 14 turns ping-ponging between two sub-agents, burned $12,000 re-sending the same 8,000-token system prompt, or caused users to abandon because tool timeouts pushed p95 latency past 8 seconds. This dashboard turns raw Google ADK telemetry in BigQuery into a single pane of glass for Engineering, SRE, and FinOps."*

Point to the **5 Executive KPI Cards** across the top (`Total Sessions`, `Est. Total Spend`, `p95 Latency`, `SLA Uptime`, `Loop Sessions`).

---

#### Act 1: Catching Invisible Multi-Agent Routing Bugs (Tab 1 — `🔀 Architectural Routing`, 3 Mins)
- **What to show:**
  1. Point out **Cycles per Session Rate** and **Handoff Symmetrical Ratio** — explain that in production ADK systems, ambiguous handoff instructions cause sub-agents to bounce tasks back and forth.
  2. Hover over the **Interactive Sankey Diagram** between `Customer_Support_Agent` and `Billing_Finance_Agent` to highlight ping-pong loops.
  3. Scroll to **Dead-End Agent Analysis** and call out `DeadEnd_Auditor_Agent` — an agent receiving handoffs that never returns control to the orchestrator.
- **Takeaway:** *"Without graph-level handoff telemetry in BigQuery, routing regressions hide behind 200 OK responses while quietly multiplying latency and token cost."*

---

#### Act 2: Diagnosing Tail Latency & Prompt Bloat (Tab 2 — `⚡ Performance & Latency`, 2.5 Mins)
- **What to show:**
  1. Compare **p50** vs. **p95 / p99 Turn Latency** — show why averages mask tail-latency pain.
  2. Point to **TTFT vs. Prompt Token Length Correlation (with OLS trendline)** — explain how prefill time scales linearly with context window size across Gemini models.
  3. Show **Successful vs. Timeout/Error Tool Latency Comparison** (boxplot) — demonstrate that outliers aren't always the LLM; downstream tool timeouts (`TOOL_TIMEOUT`) dominate tail latency.
- **Takeaway:** *"Engineers immediately see whether to optimize prompt size, switch to Gemini Flash, or fix a slow downstream tool."*

---

#### Act 3: FinOps & Token Efficiency (Tab 3 — `💰 Financial & Tokens`, 2.5 Mins)
- **What to show:**
  1. Show the **Prompt-to-Completion Ratio** metric card (typically heavily prompt-skewed in agentic workloads).
  2. Highlight the **Token Context Payload Allocation Breakdown** donut chart (`Static System Prompt` + `Conversation History` vs. `User Input Turn`).
  3. Walk through the **Daily Token Cost Trend by Agent Model** and **Agent Efficiency Table** to pinpoint which agent consumes the most tokens per completed turn.
- **Takeaway:** *"Over 90% of agentic token spend is re-reading static instructions and growing conversation history—making context engineering and caching the highest-leverage FinOps wins."*

---

#### Act 4: Reliability & User Drop-Off (Tab 4 — `🛡️ Operational Reliability`, 2 Mins)
- **What to show:**
  1. Highlight **System SLA Uptime**, **Total Execution Errors**, and **Session Abandonments**.
  2. Show **Session Abandonment Latency Threshold** — correlate user drop-offs directly to turn-latency spikes.
  3. Scroll to **Top Tool Exception Messages & Taxonomy** (`TOOL_TIMEOUT`, `RATE_LIMIT`, `INVALID_ARGS`, `AUTH_FAILURE`, `CONTEXT_EXCEEDED`).
- **Takeaway:** *"SREs get actionable root-cause taxonomies instead of digging through raw JSON logs."*

---

#### Act 5: Proactive Optimization & Capacity Planning (Tab 5 — `📈 Scaling & Predictions`, 2 Mins)
- **What to show:**
  1. Call out **Estimated Monthly Cache Savings** and **Cache Eligible Token Ratio** — show the immediate ROI of enabling **Vertex AI / Gemini Context Caching** on large repeated system prefixes.
  2. Show **History Growth Latency Slope** — explain why summarizing or windowing conversation history after turn 10 keeps latency flat.
  3. Show the **6-Month Projected Token Volume Forecast** for executive budget planning.

---

#### Act 6: Conversational Analytics & SQL Self-Service (Tab 6 — `💬 Conversations`, 2–3 Mins)
- **What to show (Live BigQuery Mode):**
  1. Click one of the **Quick Analytic Prompts** (e.g., **⏱️ TTFT & Latency Analysis** or **💰 Token Expenditure**).
  2. Expand **🧠 View Agent Chain-of-Thought Reasoning Steps** to show transparency.
  3. Highlight the auto-rendered **Vega-Lite chart**, **Result Table**, and **Generated BigQuery SQL**.
  4. Click **▶️ Load Generated SQL into Query Workbench Below** and run it — then show the **📥 Download Results as CSV** button.
- **What to show (Demo Mode / No Live BQ):**
  1. Scroll directly to **💻 BigQuery Free-Form Query Workbench**.
  2. Select starter template **`2. TTFT & Turn Latency Averages by Agent`** and click **▶️ Execute SQL Query** — DuckDB runs the query live in milliseconds against the synthetic dataset.
- **Takeaway:** *"Executives and PMs ask questions in plain English via Gemini Data Analytics, while Data Engineers can inspect, customize, and export the exact BigQuery SQL in one click."*

---

## Part 3: Common Audience Questions & Answers

| Question | Suggested Answer |
| :--- | :--- |
| **How does my ADK agent populate BigQuery?** | Enable the Google ADK **BigQuery Agent Analytics Plugin** (or stream OpenTelemetry spans to BigQuery). This dashboard's `_normalize_adk_schema()` automatically parses native ADK nested JSON columns (`latency_ms`, `attributes`, `content`) as well as flat tables. |
| **Does it require creating a custom Gemini Data Agent first?** | No. When `CA_DATA_AGENT_ID` is left blank, Tab 6 automatically uses **inline BigQuery table context** (`inline_context`) targeting your configured `GCP_PROJECT.BQ_DATASET.BQ_TABLE`. If you already have a curated Published Data Agent, simply supply its ID in `./deploy.sh` or the Tab 6 expander. |
| **How are credentials secured?** | Zero secrets are stored in Git. `./deploy.sh` prompts for the dashboard password silently, salts and SHA-256 hashes it locally, and passes only the hash to Cloud Run. BigQuery and Gemini Data Analytics authenticate via Cloud Run's IAM service account (ADC)—no JSON service account keys required. |
| **Can we lock this down to internal users only?** | Yes! During `./deploy.sh`, answer `n` to public URL access (`--no-allow-unauthenticated`) and place the service behind **Cloud IAP** or **Cloud Load Balancing**, or use `APP_AUTH_MODE=email_domain` / `password`. |
| **Can we use our own BigQuery table name or schema?** | Yes. Configure `BQ_DATASET` and `BQ_TABLE` during `./deploy.sh` or override them dynamically in the left sidebar. The schema normalizer auto-detects timestamp columns and maps common aliases (`agent`/`agent_name`, `session_id`/`conversation_id`, nested `usage_metadata`). |
