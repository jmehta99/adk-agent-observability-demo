#!/usr/bin/env python3
"""
Seeds a Google Cloud BigQuery table with synthetic ADK Agent Observability telemetry.

Populates both native ADK JSON columns (`latency_ms`, `attributes`, `content`) and flat
analytical columns so Live BigQuery Mode, SQL Workbench templates, and Tab 6 Gemini Data
Analytics work immediately on a brand-new GCP project.

Usage:
    python3 seed_bigquery.py --project acme-prod-gcp --dataset adk_logs --table agent_events
"""

import argparse
import json
import uuid
import pandas as pd
from google.cloud import bigquery
from mock_generator import generate_mock_adk_logs


def build_hybrid_adk_dataframe(days: int = 30, num_sessions: int = 320) -> pd.DataFrame:
    df = generate_mock_adk_logs(days=days, num_sessions=num_sessions).copy()

    # Add native ADK BigQuery Agent Analytics Plugin columns alongside flat columns
    df["agent"] = df["agent_name"]
    df["invocation_id"] = [f"inv_{uuid.uuid4().hex[:10]}" for _ in range(len(df))]
    df["user_id"] = [f"demo_user_{i % 25:02d}" for i in range(len(df))]
    df["trace_id"] = [uuid.uuid4().hex for _ in range(len(df))]
    df["span_id"] = [uuid.uuid4().hex[:16] for _ in range(len(df))]
    df["parent_span_id"] = None
    df["is_truncated"] = False

    df["latency_ms"] = df.apply(
        lambda r: json.dumps(
            {
                "total_ms": float(r["turn_latency_ms"]),
                "time_to_first_token_ms": float(r["ttft_ms"]),
                "tool_execution_ms": float(r["tool_execution_ms"]),
                "llm_inference_ms": float(r["llm_inference_ms"]),
            }
        ),
        axis=1,
    )

    df["attributes"] = df.apply(
        lambda r: json.dumps(
            {
                "model_version": r["model_id"],
                "root_agent_name": r["previous_agent"] or "Orchestrator_Agent",
                "usage_metadata": {
                    "prompt_token_count": int(r["tokens_prompt"]),
                    "candidates_token_count": int(r["tokens_completion"]),
                    "cached_content_token_count": int(r["tokens_cached_prefix"]),
                },
            }
        ),
        axis=1,
    )

    df["content"] = df.apply(
        lambda r: json.dumps(
            {
                "from_agent": r["previous_agent"],
                "to_agent": r["agent_name"] if r["event_type"] == "HANDOFF" else None,
                "tools": list(r["tools_called"]) if isinstance(r["tools_called"], list) else [],
                "status": r["status"],
            }
        ),
        axis=1,
    )

    return df


def seed_table(project_id: str, dataset_id: str, table_id: str, location: str, days: int, sessions: int, write_disposition: str):
    client = bigquery.Client(project=project_id)

    dataset_ref = bigquery.Dataset(f"{project_id}.{dataset_id}")
    dataset_ref.location = location
    dataset_ref.description = "Agent Development Kit (ADK) Observability & FinOps Telemetry Logs"
    client.create_dataset(dataset_ref, exists_ok=True)
    print(f"[OK] Dataset ensured: {project_id}.{dataset_id} ({location})")

    df = build_hybrid_adk_dataframe(days=days, num_sessions=sessions)
    table_fqn = f"{project_id}.{dataset_id}.{table_id}"

    job_config = bigquery.LoadJobConfig(
        write_disposition=write_disposition,
        time_partitioning=bigquery.TimePartitioning(
            type_=bigquery.TimePartitioningType.DAY,
            field="timestamp",
        ),
        clustering_fields=["agent", "session_id", "event_type"],
        schema=[
            bigquery.SchemaField("timestamp", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("event_type", "STRING"),
            bigquery.SchemaField("agent", "STRING"),
            bigquery.SchemaField("session_id", "STRING"),
            bigquery.SchemaField("invocation_id", "STRING"),
            bigquery.SchemaField("user_id", "STRING"),
            bigquery.SchemaField("trace_id", "STRING"),
            bigquery.SchemaField("span_id", "STRING"),
            bigquery.SchemaField("parent_span_id", "STRING"),
            bigquery.SchemaField("content", "JSON"),
            bigquery.SchemaField("attributes", "JSON"),
            bigquery.SchemaField("latency_ms", "JSON"),
            bigquery.SchemaField("status", "STRING"),
            bigquery.SchemaField("error_message", "STRING"),
            bigquery.SchemaField("is_truncated", "BOOLEAN"),
            bigquery.SchemaField("event_id", "STRING"),
            bigquery.SchemaField("turn_number", "INT64"),
            bigquery.SchemaField("agent_name", "STRING"),
            bigquery.SchemaField("previous_agent", "STRING"),
            bigquery.SchemaField("model_id", "STRING"),
            bigquery.SchemaField("turn_latency_ms", "FLOAT64"),
            bigquery.SchemaField("ttft_ms", "FLOAT64"),
            bigquery.SchemaField("tool_execution_ms", "FLOAT64"),
            bigquery.SchemaField("llm_inference_ms", "FLOAT64"),
            bigquery.SchemaField("tokens_prompt", "INT64"),
            bigquery.SchemaField("tokens_completion", "INT64"),
            bigquery.SchemaField("tokens_system_prompt", "INT64"),
            bigquery.SchemaField("tokens_history", "INT64"),
            bigquery.SchemaField("tokens_cached_prefix", "INT64"),
            bigquery.SchemaField("tools_called", "STRING", mode="REPEATED"),
            bigquery.SchemaField("error_code", "STRING"),
        ],
    )

    print(f"[..] Loading {len(df):,} synthetic ADK telemetry rows into {table_fqn}...")
    load_job = client.load_table_from_dataframe(df, table_fqn, job_config=job_config)
    load_job.result()
    print(f"[OK] Successfully loaded {len(df):,} rows into {table_fqn}.")


def main():
    parser = argparse.ArgumentParser(description="Seed BigQuery with synthetic ADK observability logs.")
    parser.add_argument("--project", required=True, help="GCP Project ID (e.g., acme-prod-gcp)")
    parser.add_argument("--dataset", default="adk_logs", help="BigQuery Dataset name (default: adk_logs)")
    parser.add_argument("--table", default="agent_events", help="BigQuery Table name (default: agent_events)")
    parser.add_argument("--location", default="US", help="BigQuery Dataset location (default: US)")
    parser.add_argument("--days", type=int, default=30, help="Days of historical telemetry (default: 30)")
    parser.add_argument("--sessions", type=int, default=320, help="Number of synthetic sessions (default: 320)")
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Overwrite existing table rows (WRITE_TRUNCATE) instead of appending (WRITE_APPEND)",
    )
    args = parser.parse_args()

    disposition = (
        bigquery.WriteDisposition.WRITE_TRUNCATE
        if args.replace
        else bigquery.WriteDisposition.WRITE_APPEND
    )
    seed_table(
        project_id=args.project,
        dataset_id=args.dataset,
        table_id=args.table,
        location=args.location,
        days=args.days,
        sessions=args.sessions,
        write_disposition=disposition,
    )


if __name__ == "__main__":
    main()
