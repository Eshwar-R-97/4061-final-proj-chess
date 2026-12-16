"""Click the four corners of the playing area once per video (the camera does not move).

  python -m scripts.calibrate_video data/game/videos/overhead.mov [--frame 0]

Click, in this order, the OUTER corner of square a1, h1, h8, a8 (the corners of the 8×8 grid,
not of the wooden frame). Then a warped top-down view with the grid is shown so you can check;
the corners are saved to <video>.corners.json.
"""
import argparse
import sys

import cv2
import matplotlib.pyplot as plt
import numpy as np

from chessvision.tracker.geometry import CORNER_ORDER, homography, save_corners, warp
from chessvision.tracker.video import read_frame, video_info


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--frame", type=int, default=0, help="frame to click on (default: first)")
    ap.add_argument("--corners", help='skip clicking: "x,y x,y x,y x,y" in frame pixels, a1 h1 h8 a8')
    ap.add_argument("--check", help="save the warped check image to this file instead of showing it")
    args = ap.parse_args()
    print(video_info(args.video))
    img = cv2.cvtColor(read_frame(args.video, args.frame), cv2.COLOR_BGR2RGB)

    if args.corners:
        pts = [tuple(map(float, p.split(","))) for p in args.corners.split()]
    else:
        fig, ax = plt.subplots(figsize=(11, 8))
        ax.imshow(img)
        ax.set_title("Click the outer corners of squares: " + " → ".join(CORNER_ORDER))
        pts = plt.ginput(4, timeout=0)
        plt.close(fig)
    if len(pts) != 4:
        print("need 4 clicks", file=sys.stderr)
        return 1
    corners = np.array(pts, dtype=np.float32)

    top = warp(img, homography(corners))
    for k in range(9):
        cv2.line(top, (k * 64, 0), (k * 64, 511), (255, 0, 0), 1)
        cv2.line(top, (0, k * 64), (511, k * 64), (255, 0, 0), 1)
    fig, ax = plt.subplots(figsize=(7, 7))
    ax.imshow(top)
    ax.set_title("Check: a8 top-left, h1 bottom-right, grid on the squares. Close to save.")
    ax.set_xticks([32 + 64 * i for i in range(8)], list("abcdefgh"))
    ax.set_yticks([32 + 64 * i for i in range(8)], [str(8 - i) for i in range(8)])
    if args.check:
        fig.savefig(args.check, dpi=100)
        plt.close(fig)
    else:
        plt.show()
    print(f"saved {save_corners(args.video, corners, args.frame)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
