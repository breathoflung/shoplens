<div align='center'>
  <h1 style="margin-top: 15px;">shoplens</h1>
  <p><em>电商智能问数 Agent —— 自然语言 → SQL → 流式结果</em></p>
</div>

<div align='center'>

![Python](https://img.shields.io/badge/Python-3.14-3776AB.svg?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Agentic%20Workflow-1C3C3C.svg)
![License](https://img.shields.io/badge/license-MIT-00c853?style=flat)

</div>

![前端界面](docs/images/shoplens-home.jpg)

## 做什么

用自然语言向数据库提问，Agent 自动检索表结构、字段和指标，生成 SQL，执行并流式返回结果。

```
用户："华北地区销售额最高的品类是什么？"
Agent：召回相关表字段 → 过滤候选 → 生成 SQL → EXPLAIN 校验 → 执行 → 流式返回表格
```

不再是把问题直接丢给 LLM 赌它写对 SQL。而是一套检索增强生成管线：先知道有哪些表和字段、它们什么意思、有哪些取值，再让模型在约束内生成。

## 怎么做的

- **混合检索** — Qdrant 做字段和指标的语义召回，Elasticsearch 做字段取值的全文检索，MySQL 存结构化元数据。三类信息协同补全上下文，不是只做表级检索。
- **LangGraph 编排** — 12 节点工作流：关键词抽取 → 三路并行召回 → 合并 → 过滤 → SQL 生成 → 校验 → 修正 → 执行。条件路由处理拒绝和纠错路径。
- **完整链路可跑** — FastAPI + SSE 流式返回，React 前端展示进度和结果。Docker Compose 一键启动全部基础设施。

## 系统架构

![系统架构图](docs/images/shoplens-system-architecture.svg)

| 主线 | 做什么 | 涉及模块 |
| --- | --- | --- |
| 元数据知识库构建 | 从数仓抽取表、字段、指标和取值，写入结构化库、向量库和全文索引 | `MySQL` / `Qdrant` / `Elasticsearch` / `TEI` |
| 自然语言问数 | 召回 → 上下文构建 → SQL 生成校验执行 → 流式返回 | `LangGraph` / `FastAPI` / `SSE` / `React` |

![查询结果](docs/images/shoplens-query-result.jpg)

## 技术栈

| 层 | 技术 |
| --- | --- |
| 数据仓库 | MySQL（事实表 + 维度表，星型模型） |
| 元数据存储 | MySQL + SQLAlchemy ORM |
| 向量检索 | Qdrant + BGE-large-zh-v1.5（TEI 服务） |
| 全文检索 | Elasticsearch + IK 分词 |
| Agent 编排 | LangGraph（StateGraph，条件路由） |
| 模型接入 | LangChain（DeepSeek / 兼容 OpenAI 的任意模型） |
| 后端 | FastAPI + SSE 流式 |
| 前端 | React + Vite + Tailwind CSS |
| 工程 | uv / pnpm / Docker Compose / ContextVar + loguru |

## 项目结构

```text
shoplens/
├── app/
│   ├── agent/            # LangGraph 图定义、状态、上下文、12 个节点
│   ├── api/              # FastAPI 路由、依赖注入、生命周期
│   ├── clients/          # MySQL、Qdrant、ES、Embedding 客户端管理器
│   ├── conf/             # 配置 dataclass 与加载
│   ├── core/             # 日志、request_id 上下文
│   ├── entities/         # 业务实体（ColumnInfo、MetricInfo 等）
│   ├── models/           # SQLAlchemy ORM 模型
│   ├── prompt/           # Prompt 模板加载
│   ├── repositories/     # 数据访问层（MySQL / Qdrant / ES）
│   ├── scripts/          # 元数据知识库构建
│   └── services/         # 元数据构建服务、问数查询服务
├── conf/                 # app_config.yaml、meta_config.yaml
├── docker/               # Docker Compose、MySQL 初始化 SQL、ES 插件
├── evaluation/           # 评估数据集（30 题）和执行精度评测
├── frontend/             # React + Vite + Tailwind CSS
├── prompts/              # Prompt 模板文件
├── main.py               # FastAPI 入口
└── pyproject.toml
```

## 快速开始

**环境要求**：Python >= 3.14、uv、Docker、Node.js + pnpm

```bash
# 1. 克隆
git clone https://github.com/breathoflung/shoplens.git
cd shoplens

# 2. 安装依赖
uv sync

# 3. 配置 API Key
cp .env.example .env
# 编辑 .env 填入 LLM_API_KEY=sk-xxx
# 默认使用 DeepSeek，切换模型改 conf/app_config.yaml

# 4. 下载 Embedding 模型
uv run hf download BAAI/bge-large-zh-v1.5 --local-dir docker/embedding/bge-large-zh-v1.5

# 5. 启动基础设施（MySQL / ES / Qdrant / TEI）
docker compose -f docker/docker-compose.yaml up -d

# 6. 构建元数据知识库
uv run python -m app.scripts.build_meta_knowledge -c conf/meta_config.yaml

# 7. 启动后端
uv run fastapi dev main.py

# 8. 启动前端（新终端）
cd frontend && pnpm install && pnpm dev
```

访问 `http://localhost:5173`，输入问题开始问数。

API：`POST http://127.0.0.1:8000/api/query`，请求体 `{"query": "统计华北地区的销售总额"}`，返回 SSE 流。

## License

MIT
