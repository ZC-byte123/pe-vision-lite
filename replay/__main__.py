import argparse
import cv2 as cv
from . import extract

parser = argparse.ArgumentParser(description="导出事件原图、短片和帧号索引")
parser.add_argument("video")
parser.add_argument("--at", type=float, required=True, help="事件发生时间，单位为秒")
parser.add_argument("--radius", type=float, default=1, help="事件前后各保留的秒数")
parser.add_argument("--out", default="output")
args = parser.parse_args()
try:
    print(extract(args.video, args.at, args.radius, args.out))
except (ValueError, OSError, cv.error) as exc:
    parser.error(str(exc))
