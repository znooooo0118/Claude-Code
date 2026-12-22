import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import check_followups  # noqa: E402
import sync_excel  # noqa: E402
from worklog import load_worklog, normalize_status  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "sample_03.md"


class NormalizeStatusTest(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(normalize_status("In Progress"), ("In Progress", ""))

    def test_parenthesis_note(self):
        self.assertEqual(normalize_status("Pending (시정조치 요청)"), ("Pending", "시정조치 요청"))

    def test_unconfirmed_promise_is_pending(self):
        self.assertEqual(normalize_status("[약속 미확정]"), ("Pending", "[약속 미확정]"))

    def test_not_yet_requested_is_not_requested(self):
        self.assertEqual(normalize_status("Requested 전"), (None, "Requested 전"))

    def test_empty(self):
        self.assertEqual(normalize_status(""), (None, ""))


class ParseWorklogTest(unittest.TestCase):
    def setUp(self):
        self.items = load_worklog(FIXTURE)

    def test_skips_template_and_completed_section(self):
        requests = [i.request for i in self.items]
        self.assertEqual(len(self.items), 7)
        self.assertNotIn("무시돼야 함", requests)

    def test_eight_and_six_column_tables(self):
        a, b = self.items[0], self.items[4]
        self.assertEqual((a.owner, a.due, a.case.party), ("홍길동", dt.date(2026, 11, 20), "Factory A"))
        self.assertEqual((b.owner, b.due, b.case.party), ("", None, "Supplier B(원단)"))

    def test_case_fields(self):
        case = self.items[0].case
        self.assertEqual(case.start_date, dt.date(2026, 11, 2))
        self.assertEqual(case.areas, ["Production", "Follow-up"])
        self.assertEqual(case.notices, ["[지연] 원단 입고가 2주 늦어짐"])

    def test_change_history_table_ignored(self):
        self.assertNotIn("2026-11-15", [i.no for i in self.items])


class CheckFollowupsTest(unittest.TestCase):
    def test_groups(self):
        items = load_worklog(FIXTURE)
        groups = check_followups.classify(items, dt.date(2026, 12, 22))
        nos = {k: [(i.case.party, i.no) for i in v] for k, v in groups.items()}
        self.assertEqual(nos["overdue"], [("Factory A", "1"), ("Factory A", "2")])
        self.assertEqual(nos["delayed"], [("Factory A", "4")])
        self.assertEqual(nos["unconfirmed"], [("Supplier B(원단)", "2")])
        self.assertEqual(nos["pending"], [("Factory A", "1"), ("Supplier B(원단)", "1")])
        self.assertEqual(nos["invalid"], [("Supplier B(원단)", "3")])
        # Completed 항목(#3)은 어떤 그룹에도 들어가지 않는다
        self.assertFalse(any(i.status == "Completed" for v in groups.values() for i in v))

    def test_render_mentions_overdue_days(self):
        text = check_followups.render(load_worklog(FIXTURE), dt.date(2026, 12, 22))
        self.assertIn("예정일 2026-11-20, 32일 경과", text)
        self.assertIn("[지연] 원단 입고가 2주 늦어짐", text)


class SyncExcelTest(unittest.TestCase):
    def _make_workbook(self, path):
        wb = openpyxl.Workbook()
        wb.active.title = "요약"
        wb["요약"]["B2"] = "=COUNTIF('Follow-up'!G:G,\"Pending\")"
        ws = wb.create_sheet("Follow-up")
        ws.append(sync_excel.COLUMNS)
        ws.append(["old"] * len(sync_excel.COLUMNS))
        ws.append(["old"] * len(sync_excel.COLUMNS))
        ws.append(["old"] * len(sync_excel.COLUMNS))
        ws.append(["old"] * len(sync_excel.COLUMNS))
        ws.append(["old"] * len(sync_excel.COLUMNS))
        ws.append(["old"] * len(sync_excel.COLUMNS))
        ws.append(["old"] * len(sync_excel.COLUMNS))
        ws.append(["stale"] * len(sync_excel.COLUMNS))
        wb.save(path)

    def test_writes_rows_and_keeps_other_sheets(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / "04.xlsx", Path(tmp) / "out.xlsx"
            self._make_workbook(src)
            self.assertEqual(sync_excel.main([str(FIXTURE), str(src), "-o", str(out)]), 0)

            wb = openpyxl.load_workbook(out)
            ws = wb["Follow-up"]
            rows = list(ws.iter_rows(min_row=2, values_only=True))
            self.assertEqual(rows[0][:4], (1, "Factory A", "Production", "생산 완료일 확인"))
            self.assertEqual(rows[0][8].date(), dt.date(2026, 11, 20))
            self.assertIsNone(rows[0][4])  # 요청일은 채우지 않는다
            self.assertEqual(rows[2][9], "Y")
            self.assertEqual(rows[6][6], None)  # Requested 전
            self.assertIn("Requested 전", rows[6][10])
            self.assertTrue(all(c.value is None for c in ws[9]))  # 남아 있던 행은 지워진다
            self.assertEqual(wb["요약"]["B2"].value, "=COUNTIF('Follow-up'!G:G,\"Pending\")")
            # 원본은 그대로
            self.assertEqual(openpyxl.load_workbook(src)["Follow-up"]["A2"].value, "old")

    def test_rejects_unexpected_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "04.xlsx"
            wb = openpyxl.Workbook()
            wb.active.title = "Follow-up"
            wb.active.append(["다른", "머리글"])
            wb.save(src)
            with self.assertRaises(SystemExit):
                sync_excel.main([str(FIXTURE), str(src), "-o", str(Path(tmp) / "o.xlsx")])


if __name__ == "__main__":
    unittest.main()
