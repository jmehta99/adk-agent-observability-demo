import json
import os
import uuid
import numpy as np
import pandas as pd
from mock_generator import generate_mock_adk_logs


class BigQueryAgentConnector:
    def __init__(
        self,
        project_id: str | None = None,
        dataset_id: str | None = None,
        table_id: str | None = None,
        use_mock: bool = True,
    ):
        self.project_id = (project_id if project_id is not None else os.environ.get("GCP_PROJECT", "")).strip()
        self.dataset_id = (dataset_id if dataset_id is not None else os.environ.get("BQ_DATASET", "adk_logs")).strip()
        self.table_id = (table_id if table_id is not None else os.environ.get("BQ_TABLE", "agent_events")).strip()
        self.use_mock = use_mock
        self._client = None
        self._cached_df = None
        self.auth_error = None
        self.last_query_error = None
        self.auth_user = None
        self.resolved_project = self.project_id or os.environ.get("GCP_PROJECT", "") or "your-gcp-project"

        if not self.use_mock:
            self.init_bigquery_client()

    def init_bigquery_client(self):
        """Initializes Google BigQuery client using Application Default Credentials (ADC)."""
        try:
            import google.auth
            from google.cloud import bigquery

            credentials, default_project = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )

            placeholder_projects = {"", "my-gcp-project", "my-gcp-project-123", "your-gcp-project", "acme-prod-gcp"}
            if not self.project_id or self.project_id in placeholder_projects:
                self.resolved_project = default_project if default_project else "unknown-project"
            else:
                self.resolved_project = self.project_id

            self._client = bigquery.Client(credentials=credentials, project=self.resolved_project)
            self.auth_user = getattr(credentials, "service_account_email", "ADC Identity")
            self.auth_error = None
        except Exception as e:
            self.auth_error = str(e)
            print(f"ADC Auth Warning: {e}. Falling back to demo mode.")
            self.use_mock = True

    def get_raw_events(self, days=30):
        """Fetches raw events dataframe from BigQuery via ADC or Mock generator."""
        self.last_query_error = None

        if self.use_mock or self._client is None:
            if self._cached_df is None:
                self._cached_df = generate_mock_adk_logs(days=days, num_sessions=320)
            return self._normalize_adk_schema(self._cached_df)

        full_table_ref = f"{self.resolved_project}.{self.dataset_id}.{self.table_id}"

        # Step 1: Probe table schema to find timestamp column
        time_col = None
        try:
            table_obj = self._client.get_table(full_table_ref)
            table_cols = [field.name.lower() for field in table_obj.schema]

            candidates = ["timestamp", "event_timestamp", "time", "created_at", "event_time", "log_time", "date"]
            for cand in candidates:
                if cand in table_cols:
                    time_col = cand
                    break
        except Exception as e:
            self.last_query_error = f"Cannot inspect table `{full_table_ref}`: {str(e)}"
            return self._normalize_adk_schema(pd.DataFrame())

        # Step 2: Query table
        if time_col:
            query = f"""
            SELECT *
            FROM `{full_table_ref}`
            WHERE `{time_col}` >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {int(days)} DAY)
            ORDER BY `{time_col}` DESC
            LIMIT 10000
            """
        else:
            query = f"""
            SELECT *
            FROM `{full_table_ref}`
            LIMIT 5000
            """

        try:
            raw_df = self._client.query(query).to_dataframe()

            if raw_df.empty and time_col:
                fallback_query = f"""
                SELECT *
                FROM `{full_table_ref}`
                ORDER BY `{time_col}` DESC
                LIMIT 5000
                """
                raw_df = self._client.query(fallback_query).to_dataframe()

            if raw_df.empty:
                self.last_query_error = (
                    f"Table `{full_table_ref}` contains 0 rows in requested time window. "
                    "Displaying synthetic demo data for complete visualization."
                )
                raw_df = generate_mock_adk_logs(days=days, num_sessions=320)

            return self._normalize_adk_schema(raw_df)

        except Exception as e:
            self.last_query_error = (
                f"Notice: Live BigQuery table unavailable ({str(e)}). Displaying synthetic demo telemetry."
            )
            raw_df = generate_mock_adk_logs(days=days, num_sessions=320)
            return self._normalize_adk_schema(raw_df)

    def _parse_json_field(self, val):
        """Safely parses JSON fields whether returned as dict, list, or JSON string."""
        if isinstance(val, (dict, list)):
            return val
        if isinstance(val, str) and val.strip().startswith("{"):
            try:
                return json.loads(val)
            except Exception:
                return {}
        return {}

    def _normalize_adk_schema(self, df):
        """
        Flexible ADK Schema Auto-Mapper / Normalizer:
        Extracts nested JSON structures (latency_ms, attributes, content) from Google ADK telemetry format,
        coalesces agent identities, standardizes column names, and enforces numeric datatypes.
        """
        if df.empty:
            return pd.DataFrame(
                columns=[
                    "event_id",
                    "session_id",
                    "turn_number",
                    "timestamp",
                    "agent_name",
                    "previous_agent",
                    "event_type",
                    "model_id",
                    "turn_latency_ms",
                    "ttft_ms",
                    "tool_execution_ms",
                    "llm_inference_ms",
                    "tokens_prompt",
                    "tokens_completion",
                    "tokens_system_prompt",
                    "tokens_history",
                    "tokens_cached_prefix",
                    "tools_called",
                    "error_code",
                    "error_message",
                    "status",
                ]
            )

        renamed_df = df.copy()

        # Step 1: Coalesce agent identity across 'agent_name', 'agent', 'agent_id'
        if "agent_name" in renamed_df.columns:
            if "agent" in renamed_df.columns:
                renamed_df["agent_name"] = renamed_df["agent_name"].fillna(renamed_df["agent"])
            if "agent_id" in renamed_df.columns:
                renamed_df["agent_name"] = renamed_df["agent_name"].fillna(renamed_df["agent_id"])
        else:
            if "agent" in renamed_df.columns:
                renamed_df["agent_name"] = renamed_df["agent"]
            elif "agent_id" in renamed_df.columns:
                renamed_df["agent_name"] = renamed_df["agent_id"]

        renamed_df["agent_name"] = renamed_df["agent_name"].fillna("Unassigned_Agent")

        # Step 2: Map remaining standard column names if missing
        col_map = {
            "session_name": "session_id",
            "conversation_id": "session_id",
            "parent_agent": "previous_agent",
            "caller_agent": "previous_agent",
            "type": "event_type",
            "action_type": "event_type",
            "exception_message": "error_message",
            "state": "status",
        }

        renamed_df = renamed_df.rename(
            columns={k: v for k, v in col_map.items() if k in renamed_df.columns and v not in renamed_df.columns}
        )

        def _is_empty_val(val):
            if val is None:
                return True
            if isinstance(val, (list, tuple, np.ndarray)):
                return len(val) == 0
            if isinstance(val, str):
                return not val.strip()
            try:
                return pd.isnull(val)
            except Exception:
                return False

        # Step 3: Unpack nested JSON columns (latency_ms, attributes, content) if present
        def extract_adk_json(row):
            lat = self._parse_json_field(row.get("latency_ms"))
            attr = self._parse_json_field(row.get("attributes"))
            cnt = self._parse_json_field(row.get("content"))

            # Latency metrics
            turn_lat = row.get("turn_latency_ms")
            total_ms = float(turn_lat) if not _is_empty_val(turn_lat) else 0.0

            ttft = row.get("ttft_ms")
            ttft_ms = float(ttft) if not _is_empty_val(ttft) else 0.0

            if total_ms == 0.0 and isinstance(lat, dict):
                total_ms = float(lat.get("total_ms") or lat.get("turn_latency_ms") or lat.get("total") or 0.0)
            if ttft_ms == 0.0 and isinstance(lat, dict):
                ttft_ms = float(lat.get("time_to_first_token_ms") or lat.get("ttft_ms") or lat.get("ttft") or 0.0)

            # Model ID
            model_id = row.get("model_id")
            if _is_empty_val(model_id):
                if isinstance(attr, dict):
                    model_id = attr.get("model_version") or attr.get("model") or attr.get("model_name") or "gemini-2.5-flash"
                else:
                    model_id = "gemini-2.5-flash"

            # Token Usage Metrics
            tok_p = row.get("tokens_prompt")
            prompt_tokens = int(tok_p) if not _is_empty_val(tok_p) else 0

            tok_c = row.get("tokens_completion")
            completion_tokens = int(tok_c) if not _is_empty_val(tok_c) else 0

            tok_cached = row.get("tokens_cached_prefix")
            cached_tokens = int(tok_cached) if not _is_empty_val(tok_cached) else 0

            # Check usage_metadata in attributes
            if isinstance(attr, dict):
                usage = attr.get("usage_metadata") if isinstance(attr.get("usage_metadata"), dict) else {}
                if prompt_tokens == 0:
                    prompt_tokens = int(usage.get("prompt_token_count") or usage.get("prompt_tokens") or 0)
                if completion_tokens == 0:
                    completion_tokens = int(usage.get("candidates_token_count") or usage.get("completion_tokens") or 0)
                if cached_tokens == 0:
                    cached_tokens = int(usage.get("cached_content_token_count") or usage.get("cached_tokens") or 0)

            # Check usage in content JSON
            if isinstance(cnt, dict):
                usage_cnt = cnt.get("usage") if isinstance(cnt.get("usage"), dict) else {}
                if prompt_tokens == 0:
                    prompt_tokens = int(usage_cnt.get("prompt") or usage_cnt.get("prompt_tokens") or 0)
                if completion_tokens == 0:
                    completion_tokens = int(usage_cnt.get("completion") or usage_cnt.get("completion_tokens") or 0)

            # Previous Agent / Transfer Source & Target
            prev_agent = row.get("previous_agent")
            if _is_empty_val(prev_agent):
                if isinstance(cnt, dict):
                    prev_agent = cnt.get("from_agent")
                if _is_empty_val(prev_agent) and isinstance(attr, dict):
                    prev_agent = attr.get("root_agent_name") or attr.get("previous_agent")

            to_agent = cnt.get("to_agent") if isinstance(cnt, dict) else None

            # Tools called
            tool_called = row.get("tools_called")
            if _is_empty_val(tool_called):
                tool_called = row.get("tool_name")
            if _is_empty_val(tool_called) and isinstance(cnt, dict):
                tool_called = cnt.get("tool")

            return pd.Series(
                {
                    "_ext_turn_latency_ms": total_ms,
                    "_ext_ttft_ms": ttft_ms,
                    "_ext_model_id": model_id,
                    "_ext_tokens_prompt": prompt_tokens,
                    "_ext_tokens_completion": completion_tokens,
                    "_ext_tokens_cached_prefix": cached_tokens,
                    "_ext_previous_agent": prev_agent,
                    "_ext_to_agent": to_agent,
                    "_ext_tools_called": tool_called,
                }
            )

        extracted_df = renamed_df.apply(extract_adk_json, axis=1)

        # Merge extracted fields into renamed_df ONLY if missing or all 0/null
        for col, ext_col in [
            ("turn_latency_ms", "_ext_turn_latency_ms"),
            ("ttft_ms", "_ext_ttft_ms"),
            ("model_id", "_ext_model_id"),
            ("tokens_prompt", "_ext_tokens_prompt"),
            ("tokens_completion", "_ext_tokens_completion"),
            ("tokens_cached_prefix", "_ext_tokens_cached_prefix"),
            ("previous_agent", "_ext_previous_agent"),
            ("tools_called", "_ext_tools_called"),
        ]:
            if col not in renamed_df.columns:
                renamed_df[col] = extracted_df[ext_col]
            else:
                try:
                    is_all_null = renamed_df[col].isnull().all()
                except Exception:
                    is_all_null = False

                is_all_zero = pd.api.types.is_numeric_dtype(renamed_df[col]) and (renamed_df[col] == 0).all()

                if is_all_null or is_all_zero:
                    renamed_df[col] = extracted_df[ext_col]
                elif col == "previous_agent":
                    renamed_df[col] = renamed_df[col].fillna(extracted_df[ext_col])

        # Override agent_name with explicit transfer target (content.to_agent) on handoff events
        if "_ext_to_agent" in extracted_df.columns:
            to_agent_mask = extracted_df["_ext_to_agent"].notna() & (
                extracted_df["_ext_to_agent"].astype(str).str.strip() != ""
            )
            if to_agent_mask.any():
                renamed_df.loc[to_agent_mask, "agent_name"] = extracted_df.loc[to_agent_mask, "_ext_to_agent"]

        # Step 4: Compute session handoffs shift for missing previous_agent
        if "session_id" in renamed_df.columns and "timestamp" in renamed_df.columns:
            renamed_df = renamed_df.sort_values(["session_id", "timestamp"])
            shifted_prev = renamed_df.groupby("session_id")["agent_name"].shift(1)
            renamed_df["previous_agent"] = renamed_df["previous_agent"].fillna(shifted_prev)

        # Derive sequential per-session turn_number (1, 2, 3...) when missing or all-null
        has_turn_number = (
            "turn_number" in renamed_df.columns
            and not pd.to_numeric(renamed_df["turn_number"], errors="coerce").isnull().all()
        )
        if not has_turn_number and "session_id" in renamed_df.columns:
            if "timestamp" in renamed_df.columns:
                renamed_df = renamed_df.sort_values(["session_id", "timestamp"])
            if "event_type" in renamed_df.columns and (renamed_df["event_type"] == "LLM_REQUEST").any():
                renamed_df["turn_number"] = (
                    renamed_df.groupby("session_id")["event_type"]
                    .transform(lambda s: (s == "LLM_REQUEST").cumsum().clip(lower=1))
                )
            elif "event_type" in renamed_df.columns and (renamed_df["event_type"] == "LLM_RESPONSE").any():
                renamed_df["turn_number"] = (
                    renamed_df.groupby("session_id")["event_type"]
                    .transform(lambda s: (s == "LLM_RESPONSE").cumsum().clip(lower=1))
                )
            else:
                renamed_df["turn_number"] = renamed_df.groupby("session_id").cumcount() + 1

        # Enforce status values
        if "status" in renamed_df.columns:
            renamed_df["status"] = renamed_df["status"].replace({"OK": "SUCCESS"}).fillna("SUCCESS")
        else:
            renamed_df["status"] = "SUCCESS"

        # Enforce numeric types
        num_cols = {
            "turn_number": 1,
            "turn_latency_ms": 0.0,
            "ttft_ms": 0.0,
            "tool_execution_ms": 0.0,
            "llm_inference_ms": 0.0,
            "tokens_prompt": 0,
            "tokens_completion": 0,
            "tokens_system_prompt": 0,
            "tokens_history": 0,
            "tokens_cached_prefix": 0,
        }

        for col, default_val in num_cols.items():
            if col in renamed_df.columns:
                renamed_df[col] = pd.to_numeric(renamed_df[col], errors="coerce").fillna(default_val)
            else:
                renamed_df[col] = default_val

        non_num_defaults = {
            "previous_agent": None,
            "model_id": "gemini-2.5-flash",
            "error_code": None,
            "error_message": None,
        }

        for col, default_val in non_num_defaults.items():
            if col not in renamed_df.columns:
                renamed_df[col] = default_val

        return renamed_df

    # Domain 1: Architectural Routing & Loop Analysis
    def get_routing_metrics(self, df):
        """Calculates Handoff Symmetrical Ratio, Cycles, Path Depth, and Dead-End agents."""
        if df.empty or "agent_name" not in df.columns or "session_id" not in df.columns:
            return {
                "symmetrical_ratio": 0,
                "cycle_sessions_pct": 0,
                "avg_path_depth": 0,
                "total_sessions": 0,
                "dead_ends": {},
            }

        sessions = df.groupby("session_id")
        handoff_types = ["AGENT_TRANSFER", "HANDOFF"]
        handoffs_df = df[df["event_type"].isin(handoff_types)] if "event_type" in df.columns else df

        cycle_sessions = 0
        path_depths = []
        dead_end_counts = {}

        for _, group in sessions:
            ordered = group.sort_values("timestamp") if "timestamp" in group.columns else group
            sess_handoffs = (
                ordered[ordered["event_type"].isin(handoff_types)]
                if "event_type" in ordered.columns
                else pd.DataFrame()
            )

            if not sess_handoffs.empty:
                handoff_chain = []
                for _, h_row in sess_handoffs.iterrows():
                    src = h_row.get("previous_agent")
                    dst = h_row.get("agent_name")
                    if pd.notnull(src) and (not handoff_chain or handoff_chain[-1] != src):
                        handoff_chain.append(src)
                    if pd.notnull(dst):
                        handoff_chain.append(dst)

                path_depths.append(len(sess_handoffs))

                visited = set()
                has_cycle = False
                for agent in handoff_chain:
                    if agent in visited:
                        has_cycle = True
                        break
                    visited.add(agent)
                if has_cycle:
                    cycle_sessions += 1

                if len(handoff_chain) > 1 and handoff_chain[-1] != handoff_chain[0]:
                    last_agent = handoff_chain[-1]
                    dead_end_counts[last_agent] = dead_end_counts.get(last_agent, 0) + 1
            else:
                exec_events = (
                    ordered[~ordered["event_type"].isin(["AGENT_COMPLETED", "INVOCATION_COMPLETED", "AGENT_RESPONSE"])]
                    if "event_type" in ordered.columns
                    else ordered
                )
                raw_agents = exec_events["agent_name"].dropna().tolist()
                if not raw_agents:
                    continue
                dedup_agents = []
                for agent in raw_agents:
                    if not dedup_agents or dedup_agents[-1] != agent:
                        dedup_agents.append(agent)
                path_depths.append(max(0, len(dedup_agents) - 1))

                visited = set()
                has_cycle = False
                for agent in dedup_agents:
                    if agent in visited:
                        has_cycle = True
                        break
                    visited.add(agent)
                if has_cycle:
                    cycle_sessions += 1

        total_sessions = len(sessions)
        cycles_ratio = (cycle_sessions / total_sessions * 100) if total_sessions > 0 else 0
        avg_path_depth = np.mean(path_depths) if path_depths else 0

        transitions_pairs = []
        for i in range(len(handoffs_df)):
            row = handoffs_df.iloc[i]
            if pd.notnull(row.get("previous_agent")) and pd.notnull(row.get("agent_name")):
                transitions_pairs.append((row["previous_agent"], row["agent_name"]))

        transitions_set = set(transitions_pairs)
        sym_count = sum(1 for p1, p2 in transitions_pairs if (p2, p1) in transitions_set)
        sym_ratio = (sym_count / len(transitions_pairs) * 100) if transitions_pairs else 0

        return {
            "symmetrical_ratio": round(sym_ratio, 1),
            "cycle_sessions_pct": round(cycles_ratio, 1),
            "avg_path_depth": round(avg_path_depth, 2),
            "total_sessions": total_sessions,
            "dead_ends": dead_end_counts,
        }

    # Domain 2: Performance & Latency Metrics
    def get_latency_insights(self, df):
        """Calculates p50, p95, p99 latencies and TTFT vs Prompt Length correlation."""
        if df.empty or "turn_latency_ms" not in df.columns:
            return {"p50_latency": 0, "p95_latency": 0, "p99_latency": 0, "avg_ttft": 0, "status_latency": {}}

        latencies = df[df["turn_latency_ms"] > 0]["turn_latency_ms"].dropna()
        if len(latencies) == 0:
            latencies = df["turn_latency_ms"].dropna()

        p50 = np.percentile(latencies, 50) if len(latencies) > 0 else 0
        p95 = np.percentile(latencies, 95) if len(latencies) > 0 else 0
        p99 = np.percentile(latencies, 99) if len(latencies) > 0 else 0

        ttft = df[df["ttft_ms"] > 0]["ttft_ms"].dropna()
        avg_ttft = np.mean(ttft) if len(ttft) > 0 else 0
        status_latency = (
            df[df["turn_latency_ms"] > 0].groupby("status")["turn_latency_ms"].mean().to_dict()
            if "status" in df.columns
            else {}
        )

        return {
            "p50_latency": round(float(p50), 1),
            "p95_latency": round(float(p95), 1),
            "p99_latency": round(float(p99), 1),
            "avg_ttft": round(float(avg_ttft), 1),
            "status_latency": status_latency,
        }

    # Domain 3: Financial & Token Metrics
    def get_token_finops(self, df):
        """Calculates Daily Token Spend, System vs History payload ratios, Tokens/Turn."""
        if df.empty or "tokens_prompt" not in df.columns:
            return {
                "total_cost_usd": 0,
                "total_prompt_m": 0,
                "total_completion_m": 0,
                "prompt_comp_ratio": 0,
                "sys_pct": 0,
                "hist_pct": 0,
                "user_pct": 0,
                "agent_efficiency": pd.DataFrame(
                    columns=["agent_name", "total_tokens", "turns", "total_cost", "tokens_per_turn"]
                ),
            }

        pricing = {
            "gemini-1.5-pro": {"prompt": 3.50, "completion": 10.50},
            "gemini-1.5-flash": {"prompt": 0.075, "completion": 0.30},
            "gemini-2.0-flash": {"prompt": 0.10, "completion": 0.40},
            "gemini-2.5-flash": {"prompt": 0.075, "completion": 0.30},
        }

        def calc_row_cost(row):
            model = row.get("model_id", "gemini-2.5-flash")
            p_price = pricing.get(model, pricing["gemini-2.5-flash"])["prompt"]
            c_price = pricing.get(model, pricing["gemini-2.5-flash"])["completion"]

            p_tokens = float(row.get("tokens_prompt", 0) or 0)
            c_tokens = float(row.get("tokens_completion", 0) or 0)

            return (p_tokens * p_price + c_tokens * c_price) / 1000000.0

        df_copy = df.copy()
        df_copy["cost_usd"] = df_copy.apply(calc_row_cost, axis=1)

        total_prompt = df_copy["tokens_prompt"].sum()
        total_completion = df_copy["tokens_completion"].sum()
        total_cost = df_copy["cost_usd"].sum()

        prompt_comp_ratio = round(total_prompt / total_completion, 2) if total_completion > 0 else 0

        sys_tokens = df_copy["tokens_system_prompt"].sum() if "tokens_system_prompt" in df_copy.columns else 0
        hist_tokens = df_copy["tokens_history"].sum() if "tokens_history" in df_copy.columns else 0
        user_tokens = max(0, total_prompt - (sys_tokens + hist_tokens))

        if "agent_name" in df_copy.columns:
            agent_efficiency = df_copy.groupby("agent_name").agg(
                total_tokens=("tokens_prompt", "sum"),
                turns=("agent_name", "count"),
                total_cost=("cost_usd", "sum"),
            )
            agent_efficiency["tokens_per_turn"] = agent_efficiency["total_tokens"] / agent_efficiency["turns"]
            agent_eff_df = agent_efficiency.reset_index()
        else:
            agent_eff_df = pd.DataFrame(
                columns=["agent_name", "total_tokens", "turns", "total_cost", "tokens_per_turn"]
            )

        return {
            "total_cost_usd": round(total_cost, 4),
            "total_prompt_m": round(total_prompt / 1e6, 4),
            "total_completion_m": round(total_completion / 1e6, 4),
            "prompt_comp_ratio": prompt_comp_ratio,
            "sys_pct": round(sys_tokens / total_prompt * 100, 1) if total_prompt > 0 else 0,
            "hist_pct": round(hist_tokens / total_prompt * 100, 1) if total_prompt > 0 else 0,
            "user_pct": round(user_tokens / total_prompt * 100, 1) if total_prompt > 0 else 0,
            "agent_efficiency": agent_eff_df,
        }

    # Domain 4: Operational Reliability Metrics
    def get_reliability_metrics(self, df):
        """Calculates SLA Uptime, Error rates per agent, and Session abandonment threshold."""
        if df.empty or "status" not in df.columns:
            return {"sla_uptime": 100.0, "total_errors": 0, "error_by_agent": {}, "error_by_code": {}}

        total_events = len(df)
        success_events = len(df[df["status"] == "SUCCESS"])
        sla_uptime = (success_events / total_events * 100) if total_events > 0 else 100.0

        error_df = df[df["status"] != "SUCCESS"]
        error_by_agent = (
            error_df.groupby("agent_name")["agent_name"].count().to_dict() if "agent_name" in error_df.columns else {}
        )
        error_by_code = (
            error_df.groupby("error_code")["error_code"].count().to_dict() if "error_code" in error_df.columns else {}
        )

        return {
            "sla_uptime": round(sla_uptime, 2),
            "total_errors": len(error_df),
            "error_by_agent": error_by_agent,
            "error_by_code": error_by_code,
        }

    # Domain 5: Optimization & Scaling Predictions
    def get_optimization_predictions(self, df, days=30):
        """Calculates Gemini Prompt Caching ROI & 6-Month Token Volume Forecast."""
        if df.empty or "tokens_prompt" not in df.columns:
            return {"monthly_savings_usd": 0, "cache_eligibility_pct": 0, "eligible_cached_tokens_m": 0}

        window_days = max(int(days or 30), 1)
        eligible_cached_tokens = df["tokens_cached_prefix"].sum() if "tokens_cached_prefix" in df.columns else 0
        estimated_monthly_savings = (eligible_cached_tokens / window_days * 30 / 1e6) * 0.0375

        total_prompt = df["tokens_prompt"].sum()
        cache_eligibility_pct = (
            (df[df["tokens_prompt"] > 1000]["tokens_prompt"].sum() / total_prompt * 100) if total_prompt > 0 else 0
        )

        return {
            "monthly_savings_usd": round(estimated_monthly_savings, 2),
            "cache_eligibility_pct": round(cache_eligibility_pct, 1),
            "eligible_cached_tokens_m": round(eligible_cached_tokens / 1e6, 2),
        }


class ConversationalAnalyticsAgent:
    """
    Wrapper around Google Cloud Gemini Data Analytics (`DataChatServiceClient`).

    Supports two modes automatically:
      1. Published Data Agent mode when `CA_DATA_AGENT_ID` (or `agent_id`) is configured.
      2. Zero-setup Inline BigQuery Table mode targeting `{project_id}.{dataset_id}.{table_id}`.
    """

    def __init__(
        self,
        project_id: str | None = None,
        agent_id: str | None = None,
        dataset_id: str | None = None,
        table_id: str | None = None,
        location: str | None = None,
    ):
        placeholder_projects = {"", "my-gcp-project", "my-gcp-project-123", "your-gcp-project", "unknown-project", "acme-prod-gcp"}
        resolved_env_project = os.environ.get("GCP_PROJECT", "").strip()
        if resolved_env_project in placeholder_projects:
            resolved_env_project = ""
        clean_project = (project_id or "").strip()
        if not clean_project or clean_project in placeholder_projects:
            clean_project = resolved_env_project

        self.project_id = clean_project
        self.agent_id = (agent_id if agent_id is not None else os.environ.get("CA_DATA_AGENT_ID", "")).strip()
        self.dataset_id = (dataset_id if dataset_id is not None else os.environ.get("BQ_DATASET", "adk_logs")).strip()
        self.table_id = (table_id if table_id is not None else os.environ.get("BQ_TABLE", "agent_events")).strip()
        self.location = (location if location is not None else os.environ.get("CA_LOCATION", "global")).strip()
        self.agent_resource = (
            f"projects/{self.project_id}/locations/{self.location}/dataAgents/{self.agent_id}"
            if self.agent_id and self.project_id
            else ""
        )
        self._client = None

    @property
    def uses_published_data_agent(self) -> bool:
        """Returns True when a published Gemini Data Analytics Data Agent ID is configured."""
        return bool(self.agent_id and self.project_id)

    def _get_client(self):
        if self._client is None:
            import google.auth
            from google.cloud import geminidataanalytics

            credentials, default_project = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
            if not self.project_id and default_project:
                self.project_id = default_project
                if self.agent_id:
                    self.agent_resource = (
                        f"projects/{self.project_id}/locations/{self.location}/dataAgents/{self.agent_id}"
                    )
            self._client = geminidataanalytics.DataChatServiceClient(credentials=credentials)
        return self._client

    def _build_chat_request(self, user_prompt: str, session_id: str, history: list | None = None):
        from google.api_core import exceptions as api_exceptions
        from google.cloud import geminidataanalytics as gda

        client = self._get_client()
        if not self.project_id:
            raise ValueError(
                "GCP Project ID is not configured. Set `GCP_PROJECT` in your environment or enter it in the sidebar."
            )

        parent = f"projects/{self.project_id}/locations/{self.location}"
        current_msg = gda.Message(user_message=gda.UserMessage(text=user_prompt))

        if self.uses_published_data_agent:
            conversation_name = f"{parent}/conversations/{session_id}"
            try:
                client.create_conversation(
                    request=gda.CreateConversationRequest(
                        parent=parent,
                        conversation_id=session_id,
                        conversation=gda.Conversation(agents=[self.agent_resource]),
                    )
                )
            except api_exceptions.AlreadyExists:
                pass
            except api_exceptions.PermissionDenied:
                conversation_name = None

            if conversation_name:
                return gda.ChatRequest(
                    parent=parent,
                    messages=[current_msg],
                    conversation_reference=gda.ConversationReference(
                        conversation=conversation_name,
                        data_agent_context=gda.DataAgentContext(data_agent=self.agent_resource),
                    ),
                )

            return gda.ChatRequest(
                parent=parent,
                messages=self._build_history_messages(history) + [current_msg],
                data_agent_context=gda.DataAgentContext(data_agent=self.agent_resource),
            )

        inline_context = gda.Context(
            system_instruction=(
                "You are an AI Agent Observability & FinOps analyst. Write accurate BigQuery Standard SQL "
                f"against `{self.project_id}.{self.dataset_id}.{self.table_id}` to answer user questions."
            ),
            datasource_references=gda.DatasourceReferences(
                bq=gda.BigQueryTableReferences(
                    table_references=[
                        gda.BigQueryTableReference(
                            project_id=self.project_id,
                            dataset_id=self.dataset_id,
                            table_id=self.table_id,
                        )
                    ]
                )
            ),
        )
        return gda.ChatRequest(
            parent=parent,
            messages=self._build_history_messages(history) + [current_msg],
            inline_context=inline_context,
        )

    @staticmethod
    def _build_history_messages(history: list | None) -> list:
        from google.cloud import geminidataanalytics as gda

        msgs = []
        for item in history or []:
            role = item.get("role")
            if role == "user" and item.get("content"):
                msgs.append(gda.Message(user_message=gda.UserMessage(text=item["content"])))
            elif role == "assistant":
                summary = (item.get("response") or {}).get("text_summary")
                if summary and not (item.get("response") or {}).get("error"):
                    msgs.append(
                        gda.Message(
                            system_message=gda.SystemMessage(
                                text=gda.TextMessage(
                                    parts=[summary],
                                    text_type=gda.TextMessage.TextType.FINAL_RESPONSE,
                                )
                            )
                        )
                    )
        return msgs

    @staticmethod
    def _format_thought(parts: list[str]) -> str:
        clean_parts = [p.strip() for p in parts if p and p.strip()]
        if not clean_parts:
            return ""
        if len(clean_parts) == 1:
            return clean_parts[0]
        header, body = clean_parts[0], "\n".join(clean_parts[1:])
        if header.lower() == "running a query":
            return f"**{header}**\n```sql\n{body}\n```"
        return f"**{header}**: {body}"

    def ask_data_agent(self, user_prompt: str, session_id: str = None, df_context=None, history: list | None = None):
        """
        Queries Gemini Data Analytics via DataChatServiceClient.
        Returns a structured dict with text_summary, generated_sql, generated_sqls,
        reasoning, vega_charts, data_tables, disambiguation_options, and error.
        Never fabricates fallback metrics if the API call fails.
        """
        del df_context  # Live Conversational Analytics queries BigQuery directly.

        if not session_id:
            session_id = f"session_adk_{uuid.uuid4().hex[:8]}"

        final_responses = []
        reasoning = []
        generated_sqls = []
        data_tables = []
        vega_charts = []
        followup_questions = []
        api_errors = []

        try:
            from google.protobuf.json_format import MessageToDict

            client = self._get_client()
            chat_request = self._build_chat_request(user_prompt, session_id=session_id, history=history)

            for resp in client.chat(request=chat_request, timeout=180):
                payload = MessageToDict(type(resp).pb(resp))
                sys_msg = payload.get("systemMessage")
                if not sys_msg:
                    continue

                if "error" in sys_msg:
                    err_obj = sys_msg["error"]
                    err_text = err_obj.get("text") or err_obj.get("message") or json.dumps(err_obj)
                    api_errors.append(err_text)

                text_msg = sys_msg.get("text")
                if text_msg and text_msg.get("parts"):
                    parts = text_msg["parts"]
                    text_type = text_msg.get("textType", "")
                    if text_type == "FINAL_RESPONSE":
                        joined = "".join(parts).strip()
                        if joined:
                            final_responses.append(joined)
                    elif text_type in {"THOUGHT", "PROGRESS"}:
                        formatted = self._format_thought(parts)
                        if formatted:
                            reasoning.append(formatted)
                    elif text_type in {"FOLLOWUP_QUESTIONS", "TEXT_TYPE_UNSPECIFIED", ""}:
                        for q in parts:
                            if q and q.strip():
                                followup_questions.append(q.strip())

                data_msg = sys_msg.get("data")
                if data_msg:
                    sql = data_msg.get("generatedSql")
                    if sql and sql.strip() and sql.strip() not in generated_sqls:
                        generated_sqls.append(sql.strip())
                    result_obj = data_msg.get("result")
                    if result_obj and isinstance(result_obj.get("data"), list):
                        data_tables.append(
                            {
                                "name": result_obj.get("name") or "Query Result",
                                "rows": result_obj.get("data", []),
                            }
                        )

                chart_msg = sys_msg.get("chart")
                if chart_msg:
                    vega_cfg = (chart_msg.get("result") or {}).get("vegaConfig")
                    if isinstance(vega_cfg, dict) and vega_cfg:
                        vega_charts.append(vega_cfg)

        except Exception as e:
            return {
                "session_id": session_id,
                "error": f"Failed to query Gemini Data Analytics (`DataChatServiceClient`): {e}",
                "text_summary": "",
                "generated_sql": "",
                "generated_sqls": [],
                "reasoning": reasoning,
                "vega_charts": [],
                "data_tables": [],
                "chart_payload": None,
                "disambiguation_options": [],
            }

        if api_errors and not final_responses:
            return {
                "session_id": session_id,
                "error": "; ".join(api_errors),
                "text_summary": "",
                "generated_sql": "\n\n".join(generated_sqls),
                "generated_sqls": generated_sqls,
                "reasoning": reasoning,
                "vega_charts": vega_charts,
                "data_tables": data_tables,
                "chart_payload": None,
                "disambiguation_options": followup_questions,
            }

        if not final_responses and not data_tables and not vega_charts:
            return {
                "session_id": session_id,
                "error": "Gemini Data Analytics returned an empty response.",
                "text_summary": "",
                "generated_sql": "\n\n".join(generated_sqls),
                "generated_sqls": generated_sqls,
                "reasoning": reasoning,
                "vega_charts": [],
                "data_tables": [],
                "chart_payload": None,
                "disambiguation_options": followup_questions,
            }

        return {
            "session_id": session_id,
            "error": "; ".join(api_errors) if api_errors else None,
            "text_summary": "\n\n".join(final_responses),
            "generated_sql": "\n\n".join(generated_sqls),
            "generated_sqls": generated_sqls,
            "reasoning": reasoning,
            "vega_charts": vega_charts,
            "data_tables": data_tables,
            "chart_payload": None,
            "disambiguation_options": followup_questions[:4],
        }
