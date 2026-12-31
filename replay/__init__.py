"""从本地恒帧率视频截取事件附近的画面，逐帧处理并限制输出分辨率。"""
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import cv2 as cv


def extract(path, second, radius=1.0, output="output"):
    if not (math.isfinite(second) and second >= 0 and 0 < radius <= 10):
        raise ValueError("请填写非负事件时间和 0 到 10 秒之间的正数半径")
    root = Path(output)
    root.mkdir(exist_ok=True, parents=True)
    cap = cv.VideoCapture(str(path))
    writer = cv.VideoWriter()
    try:
        if not cap.isOpened():
            raise ValueError("视频无法打开，请检查路径或视频格式")
        fps = cap.get(cv.CAP_PROP_FPS)
        total = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
        if not 0 < fps <= 240 or total < 1:
            raise ValueError("请使用已知帧数、帧率不超过 240 的恒帧率视频")
        if second >= total / fps:
            raise ValueError(f"时间超出视频长度（{total/fps:.2f} 秒）")
        event = min(total - 1, round(second * fps))
        half = round(radius * fps)
        start, end = max(0, event-half), min(total-1, event+half)
        if start and not cap.set(cv.CAP_PROP_POS_FRAMES, start):
            raise ValueError("此视频不支持按帧定位")
        with TemporaryDirectory(dir=root) as temp:
            folder = Path(temp)
            try:
                for index in range(start, end + 1):
                    ok, frame = cap.read()
                    if not ok:
                        raise ValueError(f"第 {index} 帧解码失败，已取消导出")
                    if index == start:
                        h, w = frame.shape[:2]
                        scale = min(1, 960 / max(h, w))
                        size = (int(w*scale)//2*2, int(h*scale)//2*2)
                        writer.open(str(folder / "clip.avi"), cv.VideoWriter_fourcc(*"MJPG"), fps, size)
                        if not writer.isOpened():
                            raise ValueError("无法写入 MJPEG 视频")
                    if index == event:
                        cv.imencode(".png", frame)[1].tofile(folder / "event.png")
                    if (frame.shape[1], frame.shape[0]) != size:
                        frame = cv.resize(frame, size, interpolation=cv.INTER_AREA)
                    writer.write(frame)
            finally:
                writer.release()
            check = cv.VideoCapture(str(folder / "clip.avi"))
            try:
                if not check.isOpened() or int(check.get(cv.CAP_PROP_FRAME_COUNT)) != end-start+1:
                    raise ValueError("导出帧数不符，请检查磁盘空间和编码器")
            finally:
                check.release()
            info = dict(fps=fps, requested_s=second, event_frame=event,
                        actual_s=event/fps, first_frame=start, last_frame=end,
                        frames=end-start+1, clip_size=size)
            (folder / "event.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
            result = root / f"event-{uuid4().hex[:12]}"
            folder.rename(result)
            return result
    finally:
        cap.release()
