# AI Agent Observability & FinOps Platform (ADK + BigQuery + Cloud Run)

A production-ready **Streamlit observability, reliability, and FinOps dashboard** for multi-agent AI systems built with Google's **Agent Development Kit (ADK)**, **Google BigQuery**, **Gemini Data Analytics (Conversational Analytics API)**, and **Google Cloud Run**.

Deploy to your own Google Cloud project in under 5 minutes using the interactive `./deploy.sh` wizard—complete with built-in synthetic demo data, native ADK BigQuery JSON auto-normalization, DuckDB local SQL fallback, and environment-driven authentication with zero hardcoded secrets.

---

## Architecture Overview

```mermaid
flowchart LR
    ADK["ADK Multi-Agent System<br/>(BigQuery Analytics Plugin / OTel)"] -->|Streaming Telemetry| BQ["Google BigQuery<br/>adk_logs.agent_events"]
    Mock["Synthetic Telemetry Generator<br/>(mock_generator.py / seed_bigquery.py)"] -.->|Demo Mode or Optional Seed| BQ

    subgraph CloudRun["Google Cloud Run (Streamlit App)"]
        Auth["auth.py<br/>Salted SHA-256 / Domain Auth Gate"]
        UI["app.py<br/>6-Tab Observability & FinOps UI"]
        Conn["bq_connector.py<br/>ADK Schema Normalizer + Analytics"]
        Duck["DuckDB Local SQL Engine<br/>(Demo Mode Workbench)"]
    end

    User["Engineer / SRE / FinOps User"] --> Auth --> UI
    UI --> Conn
    Conn -->|ADC / BigQuery API| BQ
    Conn -->|DataChatServiceClient| GDA["Gemini Data Analytics API<br/>(Published Agent or Inline BQ)"]
    GDA --> BQ
    UI -.->|Demo Mode SQL| Duck
```

### Key Capabilities
- **6 Dedicated Observability & FinOps Tabs:** Architectural Routing (Sankey & loop detection), Performance & Latency (TTFT OLS regression & percentiles), Financial & Tokens (cost & context payload breakdown), Operational Reliability (SLA & abandonment taxonomy), Scaling & Predictions (Gemini Prompt Caching ROI & 6-month forecast), and Conversations & Free-Form SQL Workbench.
- **Native ADK + Flat Schema Auto-Mapper:** Automatically unpacks Google ADK BigQuery Agent Analytics nested JSON columns (`latency_ms`, `attributes.usage_metadata`, `content.from_agent` / `to_agent`) AND works out-of-the-box with flat telemetry schemas.
- **Zero-Setup Conversational Analytics (Tab 6):** Integrates with `google-cloud-geminidataanalytics` (`DataChatServiceClient`) using either a pre-published Data Agent ID or automatic **inline BigQuery table context**—returning text insights, chain-of-thought reasoning, Vega-Lite charts, result tables, and inspectable SQL.
- **Zero Hardcoded Secrets:** All project IDs, dataset/table targets, and login credentials are supplied at deploy time via `./deploy.sh` (with salted SHA-256 password hashing) or a git-ignored local `.env` file.

---

## Screenshots

### Authentication Gate
![Login Screen](docs/screenshots/00_login.png)

### Tab 1 — Architectural Routing & Loop Analysis
*Sankey agent handoff flow, ping-pong cycle detection, dead-end agent discovery, and session turn-depth distribution.*
![Tab 1: Architectural Routing](docs/screenshots/01_architectural_routing.png)

### Tab 2 — Performance & Latency Observability
*p50/p95/p99 latency KPIs, TTFT vs. prompt token OLS correlation, per-agent latency decomposition, and execution-status boxplots.*
![Tab 2: Performance and Latency](docs/screenshots/02_performance_latency.png)

### Tab 3 — Financial & Token Efficiency Insights
*Cumulative LLM spend, prompt-to-completion ratio, context window payload allocation, daily model token trends, and per-agent efficiency.*
![Tab 3: Financial and Tokens](docs/screenshots/03_financial_tokens.png)

### Tab 4 — Operational & System Reliability
*System SLA uptime, per-agent error breakdown, session abandonment vs. turn latency correlation, and tool exception taxonomy.*
![Tab 4: Operational Reliability](docs/screenshots/04_operational_reliability.png)

### Tab 5 — Optimization & Scaling Predictions
*Gemini Prompt Caching ROI estimator, history-growth latency slope across turns, and 6-month projected token scaling forecast.*
![Tab 5: Scaling and Predictions](docs/screenshots/05_scaling_predictions.png)

### Tab 6 — Conversational Analytics & Free-Form SQL Workbench
*Gemini Data Analytics natural-language chat paired with a live BigQuery / DuckDB free-form SQL editor and CSV exporter.*
![Tab 6: Conversations and SQL Workbench](docs/screenshots/06_conversations_sql.png)

---

## Prerequisites

1. **Google Cloud Project** with billing enabled.
2. **Google Cloud CLI (`gcloud`)** authenticated to your GCP account:
   ```bash
   gcloud auth login
   gcloud auth application-default login
   ```
3. **IAM Permissions** for the deployer to enable APIs, deploy Cloud Run services, and assign IAM roles (`roles/run.admin`, `roles/cloudbuild.builds.editor`, `roles/iam.serviceAccountUser`, `roles/bigquery.admin` or `roles/bigquery.dataEditor`).
4. **Python 3.11+** (only needed if running locally or seeding BigQuery with `seed_bigquery.py`).

---

## Quick Start: Deploy to Your Own GCP Project (Cloud Run)

Clone the repository and run the interactive deployment wizard:

```bash
git clone https://github.com/jmehta99/adk-agent-observability-demo.git
cd adk-agent-observability-demo
./deploy.sh
```

The interactive `./deploy.sh` helper will walk you through every required configuration attribute:
1. **GCP Project ID**, **Region** (default `us-central1`), and **Cloud Run Service Name**.
2. **BigQuery Dataset** (default `adk_logs`), **BigQuery Table** (default `agent_events`), and whether to start in **Demo Mode** by default.
3. **Optional Published Gemini Data Analytics Agent ID** (press Enter to leave blank for zero-setup inline BigQuery table mode).
4. **Dashboard Authentication:**
   - **Username & Password (recommended):** Prompts silently for your password, generates a random 16-byte salt, and passes only `APP_PASSWORD_SALT` + `APP_PASSWORD_HASH` (SHA-256) to Cloud Run—plaintext passwords are never stored in Git or Cloud Run env vars.
   - **Corporate Email Domain Allowlist** (`email_domain`): Restricts login to specified domains/emails.
   - **Disabled** (`disabled`): For Cloud IAP / private ingress deployments only.
5. **Automated GCP Setup:** Optionally enables required APIs (`run`, `cloudbuild`, `artifactregistry`, `bigquery`, `geminidataanalytics`), grants the Cloud Run runtime service account `roles/bigquery.dataViewer`, `roles/bigquery.jobUser`, and `roles/geminidataanalytics.dataAgentUser`, and optionally seeds BigQuery with synthetic telemetry.

---

## Configuration Reference & Placeholders

All runtime settings are controlled via environment variables. See [`.env.example`](.env.example) for a complete template with safe placeholders.

> **Security Notice:** Never commit `.env`, plaintext passwords, or service account JSON keys to Git. `.gitignore` and `.gcloudignore` automatically block `.env` and `*.json` credential files.

| Variable | Default / Placeholder | Required | Description |
| :--- | :--- | :---: | :--- |
| `GCP_PROJECT` | `acme-prod-gcp` | Live Mode | Target GCP Project ID hosting BigQuery & Gemini Data Analytics. |
| `BQ_DATASET` | `adk_logs` | No | BigQuery dataset containing ADK telemetry logs. |
| `BQ_TABLE` | `agent_events` | No | BigQuery table name containing agent events. |
| `DEMO_MODE_DEFAULT` | `true` | No | Initial state of sidebar **Use Demo / Synthetic Mode** toggle (`true`/`false`). |
| `CA_DATA_AGENT_ID` | *(blank)* | No | Optional published Gemini Data Analytics Data Agent ID. Leave blank for automatic inline BigQuery mode. |
| `CA_LOCATION` | `global` | No | Gemini Data Analytics API location (`global`). |
| `APP_AUTH_MODE` | `password` | Yes | Login mode: `password` (recommended), `email_domain`, or `disabled`. |
| `APP_USERNAME` | `REPLACE_WITH_YOUR_USERNAME` | Password Mode | Dashboard login username. |
| `APP_PASSWORD` | `REPLACE_WITH_YOUR_PASSWORD` | Local Dev Only | Plaintext password for local `.env` or Cloud Run Secret Manager mount. |
| `APP_PASSWORD_SALT` | *(auto-generated)* | Cloud Run | Random hex salt generated automatically by `./deploy.sh`. |
| `APP_PASSWORD_HASH` | *(auto-generated)* | Cloud Run | Salted SHA-256 digest generated automatically by `./deploy.sh` (overrides `APP_PASSWORD`). |
| `ALLOWED_EMAIL_DOMAINS` | `acme.example.com` | Domain Mode | Comma-separated email domains allowed when `APP_AUTH_MODE=email_domain`. |
| `ALLOWED_EMAILS` | *(blank)* | Domain Mode | Optional comma-separated explicit email allowlist. |

---

## Running Locally

1. Create a virtual environment and install dependencies:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Copy the environment template and update placeholders with your own values:
   ```bash
   cp .env.example .env
   # Edit .env: set APP_USERNAME, APP_PASSWORD, and optionally GCP_PROJECT
   ```
3. Launch Streamlit:
   ```bash
   streamlit run app.py
   ```
4. Open `http://localhost:8501` and sign in with the credentials from your `.env` file.

---

## Connecting Live BigQuery Data

### Option A: Seed BigQuery with Synthetic ADK Telemetry (Fastest for Demos)
Populate your own project's BigQuery dataset and table with 320 synthetic multi-agent sessions (both native ADK JSON and flat columns):

```bash
python3 seed_bigquery.py \
  --project acme-prod-gcp \
  --dataset adk_logs \
  --table agent_events \
  --days 30 \
  --sessions 320
```

Then toggle **Use Demo / Synthetic Mode** **OFF** in the dashboard sidebar to query live BigQuery across all 6 tabs (including Tab 6 Gemini Data Analytics).

### Option B: Create Schema via BigQuery SQL DDL
Run [`bigquery_schema.sql`](bigquery_schema.sql) in the BigQuery Console or via CLI to initialize the partitioned/clustered table and analytical views (`v_session_routing`, `v_daily_cost_summary`):

```bash
bq query --project_id=acme-prod-gcp --use_legacy_sql=false < bigquery_schema.sql
```

### Option C: Point to an Existing ADK Agent Telemetry Table
If you already run Google ADK agents with the **BigQuery Agent Analytics Plugin**, simply enter your existing `GCP_PROJECT`, `BQ_DATASET`, and `BQ_TABLE` during `./deploy.sh` (or in the sidebar). `bq_connector.py` automatically detects timestamp columns and extracts metrics from ADK's `latency_ms`, `attributes`, and `content` JSON columns.

---

## How to Demo

See **[`HOW_TO_DEMO.md`](HOW_TO_DEMO.md)** for:
- Complete operator walkthrough of every control and tab
- A structured **15-minute live customer/executive demo script** covering all 6 tabs
- Pre-demo checklist and answers to common audience technical/security questions

---

## Repository Structure

```text
.
├── .env.example           # Placeholder environment variables (copy to .env locally)
├── .gcloudignore          # Keeps secrets/docs out of Cloud Build uploads
├── .gitignore             # Blocks .env, credential JSONs, and virtualenvs
├── .streamlit/
│   └── config.toml        # Dark theme & Cloud Run server config
├── Dockerfile             # Python 3.11-slim container for Cloud Run
├── HOW_TO_DEMO.md         # Operator guide & 15-minute live demo playbook
├── README.md              # Project overview, screenshots, & deployment guide
├── app.py                 # 6-tab Streamlit dashboard & Query Workbench
├── auth.py                # Environment-driven authentication gate (no hardcoded secrets)
├── bigquery_schema.sql    # BigQuery DDL & analytical views (v_session_routing, v_daily_cost_summary)
├── bq_connector.py        # BigQuery ADC connector, ADK JSON normalizer, & Gemini Data Analytics client
├── deploy.sh              # Interactive GCP Cloud Run deployment wizard
├── docs/
│   └── screenshots/       # Dashboard UI screenshots for every tab
├── mock_generator.py      # Deterministic synthetic ADK telemetry generator
├── requirements.txt       # Python dependencies
├── seed_bigquery.py       # CLI utility to seed BigQuery with synthetic ADK logs
└── style.css              # Dark cyber glassmorphism CSS styling
```
