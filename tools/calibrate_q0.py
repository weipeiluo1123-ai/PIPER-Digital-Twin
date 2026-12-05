#!/usr/bin/env python3
"""Offline q0 calibration against the first-frame 2D keypoints.

This is a diagnostic/optimizer, not part of the runtime. It fixes the camera
preset and fits the 6 initial joint angles to the annotated 2D chain.
Requires pybullet + scipy on the machine that runs it.
"""
from __future__ import annotations
import argparse, json, math
from pathlib import Path
import numpy as np
import pybullet as p
from scipy.optimize import least_squares

NAMES = ['base', 'shoulder', 'elbow', 'wrist', 'tool', 'tip']
LINKS = {'base': 0, 'shoulder': 2, 'elbow': 3, 'wrist': 4, 'tool': 6, 'tip': 10}
ROOT = Path(__file__).resolve().parent.parent


def conv(v):
    # Three.js Y-up -> URDF Z-up
    return [v[0], -v[2], v[1]]


def project_points(rid, proj, view, w, h):
    m = np.array(proj).reshape(4, 4).T @ np.array(view).reshape(4, 4).T
    out = []
    for n in NAMES:
        st = p.getLinkState(rid, LINKS[n], computeForwardKinematics=True)
        q = m @ np.array([*st[4], 1.0])
        out.append((q[0] / q[3] + 1) * 0.5 * w)
        out.append((1 - q[1] / q[3]) * 0.5 * h)
    return np.array(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--library', type=Path, default=ROOT / 'data/library.json')
    ap.add_argument('--out', type=Path, default=ROOT / 'data/q0_calibration.json')
    ap.add_argument('--entries', default='')
    args = ap.parse_args()
    lib = json.loads(args.library.read_text(encoding='utf-8'))
    entries = [e for e in lib['entries'] if not args.entries or e['id'] in set(args.entries.split(','))]

    p.connect(p.DIRECT)
    rid = p.loadURDF(str(ROOT / 'models/piper/piper_synth.urdf'), useFixedBase=True)
    lo = []; hi = []
    for j in range(1, 7):
        info = p.getJointInfo(rid, j); lo.append(float(info[8])); hi.append(float(info[9]))

    report = {}
    for e in entries:
        tr = json.loads((ROOT / e['track']).read_text(encoding='utf-8'))
        w, h = tr['width'], tr['height']
        obs = np.array(tr['samples'][0]['p'], dtype=float).reshape(-1)
        cam = e['camera']; view = p.computeViewMatrix(conv(cam['position']), conv(cam['target']), [0, 0, 1])
        proj = p.computeProjectionMatrixFOV(cam['fov'], w / h, 0.01, 10.0)

        def set_q(q):
            for j, v in enumerate(q, 1):
                p.resetJointState(rid, j, float(v))

        def residual(q):
            set_q(q)
            pred = project_points(rid, proj, view, w, h)
            return (pred - obs) / max(w, h)

        def rms(q):
            return float(np.sqrt(np.mean(residual(q) ** 2))) * max(w, h)

        q0 = np.array(e['q0'], dtype=float)
        before = rms(q0)
        best = None
        starts = [q0]
        rng = np.random.default_rng(42)
        for _ in range(6):
            starts.append(np.clip(q0 + rng.normal(0, 0.35, 6), lo, hi))
        for s in starts:
            try:
                res = least_squares(residual, s, bounds=(lo, hi), max_nfev=300, loss='soft_l1', f_scale=0.05)
                val = rms(res.x)
                if best is None or val < best[0]:
                    best = (val, res.x)
            except Exception as exc:
                print('fit failed', e['id'], exc)
        if best is None:
            best = (before, q0)
        report[e['id']] = {'before_rms_px': round(before, 2), 'after_rms_px': round(float(best[0]), 2),
                           'q0_before': q0.round(5).tolist(), 'q0_after': np.array(best[1]).round(5).tolist()}
        print(e['id'], 'before', round(before, 1), 'after', round(float(best[0]), 1))
    p.disconnect()
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('wrote', args.out)


if __name__ == '__main__':
    main()
