"""PyQt5 离线工作台。三个核心模块也可以分别使用 python -m 运行。"""
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

import PyQt5

# 部分 Windows 环境的 Qt 不能自动发现中文安装路径下的平台插件。
plugins = Path(PyQt5.__file__).parent / "Qt5" / "plugins" / "platforms"
if plugins.is_dir():
    os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", str(plugins))

import cv2 as cv
import numpy as np
from PyQt5.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt5.QtGui import QColor, QDesktopServices, QImage, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QComboBox, QDoubleSpinBox,
    QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
    QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ledger import EVENTS, STATES, Ledger
from reach import measure
from replay import extract

ROOT = Path(__file__).resolve().parent
cv.setNumThreads(2)


def label(text="", style=""):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(style)
    return w


def button(text, handler, style=""):
    w = QPushButton(text)
    w.setObjectName(style)
    w.setCursor(Qt.PointingHandCursor)
    w.clicked.connect(lambda: handler())
    return w


def layout(*items, vertical=False, gap=10):
    box = QVBoxLayout() if vertical else QHBoxLayout()
    box.setSpacing(gap)
    box.setContentsMargins(0, 0, 0, 0)
    for item in items:
        if item is None:
            box.addStretch()
        elif isinstance(item, QWidget):
            box.addWidget(item)
        else:
            box.addLayout(item)
    return box


def panel(box, style="card", padding=18):
    w = QFrame()
    w.setObjectName(style)
    box.setContentsMargins(padding, padding, padding, padding)
    w.setLayout(box)
    return w


def number(initial, low=0, high=1000):
    w = QDoubleSpinBox()
    w.setRange(low, high)
    w.setDecimals(2)
    w.setValue(initial)
    w.setSingleStep(.5)
    return w


def preview(view, frame):
    image = cv.cvtColor(frame, cv.COLOR_BGR2RGB)
    h, w, _ = image.shape
    pix = QPixmap.fromImage(QImage(image.data, w, h, image.strides[0], QImage.Format_RGB888))
    view.setPixmap(pix.scaled(view.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))


class ClipJob(QThread):
    def __init__(self, *args):
        super().__init__()
        self.args = args
        self.error = ""

    def run(self):
        try:
            self.folder = extract(*self.args)
        except Exception as exc:
            self.error = str(exc)


class Desk(QWidget):
    def __init__(self, demo=False, data=None):
        super().__init__()
        self.demo = demo
        self.temp = TemporaryDirectory(ignore_cleanup_errors=True) if demo else None
        self.folder = Path(self.temp.name) if demo else Path(data or ROOT / "data")
        self.folder.mkdir(parents=True, exist_ok=True)
        self.db = Ledger(self.folder / "records.sqlite")
        self.job = None
        self.evidence = ""
        QApplication.setStyle("Fusion")
        self.setWindowTitle("体测工作台  /  PE Vision Lite")
        self.resize(1060, 704)
        self.setStyleSheet((ROOT / "theme.qss").read_text(encoding="utf-8"))
        self.pages = QStackedWidget()
        self.status = label("", "status")
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(0)
        self.status.setFixedHeight(40)
        self.nav = QButtonGroup(self)
        nav = layout(label("PE  /  体测工作台", "logo"), None, gap=6)
        for i, title in enumerate(["成绩台账", "视频留痕", "标尺读数"]):
            b = button(title, lambda i=i: self.go(i), "nav")
            b.setCheckable(True)
            self.nav.addButton(b, i)
            nav.addWidget(b)
        nav.addStretch()
        nav.addWidget(label("  演示模式  " if demo else "  本机存储  ", "mode"))
        self.pages.addWidget(self.build_ledger())
        self.pages.addWidget(self.build_media(False))
        self.pages.addWidget(self.build_media(True))
        body = layout(self.pages, self.status, vertical=True, gap=5)
        body.setContentsMargins(26, 14, 26, 8)
        self.setLayout(layout(panel(nav, "top", 14), body, vertical=True, gap=0))
        if demo:
            for code, event, score, state in [
                ("D001", "篮球运球", "12.87", "已确认"),
                ("D002", "立定跳远", "218", "已确认"),
                ("D003", "足球运球", "10.93", "无效"),
                ("D004", "坐位体前屈", "-2.5", ""),
                ("D005", "坐位体前屈", "14.5", ""),
            ]:
                key = self.db.add(code, event, 1, score)
                if state:
                    self.db.review(key, state)
            self.code.setText("D006")
        self.refresh()
        self.go(0)

    def go(self, page):
        self.pages.setCurrentIndex(page)
        self.nav.button(page).setChecked(True)
        self.note("演示数据仅在本次运行有效，退出后清空。导出的 CSV 会保留。" if self.demo
                  else "数据保存在本地 data 目录。请使用匿名考号。")
        if self.demo and page == 1 and not self.video:
            self.load_video(ROOT / "samples/demo.avi")
        if self.demo and page == 2 and not self.image:
            self.load_image(ROOT / "samples/ruler.png")

    def note(self, text, error=False):
        self.status.setStyleSheet("color: #b23b24" if error else "color: #366660")
        self.status.setText(str(text))

    def build_ledger(self):
        self.code, self.score, self.search = QLineEdit(), QLineEdit(), QLineEdit()
        self.code.setPlaceholderText("匿名考号")
        self.score.setPlaceholderText("输入成绩")
        self.score.setMaximumWidth(140)
        self.code.setMaximumWidth(160)
        self.event = QComboBox()
        self.event.addItems(EVENTS.keys())
        self.unit = label("cm")
        self.event.currentTextChanged.connect(lambda e: self.unit.setText(EVENTS[e]))
        self.attempt = QSpinBox()
        self.attempt.setRange(1, 99)
        self.attempt.setMinimumWidth(92)
        self.attempt.setPrefix("第 ")
        self.attempt.setSuffix(" 轮")
        self.attach = button("关联文件", self.choose_evidence)
        form = layout(self.code, self.event, self.attempt, self.score, self.unit,
                      None, self.attach, button("保存成绩", self.save, "primary"))
        self.search.setPlaceholderText("搜索考号")
        self.search.setMaximumWidth(170)
        self.filter = QComboBox()
        self.filter.addItems(["全部状态", *STATES])
        self.search.textChanged.connect(self.refresh)
        self.filter.currentTextChanged.connect(self.refresh)
        self.summary = label("", "count")
        tools = layout(label("成绩列表", "sub"), self.summary, None, self.search,
                       self.filter, button("导出 CSV", self.export))
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["日期", "考号", "项目", "轮次", "成绩", "留痕", "状态"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setHighlightSections(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(43)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.itemSelectionChanged.connect(self.selection)
        self.open_btn = button("查看留痕", self.open_file)
        self.reject = button("标记无效", lambda: self.review("无效"), "danger")
        self.confirm = button("确认成绩", lambda: self.review("已确认"), "primary")
        actions = layout(self.open_btn, label("复核后将锁定本轮成绩", "muted"),
                         None, self.reject, self.confirm)
        self.stats = label("", "stats")
        banner = layout(label("成绩登记", "title"), None, self.stats)
        card = panel(layout(tools, self.table, actions, vertical=True, gap=12))
        return panel(layout(banner, panel(form), card, vertical=True, gap=14), "page", 0)

    def criteria(self):
        return self.search.text(), self.filter.currentText() if self.filter.currentIndex() else ""

    def refresh(self):
        rows = self.db.rows(*self.criteria())
        self.table.clearSelection()
        self.records = rows
        self.table.setRowCount(len(rows))
        self.summary.setText(f"{len(rows)} 条")
        colors = {"待复核": "#a7660b", "已确认": "#00775d", "无效": "#b24632"}
        for i, r in enumerate(rows):
            fields = [r["day"], r["code"], r["event"], str(r["attempt"]),
                      r["score"]+" "+EVENTS[r["event"]], "已关联" if r["evidence"] else "—", r["state"]]
            for j, text in enumerate(fields):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                if j == 6:
                    item.setForeground(QColor(colors[text]))
                self.table.setItem(i, j, item)
        all_rows = self.db.rows()
        self.stats.setText("      ".join(f"{s}  {sum(r['state']==s for r in all_rows)}" for s in STATES))
        if rows:
            self.table.selectRow(0)
        self.selection()

    def selection(self):
        selected = self.table.selectionModel().selectedRows()
        self.current = self.records[selected[0].row()] if selected else None
        pending = bool(self.current and self.current["state"] == "待复核")
        self.confirm.setEnabled(pending)
        self.reject.setEnabled(pending)
        self.open_btn.setEnabled(bool(self.current and self.current["evidence"]))

    def bind(self, path=""):
        self.evidence = str(path)
        self.attach.setText("解除关联" if path else "关联文件")
        self.attach.setToolTip(self.evidence)

    def choose_evidence(self):
        if self.evidence:
            self.bind()
        else:
            path, _ = QFileDialog.getOpenFileName(self, "选择留痕文件", "", "视频或图片 (*.avi *.mp4 *.png *.jpg *.jpeg)")
            self.bind(path)

    def save(self):
        try:
            self.db.add(self.code.text(), self.event.currentText(), self.attempt.value(),
                        self.score.text(), self.evidence)
        except (ValueError, sqlite3.Error) as exc:
            self.note(exc, True)
            return
        self.search.clear()
        self.filter.setCurrentIndex(0)
        self.score.clear()
        self.code.clear()
        self.bind()
        self.refresh()
        self.note("成绩已保存，等待人工复核。")

    def review(self, result):
        try:
            self.db.review(self.current["id"], result)
            self.note("复核完成，记录已锁定。")
        except (ValueError, sqlite3.Error) as exc:
            self.note(exc, True)
        self.refresh()
        self.table.clearSelection()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出筛选结果", "scores.csv", "CSV (*.csv)")
        if path:
            try:
                count = self.db.export(path, *self.criteria())
                self.note(f"已导出 {count} 条记录到 {path}")
            except OSError as exc:
                self.note(exc, True)

    def open_file(self):
        path = Path(self.current["evidence"])
        if path.is_file() and path.suffix.lower() in {".avi", ".mp4", ".png", ".jpg", ".jpeg"}:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent if path.name == "event.png" else path)))
        else:
            self.note("文件已移动或格式无法打开。", True)

    def build_media(self, ruler):
        view = label("选择本机文件以预览", "preview")
        view.setFixedSize(630, 320)
        view.setAlignment(Qt.AlignCenter)
        filename = label("尚未选择文件", "muted")
        result = label("等待处理", "result")
        if ruler:
            self.image = None
            self.rview, self.rname, self.rresult = view, filename, result
            self.span, self.zero = number(50, .01), number(15)
            self.fill = button("带入台账", self.transfer)
            self.fill.setEnabled(False)
            self.span.valueChanged.connect(self.reset_measure)
            self.zero.valueChanged.connect(self.reset_measure)
            title = "坐位体前屈读数"
            hint = "按左上、右上、右下、左下放置 0–3 号标记，读绿色滑块中心。"
            controls = layout(label("左右码中心间距  /  cm", "muted"), self.span,
                              label("左码中心到零点  /  cm", "muted"), self.zero, None,
                              result, button("校正并读数", self.read, "primary"), self.fill,
                              vertical=True)
            pick = button("选择图片", lambda: self.pick(True))
        else:
            self.video = None
            self.vview, self.vname, self.vresult = view, filename, result
            self.second, self.radius = number(2.5, 0, 86400), number(1, .01, 10)
            self.clip = button("截取片段", self.start_clip, "primary")
            self.inspect = button("用事件帧测距", self.send_frame)
            self.inspect.setEnabled(False)
            self.use_clip = button("关联至台账", self.link_clip)
            self.use_clip.setEnabled(False)
            self.second.valueChanged.connect(self.reset_clip)
            self.radius.valueChanged.connect(self.reset_clip)
            title = "视频留痕"
            hint = "输入动作发生的时间，保存前后短片、事件原图与帧号索引。"
            controls = layout(label("事件时间  /  秒", "muted"), self.second,
                              label("前后各保留  /  秒", "muted"), self.radius, None,
                              result, self.clip, layout(self.inspect, self.use_clip), vertical=True)
            pick = button("选择视频", lambda: self.pick(False))
        info = layout(label(title, "title"), None, pick)
        left = panel(layout(view, filename, vertical=True, gap=12))
        return panel(layout(info, label(hint, "muted"), layout(left, panel(controls), gap=16),
                            None, vertical=True, gap=18), "page", 0)

    def pick(self, ruler):
        types = "图片 (*.jpg *.png *.jpeg)" if ruler else "视频 (*.mp4 *.avi *.mov *.mkv)"
        path, _ = QFileDialog.getOpenFileName(self, "打开文件", "", types)
        if path:
            (self.load_image if ruler else self.load_video)(Path(path))

    def reset_clip(self):
        self.inspect.setEnabled(False)
        self.vresult.setText("等待截取")
        self.use_clip.setEnabled(False)
        self.vview.setText("截取后显示事件帧")
        if self.video:
            self.vname.setText(self.video.name[:48])

    def load_video(self, path):
        self.video = path
        self.vname.setText(path.name[:55])
        self.reset_clip()
        cap = cv.VideoCapture(str(path))
        try:
            ok, frame = cap.read()
            fps = cap.get(cv.CAP_PROP_FPS)
            if ok and fps > 0:
                preview(self.vview, frame)
                self.vresult.setText(f"{cap.get(cv.CAP_PROP_FRAME_COUNT)/fps:.2f} s   /   {fps:.2f} fps")
                self.vname.setText("首帧预览    " + path.name[:48])
            else:
                self.note("无法读取视频。", True)
        finally:
            cap.release()

    def start_clip(self):
        if not self.video:
            self.note("请先选择视频。", True)
            return
        self.reset_clip()
        self.pages.widget(1).setEnabled(False)
        self.vresult.setText("正在截取…")
        self.job = ClipJob(self.video, self.second.value(), self.radius.value(), self.folder / "clips")
        self.job.finished.connect(self.finish_clip)
        self.job.start()

    def finish_clip(self):
        self.pages.widget(1).setEnabled(True)
        self.vresult.setText("截取失败")
        if self.job.error:
            self.note(self.job.error, True)
            return
        try:
            folder = self.job.folder
            info = json.loads((folder / "event.json").read_text(encoding="utf-8"))
            self.frame_path = folder / "event.png"
            preview(self.vview, self.decode(self.frame_path))
            self.vname.setText(f"事件帧  {info['event_frame']}    /    {self.video.name[:45]}")
            self.vresult.setText(f"{info['actual_s']:.2f} s   /   共 {info['frames']} 帧")
            self.inspect.setEnabled(True)
            self.use_clip.setEnabled(True)
            self.note("已生成临时演示片段，退出后清空。" if self.demo else f"已保存至 {folder}")
        except (OSError, ValueError, cv.error) as exc:
            self.note(exc, True)

    def link_clip(self):
        self.go(0)
        self.bind(self.frame_path)
        self.note("已关联事件原图和短片，请填写成绩后保存。")

    def send_frame(self):
        self.go(2)
        self.load_image(self.frame_path)

    @staticmethod
    def decode(path):
        frame = cv.imdecode(np.fromfile(path, np.uint8), cv.IMREAD_COLOR)
        if frame is None:
            raise ValueError("图片解码失败")
        return frame

    def reset_measure(self):
        self.fill.setEnabled(False)
        self.rresult.setText("等待测距")
        if self.image:
            preview(self.rview, self.source)
            self.rname.setText("原始画面    " + self.image.name[:45])

    def load_image(self, path):
        self.image = None
        self.reset_measure()
        self.rview.clear()
        self.rname.clear()
        try:
            self.source = self.decode(path)
            self.image = path
            self.rname.setText("原始画面    " + path.name[:45])
            preview(self.rview, self.source)
        except (OSError, ValueError, cv.error) as exc:
            self.note(exc, True)

    def read(self):
        self.reset_measure()
        if not self.image:
            self.note("请先选择标尺照片。", True)
            return
        try:
            self.cm, board = measure(self.source, self.span.value(), self.zero.value())
            self.rresult.setText(f"{self.cm:+.1f} cm")
            self.rname.setText("透视校正    /    红线为滑块中心    /    " + self.image.name[:30])
            preview(self.rview, board)
            self.fill.setEnabled(True)
            self.note("请核对红线位置与标定参数，确认无误后带入台账。")
        except (ValueError, cv.error) as exc:
            self.note(exc, True)

    def transfer(self):
        self.go(0)
        self.event.setCurrentIndex(0)
        self.score.setText(f"{self.cm:.1f}")
        self.bind(self.image)
        self.note("已关联原图。请核对考号与轮次，再保存成绩。")

    def closeEvent(self, event):
        if self.job and self.job.isRunning():
            self.note("正在写入视频，请在完成后退出。", True)
            event.ignore()
            return
        self.db.conn.close()
        if self.temp:
            self.temp.cleanup()
        event.accept()


if __name__ == "__main__":
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = QApplication(sys.argv)
    desk = Desk(demo="--demo" in sys.argv or "--check" in sys.argv)
    if "--check" in sys.argv:
        desk.setAttribute(Qt.WA_DontShowOnScreen)
        desk.show()
        app.processEvents()
        desk.close()
        print("Desktop startup OK")
    else:
        desk.show()
        sys.exit(app.exec_())
