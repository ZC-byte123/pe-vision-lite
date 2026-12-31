import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ledger import Ledger, normalize


class Records(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = Ledger(self.folder / "成绩.sqlite")
        self.addCleanup(self.db.conn.close)

    def test_persistent_review(self):
        key = self.db.add("st-03", "坐位体前屈", 1, "-3.5")
        self.db.review(key, "已确认")
        reopened = Ledger(self.folder / "成绩.sqlite")
        self.addCleanup(reopened.conn.close)
        r = reopened.rows("st-03", "已确认")[0]
        self.assertEqual((r["score"], r["code"]), ("-3.5", "ST-03"))
        with self.assertRaises(ValueError):
            reopened.review(key, "无效")

    def test_unique_attempt(self):
        self.db.add("A01", "篮球运球", 1, "12.08")
        with self.assertRaises(ValueError):
            self.db.add(" a01 ", "篮球运球", 1, "12.01")
        self.db.add("A01", "篮球运球", 2, "12.01")
        self.assertEqual(len(self.db.rows()), 2)

    def test_invalid_fields(self):
        for score in ("NaN", "Infinity", "-1", "0", "12.345", "空"):
            with self.subTest(score=score), self.assertRaises(ValueError):
                normalize("足球运球", score)
        for code in ("=1+2", "", "-A", "B C"):
            with self.subTest(code=code), self.assertRaises(ValueError):
                self.db.add(code, "立定跳远", 1, 123)
        with self.assertRaises(ValueError):
            self.db.add("A1", "立定跳远", 1, 123, self.folder / "absent.jpg")

    def test_filtered_csv(self):
        self.db.add("A1", "立定跳远", 2, 185)
        entry = self.db.add("A2", "篮球运球", 1, 12)
        self.db.review(entry, "无效")
        path = self.folder / "汇总.csv"
        self.assertEqual(self.db.export(path, "A", "无效"), 1)
        with path.open(encoding="utf-8-sig") as file:
            row, = list(csv.DictReader(file))
        self.assertEqual([row[k] for k in ("考号", "成绩", "单位")], ["A2", "12.00", "s"])
