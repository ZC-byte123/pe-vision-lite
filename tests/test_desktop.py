import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from desktop import QApplication, Desk, Qt


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def shot(self, name):
        self.app.processEvents()
        if os.getenv("PE_SCREENSHOTS"):
            self.assertTrue(self.window.grab().save(str(Path("docs") / f"{name}.png")))

    def test_demo_flow(self):
        w = self.window = Desk(demo=True)
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.show()
        self.app.processEvents()
        self.shot("ledger")
        w.go(1)
        w.start_clip()
        self.assertTrue(w.job.wait(15000))
        self.app.processEvents()
        self.assertTrue(w.inspect.isEnabled(), w.status.text())
        self.shot("replay")
        w.send_frame()
        w.read()
        self.assertTrue(w.fill.isEnabled(), w.status.text())
        self.assertEqual(w.cm, 14.5)
        self.shot("reach")
        w.transfer()
        w.save()
        self.assertEqual(w.current["code"], "D006")
        self.assertEqual(w.current["state"], "待复核")
        self.assertTrue(Path(w.current["evidence"]).exists())
        w.review("已确认")
        self.assertEqual(w.db.rows("D006")[0]["state"], "已确认")
        self.assertIsNone(w.current)
        self.assertFalse(w.confirm.isEnabled())
        w.search.setText("ABC")
        self.assertIsNone(w.current)
        w.go(2)
        w.span.setValue(48)
        self.assertFalse(w.fill.isEnabled())
