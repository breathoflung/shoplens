"""真实环境全图测试：MySQL + Qdrant + ES + TEI + DeepSeek"""
import os, asyncio
os.environ.pop('SSL_CERT_FILE', None)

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

async def main():
    qdrant_client_manager.init()
    embedding_client_manager.init()
    es_client_manager.init()
    meta_mysql_client_manager.init()
    dw_mysql_client_manager.init()

    async with (meta_mysql_client_manager.session_factory() as meta_session,
                dw_mysql_client_manager.session_factory() as dw_session):
        meta_repo = MetaMySQLRepository(meta_session)
        dw_repo = DWMySQLRepository(dw_session)
        col_repo = ColumnQdrantRepository(qdrant_client_manager.client)
        metric_repo = MetricQdrantRepository(qdrant_client_manager.client)
        value_repo = ValueESRepository(es_client_manager.client)

        state = DataAgentState(query="统计华北地区的销售总额")
        context = DataAgentContext(
            column_qdrant_repository=col_repo, embedding_client=embedding_client_manager.client,
            metric_qdrant_repository=metric_repo, value_es_repository=value_repo,
            meta_mysql_repository=meta_repo, dw_mysql_repository=dw_repo)

        print("=" * 50)
        print("真实环境全图测试：统计华北地区的销售总额")
        print("=" * 50)
        async for chunk in graph.astream(input=state, context=context, stream_mode="custom"):
            if isinstance(chunk, dict) and chunk.get("type") == "progress":
                icon = "✅" if chunk["status"] == "success" else "❌"
                print(f"  {icon} {chunk['step']}")

    await qdrant_client_manager.close()
    await es_client_manager.close()
    await meta_mysql_client_manager.close()
    await dw_mysql_client_manager.close()
    print("=" * 50)
    print("全链路测试完成!")

asyncio.run(main())
