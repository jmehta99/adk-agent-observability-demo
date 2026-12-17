import numpy as np
import pandas as pd
from datetime import datetime, timedelta, timezone
import random

def generate_mock_adk_logs(days=30, num_sessions=250):
    """
    Generates synthetic ADK (Agent Development Kit) observability telemetry logs
    mirroring production data structures in adk_logs.agent_events.
    """
    np.random.seed(42)
    random.seed(42)

    now = datetime.now(timezone.utc)
    start_date = now - timedelta(days=days)

    agents = [
        "Orchestrator_Agent",
        "Customer_Support_Agent",
        "Billing_Finance_Agent",
        "Technical_Support_Agent",
        "Database_Query_Agent",
        "DeadEnd_Auditor_Agent"  # Receives handoffs but rarely returns
    ]

    models = ["gemini-1.5-pro", "gemini-1.5-flash", "gemini-2.0-flash"]
    model_weights = [0.25, 0.45, 0.30]

    tools_pool = [
        "search_knowledge_base",
        "query_bigquery",
        "fetch_user_profile",
        "process_refund",
        "reset_password_api",
        "calculate_billing_projection",
        "verify_identity_mfa"
    ]

    error_types = [
        ("TOOL_TIMEOUT", "ToolTimeoutException: BigQuery query execution exceeded 30s SLA limit"),
        ("RATE_LIMIT", "ResourceExhausted: 429 Rate limit exceeded for model gemini-1.5-pro"),
        ("INVALID_ARGS", "InvalidArgumentException: Field 'account_number' must be a 10-digit integer"),
        ("AUTH_FAILURE", "PermissionDenied: Service Account lacks bigquery.jobs.create permission"),
        ("CONTEXT_EXCEEDED", "ContextWindowExceeded: Token count 131,072 exceeds max context depth")
    ]

    rows = []

    for s_idx in range(num_sessions):
        session_id = f"sess_{10000 + s_idx}"
        session_start = start_date + timedelta(
            seconds=random.randint(0, int(days * 86400))
        )
        
        # Decide if session contains recursive loop (routing anomaly)
        is_loop_session = (s_idx % 7 == 0)
        is_deadend_session = (s_idx % 11 == 0)
        is_abandoned_session = (s_idx % 9 == 0)

        num_turns = random.randint(3, 18) if not is_loop_session else random.randint(12, 28)
        
        current_agent = "Orchestrator_Agent"
        prev_agent = None

        for turn in range(1, num_turns + 1):
            timestamp = session_start + timedelta(seconds=turn * random.randint(3, 25))
            model = random.choices(models, weights=model_weights)[0]

            # Routing Logic & Handoffs
            if turn == 1:
                event_type = "INVOCATION_STARTED"
                current_agent = "Orchestrator_Agent"
            elif is_loop_session and turn > 3 and turn % 2 == 0:
                # Ping-pong loop between Support & Billing
                event_type = "HANDOFF"
                prev_agent = current_agent
                current_agent = "Customer_Support_Agent" if current_agent == "Billing_Finance_Agent" else "Billing_Finance_Agent"
            elif is_deadend_session and turn == num_turns - 1:
                event_type = "HANDOFF"
                prev_agent = current_agent
                current_agent = "DeadEnd_Auditor_Agent"
            else:
                event_type = random.choices(
                    ["INVOCATION_COMPLETED", "HANDOFF", "TOOL_CALL", "ERROR"],
                    weights=[0.55, 0.25, 0.15, 0.05]
                )[0]
                if event_type == "HANDOFF":
                    prev_agent = current_agent
                    available_next = [a for a in agents if a != current_agent]
                    current_agent = random.choice(available_next)

            # Token Calculations
            sys_prompt_tokens = random.randint(1800, 6500)
            history_tokens = turn * random.randint(450, 1200) # History grows with turn depth
            user_input_tokens = random.randint(80, 450)
            prompt_tokens = sys_prompt_tokens + history_tokens + user_input_tokens
            completion_tokens = random.randint(120, 1100)

            # Cache Eligibility (>10,000 prompt tokens)
            cached_tokens = int(prompt_tokens * 0.85) if prompt_tokens > 10000 else 0

            # Latencies
            # TTFT correlates with prompt token count
            ttft_ms = float(np.clip(180 + (prompt_tokens * 0.08) + np.random.normal(0, 40), 120, 2800))
            tool_ms = float(random.choice([0, 0, 150, 320, 1800, 4200])) if event_type in ["TOOL_CALL", "INVOCATION_COMPLETED"] else 0.0
            llm_inference_ms = float(np.clip(350 + (completion_tokens * 1.8) + np.random.normal(0, 100), 200, 8500))

            # Turn latency spike on abandoned or error turns
            if event_type == "ERROR" or (is_abandoned_session and turn == num_turns):
                turn_latency_ms = ttft_ms + tool_ms + llm_inference_ms + random.randint(3000, 12000)
                status = "TIMEOUT" if tool_ms > 3000 else ("ABANDONED" if is_abandoned_session else "FAILED")
                err_tuple = random.choice(error_types)
                error_code = err_tuple[0]
                error_message = err_tuple[1]
            else:
                turn_latency_ms = ttft_ms + tool_ms + llm_inference_ms
                status = "SUCCESS"
                error_code = None
                error_message = None

            tools_used = random.sample(tools_pool, k=random.randint(1, 2)) if event_type in ["TOOL_CALL", "INVOCATION_COMPLETED"] else []

            rows.append({
                "event_id": f"evt_{s_idx}_{turn}_{random.randint(100,999)}",
                "session_id": session_id,
                "turn_number": turn,
                "timestamp": timestamp,
                "agent_name": current_agent,
                "previous_agent": prev_agent,
                "event_type": event_type,
                "model_id": model,
                "turn_latency_ms": round(turn_latency_ms, 2),
                "ttft_ms": round(ttft_ms, 2),
                "tool_execution_ms": round(tool_ms, 2),
                "llm_inference_ms": round(llm_inference_ms, 2),
                "tokens_prompt": prompt_tokens,
                "tokens_completion": completion_tokens,
                "tokens_system_prompt": sys_prompt_tokens,
                "tokens_history": history_tokens,
                "tokens_cached_prefix": cached_tokens,
                "tools_called": tools_used,
                "error_code": error_code,
                "error_message": error_message,
                "status": status
            })

    df = pd.DataFrame(rows)
    return df
