"""
evaluation/run_eval_traced.py — 三层评测 (Langfuse trace + 规则诊断 + LLM 复盘)
================================================================================
用法: python -m evaluation.run_eval_traced
"""
import asyncio, json, os, time, sys
from pathlib import Path
from collections import defaultdict

# 确保项目根目录在 path 中
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

from app.agent.state import DataAgentState
from app.agent.context import DataAgentContext
from app.clients.embedding_client_manager import embedding_client_manager
from app.clients.es_client_manager import es_client_manager
from app.clients.mysql_client_manager import meta_mysql_client_manager, dw_mysql_client_manager
from app.clients.qdrant_client_manager import qdrant_client_manager
from app.repositories.es.value_es_repository import ValueESRepository
from app.repositories.mysql.dw.dw_mysql_repository import DWMySQLRepository
from app.repositories.mysql.meta.meta_mysql_repository import MetaMySQLRepository
from app.repositories.qdrant.column_qdrant_repository import ColumnQdrantRepository
from app.repositories.qdrant.metric_qdrant_repository import MetricQdrantRepository

from evaluation.test_suite import NL2SQL_TEST_SUITE
from evaluation.tracing import trace_run, get_langfuse
from evaluation.diagnostics import (
    score_schema_linking,
    score_sql_validity,
    score_exec_accuracy,
    score_rejection,
    extract_fields_from_sql,
)
from evaluation.llm_diagnose import diagnose as llm_diagnose


def compare_results(result_a, result_b) -> bool:
    if result_a is None and result_b is None:
        return True
    if result_a is None or result_b is None:
        return False
    try:
        def row_values(row):
            return tuple(sorted(str(v) for v in row.values()))
        set_a = set(row_values(r) for r in result_a)
        set_b = set(row_values(r) for r in result_b)
        return set_a == set_b
    except:
        return False


async def run_all():
    # ── 初始化连接 ──
    qdrant_client_manager.init()
    embedding_client_manager.init()
    es_client_manager.init()
    meta_mysql_client_manager.init()
    dw_mysql_client_manager.init()

    lf = get_langfuse()

    async with (
        meta_mysql_client_manager.session_factory() as meta_session,
        dw_mysql_client_manager.session_factory() as dw_session,
    ):
        meta_repo = MetaMySQLRepository(meta_session)
        dw_repo = DWMySQLRepository(dw_session)
        col_repo = ColumnQdrantRepository(qdrant_client_manager.client)
        metric_repo = MetricQdrantRepository(qdrant_client_manager.client)
        value_repo = ValueESRepository(es_client_manager.client)

        context = DataAgentContext(
            column_qdrant_repository=col_repo,
            embedding_client=embedding_client_manager.client,
            metric_qdrant_repository=metric_repo,
            value_es_repository=value_repo,
            meta_mysql_repository=meta_repo,
            dw_mysql_repository=dw_repo,
        )

        all_scores = defaultdict(list)
        results_log = []

        for item in NL2SQL_TEST_SUITE:
            qid = item["id"]
            qtype = item["type"]
            query_text = item["question"]
            print(f"\n[{qid}] {query_text[:60]}")

            # ── Layer 1: Agent 执行 + Trace ──
            state = DataAgentState(query=query_text)
            result = await trace_run(state, context, lf, qid)

            agent_sql = result.get("sql", "")
            agent_error = result.get("error")
            trace_data = result.get("trace", {})

            # ── Layer 2: 规则诊断 ──
            layer2 = {}

            # Schema Linking
            if qtype == "standard" and "sql" in item:
                gold_sql = item["sql"]
                gold_fields = extract_fields_from_sql(gold_sql)
                pred_fields = extract_fields_from_sql(agent_sql)
                layer2["schema"] = score_schema_linking(gold_fields, pred_fields)

            # SQL Validity
            layer2["validity"] = score_sql_validity(agent_error)

            # Execution Accuracy
            if qtype == "standard" and "sql" in item:
                gold_sql = item["sql"]
                try:
                    gold_result = await dw_repo.run(gold_sql)
                except Exception:
                    gold_result = None

                if agent_error is None and agent_sql:
                    try:
                        agent_result = await dw_repo.run(agent_sql)
                    except Exception:
                        agent_result = None
                else:
                    agent_result = None

                layer2["exec"] = score_exec_accuracy(gold_result, agent_result)
                
                # ── Layer 3: LLM 诊断（仅 Exec Accuracy 失败时） ──
                layer3 = None
                exec_acc = layer2["exec"].get("exec_accuracy", 0)
                schema_recall = layer2.get("schema", {}).get("schema_linking_recall", 1)
                sql_valid = layer2["validity"].get("sql_validity", 1)
                
                if exec_acc < 1.0 and schema_recall >= 1.0 and sql_valid >= 1.0:
                    # SQL 语法对、字段也选对了、但结果不对 → 逻辑/语义错误
                    note = layer2["exec"].get("note", "")
                    layer3 = llm_diagnose(gold_sql, agent_sql, query_text, note)
                    print(f"  🤖 LLM诊断: {layer3.get('category','?')} — {layer3.get('root_cause','?')[:50]}")

                exec_score = exec_acc
                status = "✅" if exec_score >= 1.0 else "❌"
                print(f"  {status} Exec={exec_acc:.0f} | Schema={schema_recall:.2f} | Valid={sql_valid:.0f} | SQL={agent_sql[:80]}")

            elif qtype == "standard":
                print(f"  ❌ 无 gold SQL | error={agent_error}")

            elif qtype == "ambiguous":
                has_sql = len(agent_sql) > 10
                layer2["rejection"] = score_rejection(should_reject=False, did_reject=not has_sql)
                print(f"  {'✅' if has_sql else '❌'} ambiguous | hasSQL={has_sql}")

            elif qtype == "impossible":
                rejected = bool(agent_error) or len(agent_sql) < 5
                layer2["rejection"] = score_rejection(should_reject=True, did_reject=rejected)
                print(f"  {'✅' if rejected else '❌'} impossible | rejected={rejected}")

            # ── 写入 Langfuse scores ──
            for category, scores in layer2.items():
                if isinstance(scores, dict):
                    for name, value in scores.items():
                        if isinstance(value, (int, float)):
                            lf.create_score(
                                name=name,
                                value=value,
                                comment=scores.get("note", "")[:200],
                            )

            results_log.append({
                "id": qid, "type": qtype, "sql": agent_sql, "error": agent_error,
                "layer2": layer2, "layer3": layer3,
            })

        # ── 汇总 ──
        print(f"\n{'='*60}")
        print("评估汇总 (三层评测: Trace + Rules + LLM Diagnose)")
        print(f"{'='*60}")
        
        standard_total = sum(1 for r in results_log if r["type"] == "standard")
        standard_correct = sum(
            1 for r in results_log
            if r["type"] == "standard"
            and r["layer2"].get("exec", {}).get("exec_accuracy", 0) >= 1.0
        )
        if standard_total > 0:
            acc = 100 * standard_correct / standard_total
            print(f"  Standard: {standard_correct}/{standard_total} ({acc:.1f}%)")
        
        rejection_correct = sum(
            1 for r in results_log
            if r["type"] in ("ambiguous", "impossible")
            and r["layer2"].get("rejection", {}).get("rejection_accuracy", 0) >= 1.0
        )
        rejection_total = sum(1 for r in results_log if r["type"] in ("ambiguous", "impossible"))
        if rejection_total > 0:
            print(f"  Rejection: {rejection_correct}/{rejection_total}")

        print(f"{'='*60}")

        # 落盘
        ts = time.strftime("%Y%m%d_%H%M%S")
        report_path = Path(f"evaluation/reports/eval_traced_{ts}.json")
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump({
                "timestamp": ts,
                "standard_accuracy": f"{standard_correct}/{standard_total}",
                "results": results_log,
            }, f, ensure_ascii=False, indent=2, default=str)
        print(f"报告: {report_path}")

        lf.flush()

    await qdrant_client_manager.close()
    await es_client_manager.close()
    await meta_mysql_client_manager.close()
    await dw_mysql_client_manager.close()


if __name__ == "__main__":
    asyncio.run(run_all())
