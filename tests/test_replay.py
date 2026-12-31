import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2 as cv
import numpy as np

from reach import measure
from replay import extract

VIDEO = Path(__file__).resolve().parents[1] / "samples/demo.avi"


class Video(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "测试 片段"

    def clip(self, second, radius=1):
        folder = extract(VIDEO, second, radius, self.root)
        info = json.loads((folder / "event.json").read_text())
        cap = cv.VideoCapture(str(folder / "clip.avi"))
        try:
            count = 0
            while cap.read()[0]:
                count += 1
            self.assertEqual(count, info["frames"])
        finally:
            cap.release()
        return folder, info

    def test_index_and_reading(self):
        folder, info = self.clip(2.5)
        self.assertEqual((info["first_frame"], info["event_frame"], info["last_frame"]), (30, 50, 70))
        image = cv.imdecode(np.fromfile(folder / "event.png", np.uint8), cv.IMREAD_COLOR)
        self.assertEqual(measure(image)[0], 14.5)

    def test_clip_boundaries(self):
        self.assertEqual(self.clip(0)[1]["frames"], 21)
        self.assertEqual(self.clip(4.99)[1]["frames"], 21)

    def test_bad_input(self):
        for second, radius in [(-1, 1), (5, 1), (0, 0), (1, 11)]:
            with self.assertRaises(ValueError):
                extract(VIDEO, second, radius, self.root)
        self.assertEqual(list(self.root.iterdir()), [])
