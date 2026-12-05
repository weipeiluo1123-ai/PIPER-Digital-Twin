#!/usr/bin/env python3
"""Add all validated library tracks as real-domain YOLO-pose labels.

This is the bridge from the 16 manually-seeded tracks to fine-tuning data.
"""
from __future__ import annotations
import argparse, json, shutil
from pathlib import Path
import cv2

ROOT = Path(__file__).resolve().parent.parent
NAMES = ['base', 'shoulder', 'elbow', 'wrist', 'tool', 'tip']


def normalize_box(boxes, w, h):
    xs = [b[0] for b in boxes]; ys = [b[1] for b in boxes]
    x1 = max(b[0] + b[2] for b in boxes); y1 = max(b[1] + b[3] for b in boxes)
    x0, y0 = min(xs), min(ys)
    return ((x0 + x1) / 2 / w, (y0 + y1) / 2 / h, (x1 - x0) / w, (y1 - y0) / h)


def add_entry(ds, entry, repeat, val_ids):
    track = json.loads((ROOT / entry['track']).read_text(encoding='utf-8'))
    video_path = ROOT / entry['video']
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        print('skip unreadable', entry['id'], video_path); return 0
    split = 'val' if entry['id'] in val_ids else 'train'
    img_dir = ds / 'images' / split; lbl_dir = ds / 'labels' / split
    img_dir.mkdir(parents=True, exist_ok=True); lbl_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for s in track['samples']:
        cap.set(cv2.CAP_PROP_POS_MSEC, s['t'] * 1000.0)
        ok, frame = cap.read()
        if not ok: continue
        if (frame.shape[1], frame.shape[0]) != (track['width'], track['height']):
            frame = cv2.resize(frame, (track['width'], track['height']))
        w, h = track['width'], track['height']
        for r in range(repeat):
            name = f'{entry["id"]}_{n:05d}_{r}'
            cv2.imwrite(str(img_dir / f'{name}.jpg'), frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
            kp = []
            for (x, y) in s['p']:
                kp += [x / w, y / h, 2]
            cx, cy, bw, bh = normalize_box(s['boxes'], w, h)
            line = f'0 {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f} ' + ' '.join(f'{v:.6f}' for v in kp)
            (lbl_dir / f'{name}.txt').write_text(line + '\n')
        n += 1
    cap.release()
    print(entry['id'], split, n, 'frames x', repeat)
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dataset', type=Path, required=True)
    ap.add_argument('--repeat', type=int, default=5)
    ap.add_argument('--val-ids', default='right5,left5')
    args = ap.parse_args()
    val_ids = set(x.strip() for x in args.val_ids.split(',') if x.strip())
    library = json.loads((ROOT / 'data/library.json').read_text(encoding='utf-8'))
    for split in ('train', 'val'):
        (args.dataset / 'images' / split).mkdir(parents=True, exist_ok=True)
        (args.dataset / 'labels' / split).mkdir(parents=True, exist_ok=True)
    total = 0
    for entry in library['entries']:
        total += add_entry(args.dataset, entry, args.repeat, val_ids)
    print('total frames', total)
    cfg = f"""path: {args.dataset.resolve()}
train: images/train
val: images/val
kpt_shape: [6, 3]
names:
  0: piper
"""
    (args.dataset / 'data.yaml').write_text(cfg)
    print('wrote', args.dataset / 'data.yaml')


if __name__ == '__main__':
    main()
