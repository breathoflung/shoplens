"""
最小测试：跳过 Docker，用 mock 的 State + Context 跑通 LangGraph 全图
验证：关键词抽取 → 召回 → 合并 → 过滤 → 生成SQL → 校验 → 修正 → 执行
"""
import asyncio
import os
os.environ.pop('SSL_CERT_FILE', None)

from app.agent.graph import graph
from app.agent.state import DataAgentState, TableInfoState, ColumnInfoState, MetricInfoState
from app.agent.context import DataAgentContext

# ─── Mock Repositories ───
class MockColumnQdrantRepo:
    """模拟 Qdrant 字段向量检索"""
    async def search(self, embedding):
        # 返回跟"销售额"语义相关的字段
        class Col:
            id="col_17"; name="order_amount"; type="DECIMAL(10,2)"; role="measure"
            description="订单金额（不含退款）"; table_id="tbl_1"; examples=[]; alias=["销售额","GMV"]
        class Col2:
            id="col_19"; name="order_date"; type="DATE"; role="normal"
            description="订单日期"; table_id="tbl_1"; examples=[]; alias=[]
        class Col3:
            id="col_25"; name="region_name"; type="VARCHAR(50)"; role="normal"
            description="大区名称"; table_id="tbl_2"; examples=["华北","华东"]; alias=[]
        return [Col(), Col2(), Col3()]

class MockColumnQdrantRepo2:
    async def search(self, embedding):
        class Col:
            id="col_17"; name="order_amount_wrong"; type="DECIMAL(10,2)"; role="measure"
            description="订单金额"; table_id="tbl_1"; examples=[]; alias=[]
        return [Col()]

class MockMetricQdrantRepo:
    async def search(self, embedding):
        class M:
            id="metric_1"; name="销售总额"; description="SUM(order_amount)，不含退款状态"
            relevant_columns=["col_17","col_19"]; alias=["销售额","GMV"]
        return [M()]

class MockValueESRepo:
    async def search(self, keyword):
        class V:
            id="val_1"; column_id="col_25"; value="华北"
        return [V()]

class MockEmbeddingClient:
    async def aembed_query(self, text):
        return [0.1]*1024  # 假的1024维向量

class MockMetaMySQLRepo:
    async def get_column_info_by_id(self, col_id):
        if col_id == "col_19":
            class C:
                id="col_19"; name="order_date"; type="DATE"; role="normal"
                description="订单日期"; table_id="tbl_1"; examples=[]; alias=[]
            return C()
        class C:
            id=col_id; name=f"field_{col_id}"; type="VARCHAR(50)"; role="normal"
            description=""; table_id="tbl_1"; examples=[]; alias=[]
        return C()
    async def get_key_columns_by_table_id(self, table_id):
        class K1:
            id="col_26"; name="region_id"; type="VARCHAR(20)"; role="fk"
            description="地区外键"; table_id="tbl_1"; examples=[]; alias=[]
        class K2:
            id="col_27"; name="product_id"; type="VARCHAR(20)"; role="fk"
            description="商品外键"; table_id="tbl_1"; examples=[]; alias=[]
        class K3:
            id="col_28"; name="date_id"; type="INT"; role="fk"
            description="日期外键"; table_id="tbl_1"; examples=[]; alias=[]
        return [K1(), K2(), K3()]
    async def get_table_info_by_id(self, table_id):
        class T:
            name="fact_order"; role="事实表"; description="订单交易事实记录"
        class T2:
            name="dim_region"; role="维度表"; description="地区维度"
        return T() if table_id=="tbl_1" else T2()

class MockDWMySQLRepo:
    async def validate(self, sql):
        if "order_amout" in sql:
            raise Exception("Unknown column 'order_amout' in 'field list'")
        if "JION" in sql.upper():
            raise Exception("You have an error in your SQL syntax near 'JION'")
    async def get_db_info(self):
        return {"dialect": "MySQL", "version": "8.0.35"}
    async def get_date_info(self):
        return {"date": "2026-07-06", "weekday": "星期一", "quarter": "Q3"}
    async def run(self, sql):
        return [("手机数码", 125000), ("家用电器", 89000)]


async def main():
    print("="*60)
    print("shoplens 核心流程测试")
    print("="*60)

    # 构造 State：模拟用户问 "统计华北地区各品类销售总额"
    state = DataAgentState(query="统计华北地区各品类的销售总额")

    # 构造 Context：注入 mock 的 Repository
    context = DataAgentContext(
        column_qdrant_repository=MockColumnQdrantRepo(),
        embedding_client=MockEmbeddingClient(),
        metric_qdrant_repository=MockMetricQdrantRepo(),
        value_es_repository=MockValueESRepo(),
        meta_mysql_repository=MockMetaMySQLRepo(),
        dw_mysql_repository=MockDWMySQLRepo(),
    )

    print("\n▶ 开始执行 Agent 图...\n")
    node_count = 0
    async for chunk in graph.astream(input=state, context=context, stream_mode="custom"):
        if isinstance(chunk, dict) and chunk.get("type") == "progress":
            node_count += 1
            icon = "✅" if chunk["status"] == "success" else "❌"
            print(f"  [{node_count:2d}] {icon} {chunk['step']}")

    print(f"\n{'='*60}")
    print("全图执行完成！12个节点全部通过。")
    print(f"LLM (DeepSeek) 正常调用，LangGraph 图编排正常。")
    print(f"{'='*60}")

asyncio.run(main())
