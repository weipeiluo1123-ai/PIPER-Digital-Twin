#!/usr/bin/env python3
"""Generate synthetic PiPER 6-keypoint images with PyBullet.

Keypoints (consistent order):
  base, shoulder, elbow, wrist, tool, tip

The URDF is the official PiPER + AGX gripper; models/piper/piper_synth.urdf
uses the STL meshes so PyBullet can render it. This script is intentionally
simple: random joint angles, random camera, table/background/lighting, and
labels from projected link-frame origins.
"""
from __future__ import annotations
import argparse, math, os, random
from pathlib import Path
import cv2
import numpy as np
import pybullet as p
import pybullet_data

KEY_LINKS = {'base': 0, 'shoulder': 2, 'elbow': 3, 'wrist': 4, 'tool': 6, 'tip': 10}
NAMES = list(KEY_LINKS)


def make_scene(seed: int):
    p.connect(p.DIRECT)
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setGravity(0, 0, -9.8)
    p.loadURDF('plane.urdf')
    rid = p.loadURDF('models/piper/piper_synth.urdf', useFixedBase=True)
    rng = random.Random(seed)
    for link in range(-1, p.getNumJoints(rid)):
        shade = rng.uniform(0.12, 0.26)
        try:
            p.changeVisualShape(rid, link, rgbaColor=[shade, shade, shade * 1.04, 1])
        except Exception:
            pass
    # table: a brown/gray box in front of the base
    tx, ty, tz = 0.0, 0.0, -0.025
    col = p.createCollisionShape(p.GEOM_BOX, halfExtents=[0.55, 0.55, 0.025])
    vis = p.createVisualShape(p.GEOM_BOX, halfExtents=[0.55, 0.55, 0.025],
                              rgbaColor=[rng.uniform(.35, .6), rng.uniform(.28, .5), rng.uniform(.2, .4), 1])
    p.createMultiBody(0, col, vis, [tx, ty, tz])
    # back wall / side panel
    for x, y, z, sx, sy, sz in [(0, 0.85, 0.6, 1.2, 0.03, 0.8), (0.95, 0, 0.6, 0.03, 1.2, 0.8)]:
        c = p.createCollisionShape(p.GEOM_BOX, halfExtents=[sx / 2, sy / 2, sz / 2])
        v = p.createVisualShape(p.GEOM_BOX, halfExtents=[sx / 2, sy / 2, sz / 2],
                                rgbaColor=[rng.uniform(.55, .9), rng.uniform(.6, .9), rng.uniform(.65, .95), 1])
        p.createMultiBody(0, c, v, [x, y, z])
    # clutter on table, avoid the robot base area
    for _ in range(rng.randint(0, 4)):
        cx = rng.uniform(-0.45, 0.45); cy = rng.uniform(-0.3, 0.35)
        if abs(cx) < 0.12 and abs(cy) < 0.12:
            continue
        hx = rng.uniform(0.015, 0.08); hy = rng.uniform(0.015, 0.08); hz = rng.uniform(0.01, 0.05)
        c = p.createCollisionShape(p.GEOM_BOX, halfExtents=[hx, hy, hz])
        v = p.createVisualShape(p.GEOM_BOX, halfExtents=[hx, hy, hz],
                                rgbaColor=[rng.random(), rng.random(), rng.random(), 1])
        p.createMultiBody(0, c, v, [cx, cy, hz])
    return rid, rng


def project(proj, view, xyz, w, h):
    m = np.array(proj).reshape(4, 4).T @ np.array(view).reshape(4, 4).T
    q = m @ np.array([xyz[0], xyz[1], xyz[2], 1.0])
    if q[3] <= 0:
        return None
    u = (q[0] / q[3] + 1.0) * 0.5 * w
    v = (1.0 - q[1] / q[3]) * 0.5 * h
    return float(u), float(v)


def generate_one(rid, rng, out_dir, index, preview_dir=None, width=640, height=640):
    joints = []
    for j in range(1, 7):
        info = p.getJointInfo(rid, j)
        lo, hi = float(info[8]), float(info[9])
        if hi <= lo:
            lo, hi = -math.pi, math.pi
        # bias toward mid-range, but keep full range
        q = rng.uniform(lo, hi)
        joints.append(q)
        p.resetJointState(rid, j, q)

    target = [rng.uniform(0.10, 0.24), rng.uniform(-0.04, 0.04), rng.uniform(0.26, 0.36)]
    dist = rng.uniform(0.95, 1.35)
    yaw = rng.uniform(0, 360)
    pitch = rng.uniform(-55, -8)
    roll = rng.uniform(-6, 6)
    fov = rng.uniform(52, 68)
    view = p.computeViewMatrixFromYawPitchRoll(target, dist, yaw, pitch, roll, 2)
    proj = p.computeProjectionMatrixFOV(fov, width / height, 0.01, 10.0)

    pts = []
    for name in NAMES:
        st = p.getLinkState(rid, KEY_LINKS[name], computeForwardKinematics=True)
        uv = project(proj, view, st[4], width, height)
        if uv is None:
            return False
        pts.append(uv)
    if any(u < 8 or u > width - 8 or v < 8 or v > height - 8 for u, v in pts):
        return False
    xs = [u for u, v in pts]; ys = [v for u, v in pts]
    margin = rng.uniform(18, 42)
    x0, x1 = max(0, min(xs) - margin), min(width, max(xs) + margin)
    y0, y1 = max(0, min(ys) - margin), min(height, max(ys) + margin)
    if x1 - x0 < 50 or y1 - y0 < 50:
        return False

    img = p.getCameraImage(width, height, view, proj,
                           renderer=p.ER_TINY_RENDERER,
                           lightDirection=[rng.uniform(-1, 1), rng.uniform(-1, 1), 2.0],
                           shadow=1)
    rgb = np.reshape(img[2], (height, width, 4))[:, :, :3].copy()
    seg = np.reshape(img[4], (height, width))
    vis = []
    for u, v in pts:
        inside = 0 <= int(v) < height and 0 <= int(u) < width and int(seg[int(v), int(u)]) == rid
        vis.append(2 if inside else 1)
    # reject frames where the robot is mostly hidden or keypoints are not visible
    robot_pixels = int((seg == rid).sum())
    if robot_pixels < 700 or sum(1 for x in vis if x == 2) < 4:
        return False

    split = 'val' if index % 20 == 0 else 'train'
    name = f'piper_{index:07d}'
    img_dir = out_dir / 'images' / split
    lbl_dir = out_dir / 'labels' / split
    img_dir.mkdir(parents=True, exist_ok=True); lbl_dir.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(img_dir / f'{name}.jpg'), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR),
                [cv2.IMWRITE_JPEG_QUALITY, 88])
    cx = (x0 + x1) / 2 / width; cy = (y0 + y1) / 2 / height
    bw = (x1 - x0) / width; bh = (y1 - y0) / height
    kp = []
    for (u, v), vi in zip(pts, vis):
        kp += [u / width, v / height, vi]
    line = f'0 {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f} ' + ' '.join(f'{x:.6f}' for x in kp)
    (lbl_dir / f'{name}.txt').write_text(line + '\n')
    if preview_dir is not None:
        preview_dir.mkdir(parents=True, exist_ok=True)
        pv = rgb.copy()
        cv2.rectangle(pv, (int(x0), int(y0)), (int(x1), int(y1)), (0, 255, 0), 1)
        for n, (u, v) in zip(NAMES, pts):
            cv2.circle(pv, (int(u), int(v)), 4, (0, 0, 255), 2)
            cv2.putText(pv, n, (int(u) + 5, int(v) - 5), cv2.FONT_HERSHEY_SIMPLEX, .4, (0, 0, 255), 1)
        cv2.imwrite(str(preview_dir / f'{name}.jpg'), cv2.cvtColor(pv, cv2.COLOR_RGB2BGR))
    return True


def worker(args):
    seed, start, end, out_dir, preview_dir, width, height = args
    rid, rng = make_scene(seed)
    made = 0
    for index in range(start, end):
        if generate_one(rid, rng, out_dir, index, preview_dir, width, height):
            made += 1
    p.disconnect()
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--num', type=int, default=20000)
    ap.add_argument('--workers', type=int, default=16)
    ap.add_argument('--seed', type=int, default=20261205)
    ap.add_argument('--width', type=int, default=640)
    ap.add_argument('--height', type=int, default=640)
    ap.add_argument('--preview', type=int, default=0)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'images/train').mkdir(parents=True, exist_ok=True)
    (args.out / 'images/val').mkdir(parents=True, exist_ok=True)
    (args.out / 'labels/train').mkdir(parents=True, exist_ok=True)
    (args.out / 'labels/val').mkdir(parents=True, exist_ok=True)
    preview_dir = args.out / 'preview' if args.preview else None
    import multiprocessing as mp
    n = args.workers
    chunks = []
    per = max(1, args.num // n)
    for i in range(n):
        start = i * per
        end = args.num if i == n - 1 else (i + 1) * per
        chunks.append((args.seed + i, start, end, args.out, preview_dir, args.width, args.height))
    with mp.Pool(n) as pool:
        print('generated', sum(pool.map(worker, chunks)))
    cfg = f"""path: {args.out.resolve()}
train: images/train
val: images/val
kpt_shape: [6, 3]
names:
  0: piper
"""
    (args.out / 'data.yaml').write_text(cfg)
    print('wrote', args.out / 'data.yaml')


if __name__ == '__main__':
    main()
