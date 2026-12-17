-- ==============================================================================
-- BigQuery DDL & Analytical Views for AI Agent Observability (ADK Telemetry)
-- ==============================================================================
-- Usage:
--   Replace `adk_logs` and `agent_events` if you use custom dataset/table names,
--   or run via `seed_bigquery.py` / `./deploy.sh` which parameterizes them for you.
--
-- Supports BOTH:
--   1. Native Google ADK BigQuery Agent Analytics Plugin schema (nested JSON)
--   2. Flat telemetry columns (also used by mock_generator.py & seed_bigquery.py)
-- ==============================================================================

CREATE SCHEMA IF NOT EXISTS `adk_logs`
OPTIONS(
  location = "US",
  description = "Agent Development Kit (ADK) Observability & FinOps Telemetry Logs"
);

-- Primary ADK Event Telemetry Table (Hybrid Native ADK JSON + Flat Analytics Columns)
CREATE TABLE IF NOT EXISTS `adk_logs.agent_events` (
  -- Native ADK BigQuery Agent Analytics Plugin Columns
  timestamp TIMESTAMP NOT NULL OPTIONS(description="UTC timestamp when the event occurred"),
  event_type STRING OPTIONS(description="LLM_REQUEST, LLM_RESPONSE, TOOL_CALL, TOOL_COMPLETED, AGENT_TRANSFER, HANDOFF, ERROR"),
  agent STRING OPTIONS(description="ADK agent name that emitted the event"),
  session_id STRING OPTIONS(description="Conversation session identifier"),
  invocation_id STRING OPTIONS(description="Single turn or invocation identifier"),
  user_id STRING OPTIONS(description="End-user identifier"),
  trace_id STRING OPTIONS(description="OpenTelemetry trace ID"),
  span_id STRING OPTIONS(description="OpenTelemetry span ID"),
  parent_span_id STRING OPTIONS(description="OpenTelemetry parent span ID"),
  content JSON OPTIONS(description="Event payload JSON (prompt, response, tool IO, from_agent/to_agent)"),
  attributes JSON OPTIONS(description="Metadata JSON (model_version, root_agent_name, usage_metadata)"),
  latency_ms JSON OPTIONS(description="Latency breakdown JSON (total_ms, time_to_first_token_ms)"),
  status STRING OPTIONS(description="Execution outcome: OK, SUCCESS, TIMEOUT, FAILED, ABANDONED"),
  error_message STRING OPTIONS(description="Detailed exception message when status != OK/SUCCESS"),
  is_truncated BOOLEAN OPTIONS(description="True if content payload was truncated"),

  -- Flat Convenience Columns (populated by synthetic seeder / ETL pipelines)
  event_id STRING,
  turn_number INT64,
  agent_name STRING,
  previous_agent STRING,
  model_id STRING,
  turn_latency_ms FLOAT64,
  ttft_ms FLOAT64,
  tool_execution_ms FLOAT64,
  llm_inference_ms FLOAT64,
  tokens_prompt INT64,
  tokens_completion INT64,
  tokens_system_prompt INT64,
  tokens_history INT64,
  tokens_cached_prefix INT64,
  tools_called ARRAY<STRING>,
  error_code STRING
)
PARTITION BY DATE(timestamp)
CLUSTER BY agent, session_id, event_type;

-- View 1: Session Handoff & Loop Analysis
CREATE OR REPLACE VIEW `adk_logs.v_session_routing` AS
SELECT
  session_id,
  COUNT(DISTINCT COALESCE(agent_name, agent)) AS distinct_agents_count,
  COUNTIF(event_type IN ('HANDOFF', 'AGENT_TRANSFER')) AS total_handoffs,
  COUNTIF(COALESCE(agent_name, agent) = previous_agent) AS self_loops,
  ARRAY_AGG(COALESCE(agent_name, agent) ORDER BY timestamp) AS transition_path,
  MAX(turn_number) AS total_turns,
  MIN(timestamp) AS session_start,
  MAX(timestamp) AS session_end
FROM `adk_logs.agent_events`
GROUP BY session_id;

-- View 2: Daily Token & Cost Summary
CREATE OR REPLACE VIEW `adk_logs.v_daily_cost_summary` AS
WITH normalized AS (
  SELECT
    DATE(timestamp) AS event_date,
    COALESCE(agent_name, agent, 'Unassigned_Agent') AS agent_name,
    COALESCE(model_id, JSON_VALUE(attributes, '$.model_version'), 'gemini-2.5-flash') AS model_id,
    COALESCE(tokens_prompt, SAFE_CAST(JSON_VALUE(attributes, '$.usage_metadata.prompt_token_count') AS INT64), 0) AS tokens_prompt,
    COALESCE(tokens_completion, SAFE_CAST(JSON_VALUE(attributes, '$.usage_metadata.candidates_token_count') AS INT64), 0) AS tokens_completion,
    COALESCE(tokens_system_prompt, 0) AS tokens_system_prompt,
    COALESCE(tokens_history, 0) AS tokens_history,
    COALESCE(tokens_cached_prefix, SAFE_CAST(JSON_VALUE(attributes, '$.usage_metadata.cached_content_token_count') AS INT64), 0) AS tokens_cached_prefix
  FROM `adk_logs.agent_events`
)
SELECT
  event_date,
  agent_name,
  model_id,
  SUM(tokens_prompt) AS total_prompt_tokens,
  SUM(tokens_completion) AS total_completion_tokens,
  SUM(tokens_system_prompt) AS total_system_prompt_tokens,
  SUM(tokens_history) AS total_history_tokens,
  SUM(tokens_cached_prefix) AS total_cached_tokens,
  SUM(
    CASE
      WHEN model_id LIKE '%pro%' THEN (tokens_prompt * 3.5 + tokens_completion * 10.5) / 1000000.0
      WHEN model_id LIKE '%2.0-flash%' THEN (tokens_prompt * 0.10 + tokens_completion * 0.40) / 1000000.0
      WHEN model_id LIKE '%flash%' THEN (tokens_prompt * 0.075 + tokens_completion * 0.30) / 1000000.0
      ELSE (tokens_prompt * 0.5 + tokens_completion * 1.5) / 1000000.0
    END
  ) AS estimated_cost_usd
FROM normalized
GROUP BY event_date, agent_name, model_id;
