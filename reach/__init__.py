"""四码共面标尺，坐标以左上标记中心为原点，水平向右为正。"""
import cv2 as cv
import numpy as np

DICT = cv.aruco.getPredefinedDictionary(cv.aruco.DICT_4X4_50)
CORNERS = np.float32([[80, 80], [880, 80], [880, 320], [80, 320]])
SIZE = (960, 400)


def center(quad):
    # 透视下方形的中心是两条对角线的交点。
    a, b, c, d = np.c_[quad.reshape(4, 2), np.ones(4)]
    p = np.cross(np.cross(a, c), np.cross(b, d))
    return p[:2] / p[2]


def measure(frame, span=50.0, zero=15.0):
    if not (0 < span <= 1000 and 0 <= zero <= span):
        raise ValueError("请核对标记中心间距和零点偏移")
    quads, ids, _ = cv.aruco.ArucoDetector(DICT).detectMarkers(frame)
    found = {}
    for quad, i in zip(quads, [] if ids is None else ids.ravel()):
        if i in found and i in range(4):
            raise ValueError("标记编号重复")
        found[i] = center(quad)
    if not set(range(4)).issubset(found):
        raise ValueError("未找到完整的 0、1、2、3 号标记")
    src = np.float32([found[i] for i in range(4)])
    if not cv.isContourConvex(src) or cv.contourArea(src, oriented=True) < 1500:
        raise ValueError("标记顺序错误或区域太小")
    transform = cv.getPerspectiveTransform(src, CORNERS)
    board = cv.warpPerspective(frame, transform, SIZE)
    # 只在标尺中间的导轨内找绿色滑块，排除外部同色干扰。
    hsv = cv.cvtColor(board[145:256, 65:896], cv.COLOR_BGR2HSV)
    mask = cv.inRange(hsv, (36, 90, 95), (85, 255, 255))
    mask = cv.morphologyEx(mask, cv.MORPH_OPEN, np.ones((3, 3), np.uint8))
    count, _, stats, centers = cv.connectedComponentsWithStats(mask)
    candidates = [centers[i, 0] + 65 for i in range(1, count)
                  if stats[i, cv.CC_STAT_AREA] >= 160 and
                  stats[i, cv.CC_STAT_HEIGHT] >= 25 and
                  5 <= stats[i, cv.CC_STAT_WIDTH] <= 60]
    if len(candidates) != 1 or not 79 <= candidates[0] <= 881:
        raise ValueError("导轨内需有且仅有一个清晰的绿色滑块")
    x = float(candidates[0])
    cm = round((min(880, max(80, x)) - 80) * span / 800 - zero, 1)
    cv.line(board, (round(x), 116), (round(x), 291), (30, 75, 240), 2, cv.LINE_AA)
    cv.putText(board, f"{cm:+.1f} cm", (385, 366), cv.FONT_HERSHEY_DUPLEX,
               1.1, (30, 65, 215), 2, cv.LINE_AA)
    return cm, board
