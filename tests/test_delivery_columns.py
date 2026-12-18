# -*- coding: utf-8 -*-

import unittest
from io import BytesIO

import pandas as pd

from expertsearch.utils import DELIVERY_COLUMNS, build_delivery_dataframe, write_expert_excel


class DeliveryColumnTests(unittest.TestCase):
    def test_final_delivery_removes_duplicate_metric_columns(self):
        frame = pd.DataFrame(
            [
                {
                    "专家姓名": "测试专家",
                    "H指数": 42,
                    "i10指数": 88,
                    "总被引次数": 12345,
                    "评价_H指数": 42,
                    "评价_i10指数": 88,
                    "评价_总被引次数": 12345,
                    "评价_TotalScore": 156.7,
                }
            ]
        )

        delivery = build_delivery_dataframe(frame, "化妆品科学与技术")

        self.assertIn("H指数", DELIVERY_COLUMNS)
        self.assertIn("i10指数", DELIVERY_COLUMNS)
        self.assertIn("总被引次数", DELIVERY_COLUMNS)
        self.assertNotIn("评价_H指数", DELIVERY_COLUMNS)
        self.assertNotIn("评价_i10指数", DELIVERY_COLUMNS)
        self.assertNotIn("评价_总被引次数", DELIVERY_COLUMNS)
        self.assertEqual(delivery.loc[0, "H指数"], "42")
        self.assertEqual(delivery.loc[0, "i10指数"], "88")
        self.assertEqual(delivery.loc[0, "总被引次数"], "12345")
        self.assertIn("评价_TotalScore", delivery.columns)

    def test_final_workbook_uses_delivery_headers(self):
        omitted_fields = {
            "性别": "示例",
            "语言": "中文",
            "G指数": 25,
            "成功访问主页": "是",
            "主页访问方式": "HTTP",
            "主页访问失败原因": "",
        }
        frame = pd.DataFrame([{
            "专家姓名": "测试专家",
            "个人主页": "https://example.org/expert",
            "工作单位": "某大学附属医院",
            "H指数": 42,
            "入选依据": "美国国家科学院院士",
            "工作经历": (
                "1999-2004: 美国佐治亚理工学院材料科学与工程学院, 教授；"
                "2004年至今，美国佐治亚理工学院，校董事教授。\n"
                "2012年—至今，中国科学院北京纳米能源与系统研究所，创始所长。"
            ),
            "教育背景": "1990年9月—1994年7月，某大学，学士；某大学，博士",
            "职位": "某大学副教授（Associate Professor），兼任某公司联合创始人及首席执行官（CEO）",
            **omitted_fields,
        }])
        with BytesIO() as workbook:
            write_expert_excel(frame, workbook, final_delivery_only=True)
            workbook.seek(0)
            delivery = pd.read_excel(workbook, sheet_name="Sheet1", nrows=1)

        headers = delivery.columns
        self.assertTrue(omitted_fields.keys().isdisjoint(headers))
        self.assertTrue({"个人主页", "H指数", "评价_TotalScore"}.issubset(headers))
        self.assertNotIn("入选依据", headers)
        self.assertEqual(headers[headers.get_loc("所在工作机构") + 1], "机构类型")
        self.assertEqual(delivery.loc[0, "机构类型"], "医院/临床机构")
        self.assertEqual(delivery.loc[0, "所获荣誉/称号"], "美国国家科学院院士")
        self.assertEqual(delivery.loc[0, "职位"], "副教授；联合创始人；CEO")
        self.assertEqual(
            delivery.loc[0, "工作经历"],
            "1999年—2004年，美国佐治亚理工学院材料科学与工程学院，教授。\n"
            "2004年—至今，美国佐治亚理工学院，校董事教授。\n"
            "2012年—至今，中国科学院北京纳米能源与系统研究所，创始所长。",
        )
        self.assertNotIn("教育背景", headers)
        self.assertEqual(
            delivery.loc[0, "教育经历"],
            "1990年9月—1994年7月，某大学，学士。\n某大学，博士。",
        )

    def test_position_keeps_former_roles_and_unrecognized_titles(self):
        frame = pd.DataFrame([
            {"专家姓名": "专家甲", "职位": "Former CEO; Research Scientist"},
            {"专家姓名": "专家乙", "职位": "学术委员会委员"},
            {"专家姓名": "专家丙", "职位": None},
        ])

        delivery = build_delivery_dataframe(frame)

        self.assertEqual(delivery["职位"].tolist(), ["曾任CEO；研究员", "学术委员会委员", "暂无公开信息"])

    def test_institution_type_covers_all_labels_and_multiple_affiliations(self):
        cases = {
            "University of Oxford；Example Inc.": "高校",
            "某集团研发中心": "企业",
            "中国科学院某研究所": "科研院所",
            "Example University Hospital": "医院/临床机构",
            "Example Foundation": "政府/非盈利机构",
            "暂无公开信息": "其他",
        }
        frame = pd.DataFrame([
            {"专家姓名": f"Expert {index}", "工作单位": institution}
            for index, institution in enumerate(cases)
        ])

        self.assertEqual(build_delivery_dataframe(frame)["机构类型"].tolist(), list(cases.values()))


if __name__ == "__main__":
    unittest.main()
