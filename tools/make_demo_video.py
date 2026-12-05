#!/usr/bin/env python3
"""Re-encode a video to a browser-friendly H.264 clip. Optional crop."""
from pathlib import Path
import argparse
import cv2
import imageio_ffmpeg

ap = argparse.ArgumentParser()
ap.add_argument('--source', type=Path,
                default=Path('datasets/piper_videos/piper_view.mp4'))
ap.add_argument('--output', type=Path, default=Path('datasets/piper_videos/piper_view_web.mp4'))
ap.add_argument('--width', type=int, default=720)
ap.add_argument('--height', type=int, default=736)
ap.add_argument('--crop', default='', help='x0:y0:x1:y1; empty = full frame')
args = ap.parse_args()
if args.source.resolve() == args.output.resolve():
    raise SystemExit('source and output must differ')
cap = cv2.VideoCapture(str(args.source))
if not cap.isOpened():
    raise SystemExit(f'cannot open {args.source}')
writer = imageio_ffmpeg.write_frames(
    str(args.output), size=(args.width, args.height), fps=30,
    codec='libx264', pix_fmt_in='rgb24', pix_fmt_out='yuv420p',
    output_params=['-movflags', '+faststart', '-crf', '20'])
writer.send(None)
count = 0
for i in range(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), 2):
    cap.set(cv2.CAP_PROP_POS_FRAMES, i)
    ok, frame = cap.read()
    if not ok:
        break
    if args.crop:
        x0, y0, x1, y1 = [int(v) for v in args.crop.split(':')]
        frame = frame[y0:y1, x0:x1]
    img = cv2.resize(frame, (args.width, args.height), interpolation=cv2.INTER_AREA)
    writer.send(cv2.cvtColor(img, cv2.COLOR_BGR2RGB).tobytes())
    count += 1
writer.close()
cap.release()
print(f'wrote {args.output} ({count} frames @ 30 fps)')
