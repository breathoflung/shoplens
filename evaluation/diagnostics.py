"""
evaluation/diagnostics.py — 规则驱动诊断（Layer 2）
================================================
纯计算，零 LLM 调用。四个维度自动判断 Agent 每个节点的质量。
"""


def score_schema_linking(gold_fields: set[str], pred_fields: set[str]) -> dict:
    """Schema Linking: gold 要求的字段，Agent 选对了多少"""
    if not gold_fields:
        return {"schema_linking_table": 1.0, "schema_linking_column": 1.0}
    
    hit = len(gold_fields & pred_fields)
    recall = hit / len(gold_fields)
    precision = hit / len(pred_fields) if pred_fields else 0.0
    return {
        "schema_linking_recall": round(recall, 4),
        "schema_linking_precision": round(precision, 4),
        "gold_fields": list(gold_fields),
        "pred_fields": list(pred_fields),
        "missed_fields": list(gold_fields - pred_fields),
    }


def score_sql_validity(error: str | None) -> dict:
    """SQL Validity: EXPLAIN 是否通过"""
    valid = error is None
    return {
        "sql_validity": 1.0 if valid else 0.0,
        "error_message": error if not valid else None,
    }


def score_exec_accuracy(gold_result: list | None, pred_result: list | None) -> dict:
    """Execution Accuracy: 两个 SQL 的结果集是否一致"""
    if gold_result is None and pred_result is None:
        return {"exec_accuracy": 1.0, "note": "both None"}
    if gold_result is None or pred_result is None:
        return {"exec_accuracy": 0.0, "note": "one side is None"}
    
    try:
        def row_values(row):
            return tuple(sorted(str(v) for v in row.values()))
        set_a = set(row_values(r) for r in gold_result)
        set_b = set(row_values(r) for r in pred_result)
        match = set_a == set_b
        return {
            "exec_accuracy": 1.0 if match else 0.0,
            "gold_rows": len(gold_result),
            "pred_rows": len(pred_result),
        }
    except Exception:
        return {"exec_accuracy": 0.0, "note": "comparison failed"}


def score_rejection(should_reject: bool, did_reject: bool) -> dict:
    """Rejection Accuracy: 该拒的时候拒了吗"""
    if should_reject and did_reject:
        return {"rejection_accuracy": 1.0, "note": "correctly rejected"}
    elif should_reject and not did_reject:
        return {"rejection_accuracy": 0.0, "note": "should have rejected but didn't"}
    elif not should_reject and did_reject:
        return {"rejection_accuracy": 0.0, "note": "false rejection"}
    else:
        return {"rejection_accuracy": 1.0, "note": "correctly answered"}


def extract_fields_from_sql(sql: str) -> set[str]:
    """从 SQL 中粗略提取使用的字段名"""
    import re
    fields = set()
    # 匹配 SELECT 后的字段: table.column 或 column
    select_match = re.search(r'SELECT\s+(.*?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
    if select_match:
        cols = select_match.group(1).split(",")
        for col in cols:
            col = col.strip()
            # 去掉 AS 别名
            col = re.sub(r'\s+AS\s+.*$', '', col, flags=re.IGNORECASE).strip()
            # 提取 table.column 中的 column
            if "." in col:
                col = col.split(".")[-1]
            # 去掉聚合函数
            col = re.sub(r'^\w+\(', '', col).rstrip(")")
            if col and not col.isdigit():
                fields.add(col.lower().strip())
    return fields
