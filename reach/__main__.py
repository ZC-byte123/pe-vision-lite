import argparse
from pathlib import Path

import cv2 as cv
import numpy as np

from . import measure

parser = argparse.ArgumentParser(description="校正四码标尺并读出绿色滑块中心位置")
parser.add_argument("image", type=Path)
parser.add_argument("--span", type=float, default=50, help="左右标记中心间距 cm")
parser.add_argument("--zero", type=float, default=15, help="零点距左标记中心 cm")
parser.add_argument("--out", type=Path, default=Path("output/reading.png"))
args = parser.parse_args()
try:
    frame = cv.imdecode(np.fromfile(args.image, dtype=np.uint8), cv.IMREAD_COLOR)
    if frame is None:
        raise ValueError("无法解码图片")
    score, board = measure(frame, args.span, args.zero)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    cv.imencode(".png", board)[1].tofile(args.out)
    print(f"{score:+.1f} cm → {args.out}")
except (ValueError, OSError, cv.error) as exc:
    parser.error(str(exc))
