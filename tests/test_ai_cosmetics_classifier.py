# -*- coding: utf-8 -*-

import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from expertsearch.ai_cosmetics_classifier import (
    AI_COSMETICS_REASON_COLUMN,
    AI_COSMETICS_RESULT_COLUMN,
    classify_ai_cosmetics_talent,
    should_classify_ai_cosmetics,
)


class AiCosmeticsClassifierTests(unittest.TestCase):
    def test_auto_mode_requires_cosmetics_topic(self):
        with patch.dict(os.environ, {"AI_COSMETICS_CLASSIFIER_MODE": "auto"}):
            self.assertTrue(should_classify_ai_cosmetics("AI驱动的化妆品配方研发"))
            self.assertFalse(should_classify_ai_cosmetics("人工智能基础理论"))
            self.assertTrue(should_classify_ai_cosmetics("化妆品原料安全"))
            self.assertTrue(should_classify_ai_cosmetics("hair cosmetics"))

    def test_classifier_adds_result_and_reason(self):
        frame = pd.DataFrame(
            [
                {
                    "专家姓名": "测试专家",
                    "研究兴趣": "机器学习、化妆品配方优化",
                    "主要成果": "开发AI驱动的护肤配方推荐模型",
                    "领域关联依据": "将深度学习用于化妆品功效预测",
                }
            ]
        )

        def fake_invoke(stage, messages):
            self.assertIn("AI+化妆品复合人才判定节点", stage)
            return SimpleNamespace(
                content=json.dumps(
                    [
                        {
                            "id": "0",
                            "result": "是",
                            "reason": "具有机器学习证据，并用于化妆品配方与功效预测。",
                        }
                    ],
                    ensure_ascii=False,
                )
            )

        with patch.dict(os.environ, {"AI_COSMETICS_CLASSIFIER_MODE": "auto"}):
            result = classify_ai_cosmetics_talent(
                frame,
                query="人工智能与化妆品交叉方向",
                invoke_fn=fake_invoke,
            )

        self.assertEqual(result.loc[0, AI_COSMETICS_RESULT_COLUMN], "是")
        self.assertIn("化妆品", result.loc[0, AI_COSMETICS_REASON_COLUMN])

    def test_llm_failure_does_not_interrupt_output(self):
        frame = pd.DataFrame([{"专家姓名": "测试专家"}])

        def failing_invoke(stage, messages):
            raise RuntimeError("connection error")

        with patch.dict(os.environ, {"AI_COSMETICS_CLASSIFIER_MODE": "always"}):
            result = classify_ai_cosmetics_talent(
                frame,
                query="AI+化妆品",
                invoke_fn=failing_invoke,
            )

        self.assertEqual(result.loc[0, AI_COSMETICS_RESULT_COLUMN], "待复核")
        self.assertIn("调用失败", result.loc[0, AI_COSMETICS_REASON_COLUMN])


if __name__ == "__main__":
    unittest.main()
