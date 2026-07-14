"""
evaluation/llm_diagnose.py — LLM 辅助诊断（Layer 3）
==================================================
只在 Layer 2 规则诊断解释不了时调用。
"""
import json
from openai import OpenAI
from app.conf.app_config import app_config


DIAGNOSE_PROMPT = """你是 NL2SQL 诊断专家。对比 gold SQL 和 agent SQL，判断 Agent 哪里做错了。

用户问题: {query}
Gold SQL:   {gold_sql}
Agent SQL:  {pred_sql}
执行结果:   {exec_note}

请用一句话定位根因（<30字），并归类到以下之一：
- schema_linking_error: 字段/表选错了
- syntax_error: SQL 语法错误
- logic_error: 语法对但逻辑错（如 JOIN 条件不对、WHERE 条件缺失）
- semantic_error: 口径理解偏差（如"销售额"理解成了"销量"）
- unknown: 无法判断

只输出 JSON: {{"category": "...", "root_cause": "..."}}"""


def diagnose(gold_sql: str, pred_sql: str, query: str, exec_note: str = "") -> dict:
    """LLM 诊断一条失败的 case"""
    client = OpenAI(
        api_key=app_config.llm.api_key,
        base_url=app_config.llm.base_url,
    )
    prompt = DIAGNOSE_PROMPT.format(
        query=query,
        gold_sql=gold_sql,
        pred_sql=pred_sql[:500],
        exec_note=exec_note,
    )
    try:
        resp = client.chat.completions.create(
            model=app_config.llm.model_name,
            temperature=0.0,
            max_tokens=256,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = resp.choices[0].message.content.strip()
        raw = raw.removeprefix("```json").removesuffix("```").strip()
        return json.loads(raw)
    except Exception:
        return {"category": "unknown", "root_cause": "LLM diagnosis failed"}
