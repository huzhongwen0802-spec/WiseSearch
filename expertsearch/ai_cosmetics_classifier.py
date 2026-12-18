# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import os
import re
from typing import Any, Callable

import pandas as pd
from langchain_core.messages import HumanMessage, SystemMessage

from .llm_safety import sanitize_for_llm
from .safe_logging import safe_print


AI_COSMETICS_RESULT_COLUMN = "AI+化妆品复合型人才判定"
AI_COSMETICS_REASON_COLUMN = "AI+化妆品复合型人才判定依据"
VALID_RESULTS = {"是", "否", "待复核"}

COSMETICS_QUERY_MARKERS = (
    "化妆品", "美妆", "护肤", "美容", "个人护理", "皮肤护理", "功效护肤",
    "化妆品科学", "化妆品配方", "beauty", "cosmetic", "skincare",
    "personal care",
)

CLASSIFIER_PROMPT = """
你是“AI+化妆品复合型人才判定智能体”。你的任务是根据系统已检索、补全和核验的专家资料，
判断每位专家是否属于 AI 与化妆品交叉方向的复合型人才。

判定标准：
1. 只有同时具备明确的 AI 技术证据、明确的化妆品/美妆/护肤/个人护理领域证据，且两类能力存在交叉应用时，才判为“是”。
2. AI 证据可包括机器学习、深度学习、计算机视觉、自然语言处理、生成式 AI、智能算法、数据建模等实际研究或项目。
3. 化妆品证据可包括化妆品科学、配方与原料、功效评价、皮肤与毛发科学、美妆科技、个人护理、香精香料或相关产业研发。
4. 仅从事普通皮肤医学、泛生物信息、泛计算机研究，不能自动视为化妆品复合人才。
5. 两类能力分别存在但没有交叉应用证据，或现有资料不足时，判为“待复核”。
6. 明确缺少其中一类能力，或研究方向明显无关时，判为“否”。
7. 不得使用常识补全或猜测，只能依据输入资料；判定依据必须分别指出 AI 证据和化妆品证据的有无。

只输出 JSON 数组，不要输出 Markdown、解释或其他文字。每项严格包含：
{"id":"输入记录id","result":"是/否/待复核","reason":"简洁、可核查的中文判定依据"}
""".strip()


def should_classify_ai_cosmetics(query: str) -> bool:
    mode = os.environ.get("AI_COSMETICS_CLASSIFIER_MODE", "auto").strip().lower()
    if mode in {"off", "false", "0", "disabled"}:
        return False
    if mode in {"always", "on", "true", "1"}:
        return True
    text = str(query or "").lower()
    return any(marker in text for marker in COSMETICS_QUERY_MARKERS)


def _extract_json_array(content: str) -> list[dict[str, Any]]:
    text = str(content or "").strip().replace("```json", "").replace("```", "")
    start = text.find("[")
    end = text.rfind("]")
    if start < 0 or end < start:
        return []
    parsed = json.loads(text[start:end + 1])
    return parsed if isinstance(parsed, list) else []


def _compact_value(value: object, limit: int = 1800) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if text.lower() in {"", "nan", "none"}:
        return "暂无公开信息"
    return text[:limit]


def _expert_payload(row_id: str, row: pd.Series) -> dict[str, str]:
    return {
        "id": row_id,
        "专家姓名": _compact_value(row.get("专家姓名"), 200),
        "研究兴趣": _compact_value(row.get("研究兴趣"), 800),
        "工作单位": _compact_value(row.get("工作单位"), 300),
        "职位": _compact_value(row.get("职位"), 300),
        "工作经历": _compact_value(row.get("工作经历"), 700),
        "教育背景": _compact_value(row.get("教育背景"), 500),
        "主要成果": _compact_value(row.get("主要成果"), 1400),
        "领域关联依据": _compact_value(row.get("领域关联依据"), 1000),
        "入选依据": _compact_value(row.get("入选依据"), 600),
        "OpenAlex主题": _compact_value(row.get("OpenAlex主题"), 700),
        "信息来源": _compact_value(row.get("信息来源"), 700),
    }


def classify_ai_cosmetics_talent(
    df: pd.DataFrame,
    query: str = "",
    *,
    invoke_fn: Callable[[str, list], Any] | None = None,
) -> pd.DataFrame:
    """在最终名单上追加 AI+化妆品复合型人才判定；失败时不阻断交付。"""
    work_df = df.copy()
    if work_df.empty:
        work_df[AI_COSMETICS_RESULT_COLUMN] = pd.Series(dtype="object")
        work_df[AI_COSMETICS_REASON_COLUMN] = pd.Series(dtype="object")
        return work_df

    if not should_classify_ai_cosmetics(query):
        work_df[AI_COSMETICS_RESULT_COLUMN] = "不适用"
        work_df[AI_COSMETICS_REASON_COLUMN] = "当前检索任务不涉及化妆品方向，未启动专项判定智能体。"
        safe_print("[AI+化妆品判定] 当前任务不涉及化妆品方向，已跳过专项智能体。")
        return work_df

    if invoke_fn is None:
        from .agents import invoke_llm_with_stage

        invoke_fn = invoke_llm_with_stage

    work_df[AI_COSMETICS_RESULT_COLUMN] = "待复核"
    work_df[AI_COSMETICS_REASON_COLUMN] = "专项判定智能体尚未返回可匹配结果。"
    batch_size = max(1, int(os.environ.get("AI_COSMETICS_CLASSIFIER_BATCH_SIZE", "10")))
    indices = list(work_df.index)
    completed = 0

    for batch_number, start in enumerate(range(0, len(indices), batch_size), start=1):
        batch_indices = indices[start:start + batch_size]
        payload = [_expert_payload(str(index), work_df.loc[index]) for index in batch_indices]
        try:
            response = invoke_fn(
                f"AI+化妆品复合人才判定节点第{batch_number}批",
                [
                    SystemMessage(content=CLASSIFIER_PROMPT),
                    HumanMessage(
                        content=sanitize_for_llm(
                            "检索任务：" + str(query or "暂无") + "\n\n专家资料：\n"
                            + json.dumps(payload, ensure_ascii=False)
                        )
                    ),
                ],
            )
            results = _extract_json_array(response.content)
            result_by_id = {
                str(item.get("id", "")): item
                for item in results
                if str(item.get("id", ""))
            }
            for index in batch_indices:
                item = result_by_id.get(str(index))
                if not item:
                    continue
                result = str(item.get("result", "待复核")).strip()
                reason = _compact_value(item.get("reason"), 1200)
                if result not in VALID_RESULTS:
                    result = "待复核"
                    reason = "智能体返回了非标准结论，需人工复核。"
                work_df.at[index, AI_COSMETICS_RESULT_COLUMN] = result
                work_df.at[index, AI_COSMETICS_REASON_COLUMN] = reason
                completed += 1
            safe_print(
                f"[AI+化妆品判定] 第 {batch_number} 批完成，"
                f"返回 {len(results)} 条，累计匹配 {completed}/{len(work_df)} 位。"
            )
        except Exception as error:
            safe_print(
                f"[AI+化妆品判定警告] 第 {batch_number} 批失败，已保留待复核状态，"
                f"不影响最终 Excel：{error}"
            )
            for index in batch_indices:
                work_df.at[index, AI_COSMETICS_REASON_COLUMN] = (
                    "专项判定智能体调用失败，现有专家资料已保留，建议稍后人工复核。"
                )

    safe_print(
        "[AI+化妆品判定汇总] "
        + "；".join(
            f"{label}={int(work_df[AI_COSMETICS_RESULT_COLUMN].eq(label).sum())}"
            for label in ["是", "否", "待复核"]
        )
    )
    return work_df
