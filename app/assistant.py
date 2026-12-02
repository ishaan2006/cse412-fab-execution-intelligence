"""Natural-language assistant: an LLM that answers with the three Phase 2 tools.

Works with any OpenAI-compatible endpoint. Defaults to NVIDIA NIM, which the
Phase 2 agent used. Set LLM_API_KEY (or NVIDIA_API_KEY) to enable it.
"""
import json
import os

from analytics import compute_fab_kpi, execute_sql_query, get_database_schema
from db import friendly_error

API_KEY = os.environ.get("LLM_API_KEY") or os.environ.get("NVIDIA_API_KEY")
BASE_URL = os.environ.get("LLM_BASE_URL", "https://integrate.api.nvidia.com/v1")
MODEL = os.environ.get("LLM_MODEL", "nvidia/nemotron-3-ultra-550b-a55b")
MAX_TOOL_ROUNDS = 6

SYSTEM_PROMPT = """You are the Fab Execution Intelligence assistant for a two-stage semiconductor
factory simulation stored in PostgreSQL. Tables:
- simulation_runs(run_id PK, configuration_name, total_duration, loaded_at)
- machines(machine_id PK, stage_number 1|2, machine_type A-G)
- machine_state_events(event_id PK, run_id FK, machine_id FK, source_row, timestamp_start,
  timestamp_end, phase, duration, step_code, processing_time, transport_time)
  phase is one of idle, loading, busy_1..busy_6, unloading, transporting, setup.
  step_code/processing_time are set only for busy_N; transport_time only for transporting.
  Times are logical simulation time units, not calendar time.
- buffer_transitions(buffer_id PK, event_id UNIQUE FK, input_tokens text[], output_tokens jsonb)
Utilization = busy time / (max(timestamp_end) - min(timestamp_start)) for that machine in that run.
Use compute_fab_kpi for utilization or idle questions about one machine in one run.
Use execute_sql_query (read-only, one SELECT) for everything else, and get_database_schema
when you need column or constraint details. Never invent numbers: every figure must come
from a tool result. Answer directly and concisely with the numbers, and say which run and
machines they refer to. If a question cannot be answered from this database, say so."""

TOOLS_SPEC = [
    {"type": "function", "function": {
        "name": "get_database_schema",
        "description": "Columns, data types, nullability, keys and CHECK constraints of the tables.",
        "parameters": {"type": "object", "properties": {
            "table_name": {"type": "string", "description": "Optional single table name"}}}}},
    {"type": "function", "function": {
        "name": "execute_sql_query",
        "description": "Run one read-only PostgreSQL SELECT (or WITH) query and return rows (max 500).",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "A single SELECT statement"}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "compute_fab_kpi",
        "description": "Busy time, idle time, observed span and utilization % for one machine in one run.",
        "parameters": {"type": "object", "properties": {
            "machine_id": {"type": "string", "description": "e.g. c1, c2, a1"},
            "run_id": {"type": "string", "description": "e.g. 12-18-6-1541"}},
            "required": ["machine_id", "run_id"]}}},
]


def call_tool(name, args):
    try:
        if name == "get_database_schema":
            return get_database_schema(args.get("table_name"))
        if name == "execute_sql_query":
            return execute_sql_query(args.get("query", ""))
        if name == "compute_fab_kpi":
            return compute_fab_kpi(args.get("machine_id", ""), args.get("run_id", ""))
        return {"error": f"Unknown tool {name}"}
    except Exception as exc:  # report database errors back to the model
        return {"error": friendly_error(exc)}


def enabled():
    return bool(API_KEY)


def ask(history, question):
    """Answer one question. history is a list of {role, content} turns.

    Returns (answer_text, trace) where trace lists every tool call and result.
    """
    from openai import OpenAI

    client = OpenAI(base_url=BASE_URL, api_key=API_KEY, timeout=90)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += [{"role": h["role"], "content": h["content"]} for h in history[-8:]]
    messages.append({"role": "user", "content": question})
    trace = []
    for _ in range(MAX_TOOL_ROUNDS):
        resp = client.chat.completions.create(
            model=MODEL, messages=messages, tools=TOOLS_SPEC, tool_choice="auto", temperature=0)
        msg = resp.choices[0].message
        if not msg.tool_calls:
            return (msg.content or "").strip(), trace
        messages.append({"role": "assistant", "content": msg.content or "",
                         "tool_calls": [tc.model_dump() for tc in msg.tool_calls]})
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            result = call_tool(tc.function.name, args)
            trace.append({"tool": tc.function.name, "args": args, "result": result})
            messages.append({"role": "tool", "tool_call_id": tc.id,
                             "content": json.dumps(result, default=str)[:20000]})
    return "I stopped after too many tool calls without a final answer. Try a narrower question.", trace
