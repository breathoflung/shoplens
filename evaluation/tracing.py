"""
evaluation/tracing.py — Langfuse 全链路追踪
==========================================
包装 graph.ainvoke，捕获每个节点的输出并写入 Langfuse trace。
用法:
    from evaluation.tracing import trace_run
    result = await trace_run(state, context, langfuse_client, case_id)
"""

import time as _time
import json
import os

from langfuse import Langfuse
from app.agent.graph import graph
from app.agent.state import DataAgentState
from app.agent.context import DataAgentContext


def get_langfuse() -> Langfuse:
    """初始化 Langfuse 客户端（从环境变量读取配置）"""
    return Langfuse(
        public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
        secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
        host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
    )


async def trace_run(
    state: DataAgentState,
    context: DataAgentContext,
    langfuse: Langfuse,
    case_id: str,
) -> dict:
    """
    执行一次 Agent 调用，捕获逐节点 trace 并写入 Langfuse。
    
    返回: {
        "sql": str,          # 生成的 SQL
        "error": str | None, # 错误信息
        "trace": {           # 逐节点 trace
            "nodes": {...},
            "tools": [...],
        }
    }
    """
    t_start = _time.time()
    prev_ts = t_start
    nodes = {}
    final_state = {}

    try:
        async for event in graph.astream(
            input=state, context=context, stream_mode="custom"
        ):
            if isinstance(event, dict) and event.get("type") == "progress":
                step = event.get("step", "?")
                now = _time.time()
                nodes[step] = {
                    "latency_ms": int((now - prev_ts) * 1000),
                    "status": event.get("status", "?"),
                }
                prev_ts = now

        # 从最终的 graph state 取 SQL 和 error
        result_state = await graph.ainvoke(input=state, context=context)
        final_state = result_state
    except Exception as e:
        final_state = {"error": str(e)}

    sql = final_state.get("sql", "")
    error = final_state.get("error")

    # ── 写入 Langfuse trace ──
    trace = langfuse.start_observation(
        name=f"shoplens-{case_id}",
        trace_context={"metadata": {"case_id": case_id, "query": state["query"]}},
        input={"query": state["query"]},
        output={"sql": sql[:500], "error": error},
    )

    trace.update(
        metadata={
            "nodes": nodes,
            "total_latency_ms": int((_time.time() - t_start) * 1000),
        }
    )
    trace.end()

    return {
        "sql": sql,
        "error": error,
        "trace": {
            "nodes": nodes,
        },
    }
