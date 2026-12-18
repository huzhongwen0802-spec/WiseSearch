# -*- coding: utf-8 -*-

from io import BytesIO
import unittest

from docx import Document
from openpyxl import Workbook

from expertsearch.supplemental_documents import (
    compact_supplemental_document_context,
    extract_supplemental_documents,
    supplemental_candidate_context,
)


class SupplementalDocumentTests(unittest.TestCase):
    def test_xlsx_and_docx_rosters_reach_researcher_context(self):
        xlsx = BytesIO()
        workbook = Workbook()
        workbook.active.append(["authfull", "inst_name", "sm-subfield-1"])
        workbook.active.append(["Elias, Peter M.", "UCSF", "Dermatology"])
        workbook.active.append(["Novak, Petra", "Example Lab", "Skin biology"])
        workbook.save(xlsx)

        docx = BytesIO()
        doc = Document()
        table = doc.add_table(rows=2, cols=3)
        for row, cells in zip(table.rows, [
            ("序号", "姓名（英文）", "所属机构（英文）"),
            ("1", "Rafael Sánchez", "Belcorp"),
        ]):
            for cell, value in zip(row.cells, cells):
                cell.text = value
        doc.save(docx)

        context, names, warnings = extract_supplemental_documents([
            {"name": "rank.xlsx", "data": xlsx.getvalue()},
            {"name": "roster.docx", "data": docx.getvalue()},
        ])
        self.assertEqual(names, ["rank.xlsx", "roster.docx"])
        self.assertEqual(warnings, [])
        self.assertIn("候选姓名：Peter M. Elias | 机构：UCSF", context)
        compacted = compact_supplemental_document_context(context, "Dermatology", max_chars=1400)
        self.assertIn("候选姓名：Rafael Sánchez", compacted)
        candidates = supplemental_candidate_context(context, "皮肤护理", ["Peter Elias"], 1400)
        self.assertNotIn("Peter", candidates)
        self.assertIn("候选姓名：Petra Novak", candidates)
        self.assertIn("候选姓名：Rafael Sánchez", candidates)
