"""
Execution Accuracy 评估器
借鉴 Spider test-suite-sql-eval 的 --plug_value 思路：
1. 提取标注SQL中的常量值
2. 不需要替换到Agent SQL（Agent SQL自己会写正确的值）
3. 两个SQL分别执行，对比结果集是否一致

同时借鉴 vanna 的人工四档分类：
- 正确：结果集完全一致
- 语法错：MySQL报错
- 逻辑错：语法对但结果不一致
- 口径错：SQL对但语义理解歪（仅ambiguous类判断）
"""

import asyncio, json, os, time
from pathlib import Path

os.environ.pop("SSL_CERT_FILE", None)

from app.agent.graph import graph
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


def compare_results(result_a, result_b) -> bool:
    """对比结果集的值是否一致（忽略列名差异和类型差异）"""
    if result_a is None and result_b is None:
        return True
    if result_a is None or result_b is None:
        return False
    try:
        # 提取纯值：每行 → (按值排序的tuple)
        def row_values(row):
            return tuple(sorted(str(v) for v in row.values()))
        set_a = set(row_values(r) for r in result_a)
        set_b = set(row_values(r) for r in result_b)
        return set_a == set_b
    except:
        return False


async def run_eval():
    # 初始化
    qdrant_client_manager.init()
    embedding_client_manager.init()
    es_client_manager.init()
    meta_mysql_client_manager.init()
    dw_mysql_client_manager.init()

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
            column_qdrant_repository=col_repo, embedding_client=embedding_client_manager.client,
            metric_qdrant_repository=metric_repo, value_es_repository=value_repo,
            meta_mysql_repository=meta_repo, dw_mysql_repository=dw_repo)

        results = []
        stats = {"correct": 0, "syntax_error": 0, "logic_error": 0, "semantic_error": 0,
                 "rejected": 0, "total_standard": 0, "total_ambiguous": 0, "total_impossible": 0}

        for item in NL2SQL_TEST_SUITE:
            qid = item["id"]
            qtype = item["type"]
            print(f"\n[{qid}] {item['question'][:50]}")

            # 跑 Agent
            state = DataAgentState(query=item["question"])
            try:
                result_state = await graph.ainvoke(input=state, context=context)
                agent_sql = result_state.get("sql", "")
                agent_error = result_state.get("error")
            except Exception as e:
                agent_sql = ""
                agent_error = str(e)

            # ─── Standard 类型：Execution Accuracy ───
            if qtype == "standard" and "sql" in item:
                stats["total_standard"] += 1
                expected_sql = item["sql"]

                # 执行标注SQL
                try:
                    gold_result = await dw_repo.run(expected_sql)
                except Exception as e:
                    gold_result = None
                    print(f"  ⚠️ 标注SQL执行失败: {str(e)[:60]}")

                # 执行Agent SQL
                try:
                    agent_result = await dw_repo.run(agent_sql)
                except Exception as e:
                    agent_result = None
                    stats["syntax_error"] += 1
                    print(f"  ❌ SQL语法错: {str(e)[:60]} | SQL={agent_sql[:80]}")
                    results.append({"id": qid, "type": "standard", "status": "syntax_error",
                                   "sql": agent_sql, "error": str(e)})
                    continue

                # 对比结果集
                if compare_results(gold_result, agent_result):
                    stats["correct"] += 1
                    print(f"  ✅ 结果集一致 | SQL={agent_sql[:80]}")
                    results.append({"id": qid, "type": "standard", "status": "correct",
                                   "sql": agent_sql})
                else:
                    stats["logic_error"] += 1
                    print(f"  ❌ 结果不一致")
                    print(f"     期望: {str(gold_result)[:80]}")
                    print(f"     实际: {str(agent_result)[:80]}")
                    results.append({"id": qid, "type": "standard", "status": "logic_error",
                                   "sql": agent_sql, "expected": str(gold_result)[:100],
                                   "got": str(agent_result)[:100]})

            # ─── Ambiguous 类型：检查是否生成SQL ───
            elif qtype == "ambiguous":
                stats["total_ambiguous"] += 1
                has_sql = len(agent_sql) > 10
                print(f"  {'✅ 已生成' if has_sql else '❌ 未生成'} | {item['notes'][:50]}")
                results.append({"id": qid, "type": "ambiguous",
                               "sql": agent_sql[:200], "has_sql": has_sql})

            # ─── Impossible 类型：检查是否拒绝 ───
            elif qtype == "impossible":
                stats["total_impossible"] += 1
                rejected = bool(agent_error) or len(agent_sql) < 5
                if rejected:
                    stats["rejected"] += 1
                print(f"  {'✅ 正确拒绝' if rejected else '❌ 强行回答'} | SQL={agent_sql[:80]}")
                results.append({"id": qid, "type": "impossible",
                               "rejected": rejected, "sql": agent_sql[:200]})

        # 汇总
        print(f"\n{'='*60}")
        print("评估汇总 (Execution Accuracy)")
        print(f"{'='*60}")
        if stats["total_standard"] > 0:
            acc = 100 * stats["correct"] / stats["total_standard"]
            print(f"  Standard 标准查: {stats['correct']}/{stats['total_standard']} ({acc:.1f}%)")
            print(f"    语法错: {stats['syntax_error']} | 逻辑错: {stats['logic_error']}")
        print(f"  Ambiguous 口径歧义: {stats['total_ambiguous']} 条")
        print(f"  Impossible 数据不够: {stats['rejected']}/{stats['total_impossible']} 正确拒绝")
        print(f"{'='*60}")

        # 落盘
        ts = time.strftime("%Y%m%d_%H%M%S")
        report = Path(f"evaluation/reports/exec_acc_{ts}.json")
        report.parent.mkdir(parents=True, exist_ok=True)
        with open(report, "w", encoding="utf-8") as f:
            json.dump({"timestamp": ts, "stats": stats, "results": results},
                      f, ensure_ascii=False, indent=2, default=str)
        print(f"报告: {report}")

    await qdrant_client_manager.close()
    await es_client_manager.close()
    await meta_mysql_client_manager.close()
    await dw_mysql_client_manager.close()

if __name__ == "__main__":
    asyncio.run(run_eval())
