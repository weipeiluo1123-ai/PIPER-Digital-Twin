#!/usr/bin/env python3
"""Run a trained PiPER 6-keypoint model on a video and write track JSON.

This is the local inference adapter. It intentionally keeps the same track
schema as the KLT/precomputed pipeline so the web viewer needs no changes.
"""
from __future__ import annotations
import argparse, json, math
from pathlib import Path
import cv2
import numpy as np

NAMES = ['base', 'shoulder', 'elbow', 'wrist', 'tool', 'tip']
DEFAULT_Q0 = [math.pi, 1.47, -1.22, 0.79, -0.03, 0.04]
DEFAULT_CAMERA = {'position': [0.95, 0.78, 1.15], 'target': [0.0, 0.3, 0.0], 'fov': 36}


def wrap(a):
    return math.atan2(math.sin(a), math.cos(a))


def q_from_points(points, first_q=None):
    vecs = []
    for i in range(len(points) - 1):
        dx = points[i + 1][0] - points[i][0]
        dy = points[i + 1][1] - points[i][1]
        if abs(dx) + abs(dy) < 1e-6:
            return None
        vecs.append(math.atan2(-dy, dx))
    rel = [vecs[0]] + [wrap(vecs[i] - vecs[i - 1]) for i in range(1, len(vecs))]
    rel = [wrap(-a) for a in rel]
    return [0.0] + rel


def smooth(prev, cur, alpha=0.55):
    if prev is None:
        return cur
    return [[alpha * c[0] + (1 - alpha) * p[0], alpha * c[1] + (1 - alpha) * p[1]]
            for p, c in zip(prev, cur)]


def infer(args):
    from ultralytics import YOLO
    model = YOLO(args.model)
    cap = cv2.VideoCapture(str(args.video))
    if not cap.isOpened():
        raise RuntimeError(f'cannot open video: {args.video}')
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    stride = max(1, int(round(fps / args.sample_fps)))
    samples = []
    prev = None
    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if frame_idx % stride == 0:
            t = frame_idx / fps
            r = model.predict(frame, imgsz=args.imgsz, conf=args.conf, verbose=False)[0]
            pts = None
            if r.keypoints is not None and len(r.keypoints) and r.keypoints.xy is not None:
                arr = r.keypoints.xy[0].cpu().numpy()
                if arr.shape[0] >= 6:
                    pts = [[float(x), float(y)] for x, y in arr[:6]]
            if pts is not None:
                prev = smooth(prev, pts, args.alpha)
                q = q_from_points(prev)
                if q is not None:
                    boxes = []
                    for x, y in prev:
                        s = max(18, min(width, height) * 0.045)
                        boxes.append([x - s / 2, y - s / 2, s, s])
                    samples.append({'t': round(t, 3), 'p': [[round(x, 1), round(y, 1)] for x, y in prev],
                                    'boxes': [[round(v, 1) for v in b] for b in boxes],
                                    'q': [round(v, 4) for v in q]})
        frame_idx += 1
    cap.release()
    if not samples:
        raise RuntimeError('model produced no 6-keypoint detections')
    track = {
        'source': args.video.name,
        'width': width, 'height': height,
        'fps': args.sample_fps, 'duration': round(samples[-1]['t'] + 1.0 / args.sample_fps, 3),
        'points': NAMES,
        'samples': samples,
    }
    args.out.write_text(json.dumps(track, ensure_ascii=False, indent=2), encoding='utf-8')
    return track


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True)
    ap.add_argument('--video', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--sample-fps', type=float, default=15.0)
    ap.add_argument('--imgsz', type=int, default=640)
    ap.add_argument('--conf', type=float, default=0.25)
    ap.add_argument('--alpha', type=float, default=0.55)
    ap.add_argument('--q0', default=','.join(str(v) for v in DEFAULT_Q0))
    ap.add_argument('--camera-json', default=json.dumps(DEFAULT_CAMERA))
    args = ap.parse_args()
    track = infer(args)
    result = {
        'status': 'ready',
        'message': 'PiPER keypoint model',
        'entry': {
            'id': f'upload-{args.video.stem}',
            'label': f'上传 · {args.video.name}',
            'source': args.video.name,
            'video': f'/uploads/{args.video.name}',
            'track': f'__TRACK_URL__',
            'width': track['width'], 'height': track['height'],
            'duration': track['duration'],
            'q0': [float(x) for x in args.q0.split(',')],
            'camera': json.loads(args.camera_json),
        },
        'analysis': {'adapter': 'piper_keypoint', 'model': args.model, 'version': '0.1'},
    }
    args.out.with_suffix('.result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'samples': len(track['samples']), 'width': track['width'], 'height': track['height']}))


if __name__ == '__main__':
    main()
