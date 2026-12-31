"""生成已知位置的测试板和 5 秒合成视频，便于在无摄像头时跑通流程。"""
from pathlib import Path

import cv2 as cv
import numpy as np

from . import CORNERS, DICT, SIZE

INK = (65, 52, 22)
PROJECT = cv.getPerspectiveTransform(
    np.float32([[0, 0], [959, 0], [959, 399], [0, 399]]),
    np.float32([[65, 61], [774, 15], [841, 343], [37, 379]]))


def fixture(cm, missing=None, extra=False):
    board = np.full((SIZE[1], SIZE[0], 3), (240, 247, 250), np.uint8)
    for index, (x, y) in enumerate(CORNERS.astype(int)):
        if index != missing:
            marker = cv.aruco.generateImageMarker(DICT, index, 84)
            board[y-42:y+42, x-42:x+42] = cv.cvtColor(marker, cv.COLOR_GRAY2BGR)
    cv.putText(board, "REACH   /   50 CM", (175, 65), 0, .8, INK, 2, cv.LINE_AA)
    cv.putText(board, "SYNTHETIC", (636, 63), 0, .65, (119, 115, 96), 2, cv.LINE_AA)
    cv.rectangle(board, (56, 166), (904, 234), INK, -1)
    cv.line(board, (62, 200), (898, 200), (145, 160, 158), 2)
    for tick in range(-15, 36):
        x = 320 + 16 * tick
        big = tick % 5 == 0
        cv.line(board, (x, 157), (x, 129 if big else 144), INK, 2)
        if big and -15 < tick < 35:
            cv.putText(board, str(tick), (x-10, 117), 0, .65, INK, 2, cv.LINE_AA)
    for pos in ([cm, -8] if extra else [cm]):
        if pos is not None:
            x = round(320 + 16 * pos)
            cv.rectangle(board, (x-12, 151), (x+12, 249), (44, 236, 96), -1)
    return cv.warpPerspective(board, PROJECT, (880, 400), borderValue=INK)


if __name__ == "__main__":
    folder = Path("samples")
    folder.mkdir(exist_ok=True)
    cv.imencode(".png", fixture(14.5))[1].tofile(folder / "ruler.png")
    video = cv.VideoWriter(str(folder / "demo.avi"), cv.VideoWriter_fourcc(*"MJPG"),
                           20, (880, 400))
    if not video.isOpened():
        raise RuntimeError("无法初始化 MJPEG 编码器")
    try:
        for i in range(100):
            cm = 14.5 - 17 * min(1, max(0, abs(i-50)-8) / 35)
            video.write(fixture(cm))
    finally:
        video.release()
