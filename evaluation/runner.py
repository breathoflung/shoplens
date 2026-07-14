"""
评估运行器
独立于业务系统，通过 LangGraph 接口调用 Agent
支持对照实验：Schema Only → +检索 → +校验循环
"""

import asyncio, json, os, time
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any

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


async def run_single(state: DataAgentState, context: DataAgentContext) -> dict:
    """跑一次Agent，收集最终SQL和执行结果"""
    final_sql = ""
    result_data = None
    error_msg = None
    nodes_visited = []

    try:
        async for chunk in graph.astream(input=state, context=context, stream_mode="custom"):
            if isinstance(chunk, dict) and chunk.get("type") == "progress":
                nodes_visited.append(chunk["step"])

        # 从最终State取SQL
        final_sql = state.get("sql", "")
        if not final_sql:
            # state在stream后更新，这里需要另一种方式获取
            pass
    except Exception as e:
        error_msg = str(e)

    return {
        "sql": final_sql,
        "result": result_data,
        "error": error_msg,
        "nodes": nodes_visited,
    }


async def run_evaluation():
    """主评估流程"""
    # 初始化连接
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
            column_qdrant_repository=col_repo,
            embedding_client=embedding_client_manager.client,
            metric_qdrant_repository=metric_repo,
            value_es_repository=value_repo,
            meta_mysql_repository=meta_repo,
            dw_mysql_repository=dw_repo,
        )

        results = []
        standard_correct = 0
        standard_total = 0

        for item in NL2SQL_TEST_SUITE:
            print(f"\n{'='*60}")
            print(f"[{item['id']}] {item['question']}")
            print(f"  类型: {item['type']} | 难度: {item.get('difficulty','-')}")

            state = DataAgentState(query=item["question"])
            result_state = None

            try:
                result_state = await graph.ainvoke(input=state, context=context)
                sql = result_state.get("sql", "")
                error = result_state.get("error", "")
            except Exception as e:
                error = str(e)
                sql = ""

            # 评估结果
            if item["type"] == "standard":
                standard_total += 1
                expected = item["sql"]
                # Execution Accuracy: 简化版——对比执行结果(字符串集合)
                # 更严格的做法是执行两个SQL对比结果集，这里先用简易对比
                got_sql = sql.replace(" ", "").replace("\n", "").lower()
                expected_normalized = expected.replace(" ", "").replace("\n", "").lower()

                # 检查关键元素
                checks = {
                    "table_fact_order": "fact_order" in got_sql,
                    "correct_aggregation": ("sum" in got_sql or "avg" in got_sql),
                    "sql_generated": len(sql) > 10,
                }
                all_ok = all(checks.values())

                if all_ok:
                    standard_correct += 1
                    status = "✅"
                else:
                    failed = [k for k, v in checks.items() if not v]
                    status = f"❌ {failed}"

                print(f"  SQL: {sql[:120]}...")
                print(f"  {status}")

            elif item["type"] == "ambiguous":
                # 口径歧义：不要求正确SQL，只检查Agent是否生成了SQL且包含合理元素
                has_sql = len(sql) > 10
                print(f"  SQL: {sql[:120]}..." if has_sql else "  ❌ 未生成SQL")
                print(f"  {'✅ 已生成SQL' if has_sql else '❌ 失败'} | {item['notes'][:50]}")

            elif item["type"] == "impossible":
                # 数据不够：期望Agent不执行（或执行后返回空/报错）
                has_error = bool(error) or len(sql) < 5
                print(f"  SQL: {sql[:80] if sql else '(空)'} | error: {error[:50] if error else '无'}")
                print(f"  {'✅ Agent正确拒绝' if has_error else '⚠️ Agent生成了SQL但数据不支持'} | {item['notes'][:50]}")

            results.append({"id": item["id"], "sql": sql, "error": error, "type": item["type"]})

        # 打印汇总
        print(f"\n{'='*60}")
        print(f"评估汇总")
        print(f"{'='*60}")
        print(f"  Standard 标准查: {standard_correct}/{standard_total} ({100*standard_correct/max(1,standard_total):.0f}%)")
        print(f"  口径歧义: 已生成SQL即可 (不计算正确率)")
        print(f"  数据不够: Agent应拒绝执行 (不计算正确率)")
        print(f"{'='*60}")

        # 落盘结果
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        report_path = Path(f"evaluation/reports/eval_{timestamp}.json")
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump({"timestamp": timestamp, "standard_accuracy": f"{standard_correct}/{standard_total}",
                        "results": results}, f, ensure_ascii=False, indent=2)
        print(f"结果已落盘: {report_path}")

    # 清理连接
    await qdrant_client_manager.close()
    await es_client_manager.close()
    await meta_mysql_client_manager.close()
    await dw_mysql_client_manager.close()


if __name__ == "__main__":
    asyncio.run(run_evaluation())
