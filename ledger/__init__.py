"""本地体测台账。只依赖 Python 标准库。"""
import csv
import re
import sqlite3
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

EVENTS = {"坐位体前屈": "cm", "立定跳远": "cm", "篮球运球": "s", "足球运球": "s"}
STATES = ("待复核", "已确认", "无效")


def normalize(event, value):
    if event not in EVENTS:
        raise ValueError("请选择体测项目")
    try:
        score = Decimal(str(value).strip())
    except InvalidOperation:
        raise ValueError("请填写数字成绩") from None
    if not score.is_finite() or score.copy_abs() > 9999:
        raise ValueError("成绩超出录入范围")
    if event != "坐位体前屈" and score <= 0:
        raise ValueError("该项目成绩必须大于零")
    places = 1 if EVENTS[event] == "cm" else 2
    if round(score, places) != score:
        raise ValueError(f"请最多保留 {places} 位小数")
    return f"{score:.{places}f}"


class Ledger:
    def __init__(self, path):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS attempts(
            id INTEGER PRIMARY KEY, day TEXT NOT NULL, code TEXT NOT NULL,
            event TEXT NOT NULL, attempt INTEGER NOT NULL, score TEXT NOT NULL,
            evidence TEXT NOT NULL, state TEXT NOT NULL DEFAULT '待复核',
            reviewed_at TEXT, UNIQUE(day,code,event,attempt)
        );
        """)

    def add(self, code, event, attempt, score, evidence=""):
        code = code.strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,31}", code):
            raise ValueError("考号用 1–32 位字母或数字，可在中间加入 - 或 _")
        if type(attempt) is not int or not 1 <= attempt <= 99:
            raise ValueError("轮次应为 1 到 99 的整数")
        score = normalize(event, score)
        if evidence and not Path(evidence).is_file():
            raise ValueError("找不到所选留痕文件")
        path = str(Path(evidence).resolve()) if evidence else ""
        try:
            with self.conn:
                cursor = self.conn.execute("""
                    INSERT INTO attempts(day,code,event,attempt,score,evidence)
                    VALUES(?,?,?,?,?,?)""",
                    (date.today().isoformat(), code, event, attempt, score, path))
                return cursor.lastrowid
        except sqlite3.IntegrityError as exc:
            raise ValueError("当天已有相同考号、项目和轮次，请核对轮次") from exc

    def review(self, row_id, state):
        if state not in STATES[1:]:
            raise ValueError("复核结果无效")
        with self.conn:
            change = self.conn.execute("""
                UPDATE attempts SET state=?, reviewed_at=?
                WHERE id=? AND state='待复核'""",
                (state, datetime.now().isoformat(timespec="seconds"), row_id))
            if not change.rowcount:
                raise ValueError("该记录已复核或不存在")

    def rows(self, query="", state=""):
        return self.conn.execute("""
            SELECT * FROM attempts WHERE instr(code,?)>0 AND (?='' OR state=?)
            ORDER BY id DESC""", (query.strip().upper(), state, state)).fetchall()

    def export(self, path, query="", state=""):
        rows = self.rows(query, state)
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(["日期", "考号", "项目", "轮次", "成绩", "单位", "复核状态", "复核时间", "已关联留痕"])
            for r in rows:
                writer.writerow([r["day"], r["code"], r["event"], r["attempt"], r["score"],
                                 EVENTS[r["event"]], r["state"], r["reviewed_at"],
                                 "是" if r["evidence"] else "否"])
        return len(rows)
