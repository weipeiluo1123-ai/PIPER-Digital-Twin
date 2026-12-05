#!/usr/bin/env python3
"""Create a video-synchronized articulated 3D proxy from a single RGB video.

This is a visual prototype: KLT tracks image landmarks and the 3D proxy follows
their projected positions. It does not recover calibrated robot joint angles.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import cv2
import numpy as np


def load_points(path: Path, w: int, h: int):
    data = json.loads(path.read_text())
    names = data["joint_names"]
    coords = np.asarray(data["points_px"], dtype=np.float32)
    if len(names) != len(coords) or len(names) < 3:
        raise ValueError("seed file needs >=3 joint_names and matching points_px")
    if np.any(coords[:, 0] < 0) or np.any(coords[:, 1] < 0) or np.any(coords[:, 0] >= w) or np.any(coords[:, 1] >= h):
        raise ValueError(f"seed points must be within first frame ({w}x{h})")
    return names, coords


def local_features(gray, anchors, radius=32, max_per=30):
    """Find several nearby texture points per landmark for robust median flow."""
    h, w = gray.shape
    groups = []
    points = []
    for i, (x, y) in enumerate(anchors):
        mask = np.zeros((h, w), np.uint8)
        cv2.circle(mask, (round(float(x)), round(float(y))), radius, 255, -1)
        found = cv2.goodFeaturesToTrack(gray, maxCorners=max_per, qualityLevel=.005,
                                        minDistance=4, mask=mask, blockSize=5)
        pts = found.reshape(-1, 2) if found is not None else np.empty((0, 2), np.float32)
        # Retain a center feature as a fallback when texture detection is weak.
        if len(pts) < 4:
            pts = np.concatenate([pts, np.asarray([[x, y]], np.float32)], axis=0)
        groups.append((len(points), len(points) + len(pts)))
        points.extend(pts)
    return np.asarray(points, np.float32).reshape(-1, 1, 2), groups


def background_features(gray, robot_points, margin=85, max_corners=500):
    h, w = gray.shape
    mask = np.full((h, w), 255, np.uint8)
    lo = np.maximum(np.floor(robot_points.min(axis=0) - margin).astype(int), 0)
    hi = np.minimum(np.ceil(robot_points.max(axis=0) + margin).astype(int), [w, h])
    cv2.rectangle(mask, tuple(lo), tuple(hi), 0, -1)
    found = cv2.goodFeaturesToTrack(gray, maxCorners=max_corners, qualityLevel=.01,
                                    minDistance=9, mask=mask, blockSize=7)
    return found if found is not None else np.empty((0, 1, 2), np.float32)


def apply_homography(points, transform):
    pts = np.asarray(points, np.float32).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(pts, transform).reshape(-1, 2)


def track_video(video: Path, seed_path: Path, output: Path, every: int, max_width: int):
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"could not open video: {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    ok, first = cap.read()
    if not ok:
        raise RuntimeError("video has no readable frames")
    h, w = first.shape[:2]
    names, anchors = load_points(seed_path, w, h)
    scale = min(1.0, max_width / w)
    sw, sh = round(w * scale), round(h * scale)
    first_small = cv2.resize(first, (sw, sh), interpolation=cv2.INTER_AREA)
    prev = cv2.cvtColor(first_small, cv2.COLOR_BGR2GRAY)
    scaled_anchors = anchors * scale
    proxy_reference = scaled_anchors.copy()
    points, groups = local_features(prev, scaled_anchors)
    current = scaled_anchors.copy()
    good = np.ones(len(names), bool)
    bg_points = background_features(prev, current)
    cumulative = np.eye(3, dtype=np.float64)
    rows = []
    samples = []
    out_fps = min(15.0, fps / every)
    out = output / "video_twin.mp4"
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), out_fps,
                             (sw * 2, sh))
    if not writer.isOpened():
        raise RuntimeError("OpenCV could not initialize MP4 writer")

    frame_id = 0
    prev_pts = points
    lk = dict(winSize=(31, 31), maxLevel=3,
              criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, .01))
    while True:
        if frame_id == 0:
            frame = first
        else:
            ok, frame = cap.read()
            if not ok:
                break
        small = cv2.resize(frame, (sw, sh), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        if frame_id > 0 and len(prev_pts):
            nxt, st, err = cv2.calcOpticalFlowPyrLK(prev, gray, prev_pts, None, **lk)
            back, st_back, _ = cv2.calcOpticalFlowPyrLK(gray, prev, nxt, None, **lk)
            okpts = (st.reshape(-1) > 0) & (st_back.reshape(-1) > 0)
            fb = np.linalg.norm(prev_pts.reshape(-1, 2) - back.reshape(-1, 2), axis=1)
            okpts &= fb < 2.2
            old = prev_pts.reshape(-1, 2)
            new = nxt.reshape(-1, 2)
            for j, (a, b) in enumerate(groups):
                mask = okpts[a:b]
                if mask.sum() >= 3:
                    delta = np.median(new[a:b][mask] - old[a:b][mask], axis=0)
                    current[j] += delta
                    good[j] = True
                else:
                    good[j] = False
            prev_pts = nxt
            # Estimate frame-to-frame camera motion from background texture
            # outside the robot region, then accumulate the transform to frame 0.
            if len(bg_points) >= 12:
                bg_next, bg_status, _ = cv2.calcOpticalFlowPyrLK(prev, gray, bg_points, None, **lk)
                bg_back, bg_back_status, _ = cv2.calcOpticalFlowPyrLK(gray, prev, bg_next, None, **lk)
                bg_old_xy = bg_points.reshape(-1, 2)
                bg_new_xy = bg_next.reshape(-1, 2)
                bg_ok = (bg_status.reshape(-1) > 0) & (bg_back_status.reshape(-1) > 0)
                bg_fb = np.linalg.norm(bg_old_xy - bg_back.reshape(-1, 2), axis=1)
                bg_ok &= bg_fb < 2.0
                if bg_ok.sum() >= 12:
                    affine, inliers = cv2.estimateAffinePartial2D(
                        bg_old_xy[bg_ok], bg_new_xy[bg_ok], method=cv2.RANSAC,
                        ransacReprojThreshold=3.0, maxIters=1500, confidence=.99)
                    if affine is not None and (inliers is None or inliers.sum() >= 8):
                        frame_transform = np.vstack([affine, [0, 0, 1]])
                        cumulative = frame_transform @ cumulative
                bg_points = bg_next[bg_ok].reshape(-1, 1, 2)
            if frame_id % 30 == 0:
                bg_points = background_features(gray, current)
        else:
            prev_pts = points
        prev = gray

        # Periodically reacquire texture points near each current landmark.
        if frame_id % max(20, every * 10) == 0:
            prev_pts, groups = local_features(gray, current, radius=27, max_per=25)

        if frame_id % every == 0:
            full_points = current / scale
            stable_points = apply_homography(current, np.linalg.inv(cumulative)) / scale
            timestamp = frame_id / fps
            row = {"frame_id": frame_id, "timestamp_sec": timestamp}
            for i, name in enumerate(names):
                row[f"{name}_x_px"] = float(full_points[i, 0])
                row[f"{name}_y_px"] = float(full_points[i, 1])
                row[f"{name}_stable_x_px"] = float(stable_points[i, 0])
                row[f"{name}_stable_y_px"] = float(stable_points[i, 1])
                row[f"{name}_tracked"] = bool(good[i])
            rows.append(row)
            samples.append({"frame": frame_id, "t": timestamp,
                            "xy": stable_points.copy().tolist(), "tracked": good.tolist()})

            left = small.copy()
            for i in range(len(names) - 1):
                c = (70, 190, 250) if good[i] and good[i + 1] else (50, 50, 230)
                p1 = tuple(np.round(current[i]).astype(int))
                p2 = tuple(np.round(current[i + 1]).astype(int))
                cv2.line(left, p1, p2, c, max(2, round(5 * scale)), cv2.LINE_AA)
            for i, name in enumerate(names):
                p = tuple(np.round(current[i]).astype(int))
                cv2.circle(left, p, max(4, round(9 * scale)), (20, 225, 245), -1, cv2.LINE_AA)
                cv2.circle(left, p, max(4, round(11 * scale)), (30, 35, 40), max(1, round(2*scale)), cv2.LINE_AA)
                cv2.putText(left, name, (p[0] + 8, p[1] - 7), cv2.FONT_HERSHEY_SIMPLEX,
                            max(.35, .8 * scale), (255, 255, 255), max(1, round(2*scale)), cv2.LINE_AA)

            right = render_proxy(stable_points * scale, names, (sh, sw), frame_id, fps,
                                 proxy_reference)
            # Clear output state and source note on proxy panel.
            cv2.putText(right, "VIDEO-DRIVEN 3D PROXY", (18, 35), cv2.FONT_HERSHEY_SIMPLEX,
                        max(.4, .9 * scale), (235, 245, 255), 2, cv2.LINE_AA)
            cv2.putText(right, "visual estimate | uncalibrated", (18, 66), cv2.FONT_HERSHEY_SIMPLEX,
                        max(.35, .65 * scale), (170, 185, 200), 1, cv2.LINE_AA)
            cv2.putText(right, f"t = {timestamp:.2f} s", (18, sh - 20), cv2.FONT_HERSHEY_SIMPLEX,
                        max(.4, .8 * scale), (230, 235, 240), 2, cv2.LINE_AA)
            writer.write(np.hstack([left, right]))
        frame_id += 1

    cap.release()
    writer.release()
    output.mkdir(parents=True, exist_ok=True)
    with (output / "joints.csv").open("w", newline="") as f:
        writer_csv = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer_csv.writeheader()
        writer_csv.writerows(rows)
    result = {"input_video": str(video), "fps_original": fps, "frame_count": total,
              "sample_every_n_frames": every, "estimated_state_source": "optical_flow_2d_proxy",
              "camera_motion_compensation": "background affine stabilization",
              "joint_names": names, "unit": "pixels for image landmarks; no calibrated radians",
              "samples": samples}
    (output / "joints.json").write_text(json.dumps(result, indent=2))
    metrics = {"video_seconds": total / fps if fps else None,
               "source_fps": fps, "processed_samples": len(rows),
               "output_fps": out_fps, "sample_every_n_frames": every,
               "joint_tracking": {}}
    for name in names:
        x = np.asarray([r[f"{name}_stable_x_px"] for r in rows], dtype=float)
        y = np.asarray([r[f"{name}_stable_y_px"] for r in rows], dtype=float)
        metrics["joint_tracking"][name] = {
            "valid_samples": int(sum(r[f"{name}_tracked"] for r in rows)),
            "total_samples": len(rows),
            "stabilized_range_px": [float(x.max()-x.min()), float(y.max()-y.min())],
        }
    (output / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return out, len(rows)


def render_proxy(points, names, size, frame_id, fps, reference_points):
    h, w = size
    canvas = np.zeros((h, w, 3), np.uint8)
    # Soft vignette and a perspective grid give the proxy an explicit 3D stage.
    canvas[:] = (27, 31, 37)
    origin_x, origin_y = w * .5, h * .82
    span = max(w, h) * .78
    for k in range(1, 10):
        y = round(h * (.34 + k * .052))
        cv2.line(canvas, (round(w*.08), y), (round(w*.92), y), (43, 49, 57), 1, cv2.LINE_AA)
    for k in range(-4, 5):
        x = round(w*.5 + k*w*.12)
        cv2.line(canvas, (x, round(h*.34)), (round(w*.5 + k*w*.23), round(h*.86)), (41, 47, 55), 1, cv2.LINE_AA)

    # Map tracked image joints into a raised 3D stage. Each joint has a small
    # depth offset; rendering perspective then keeps the proxy visibly spatial.
    xy = np.asarray(points, dtype=float)
    ref = np.asarray(reference_points, dtype=float)
    min_x, max_x = ref[:, 0].min(), ref[:, 0].max()
    min_y, max_y = ref[:, 1].min(), ref[:, 1].max()
    span_x = max(max_x - min_x, w * .28)
    span_y = max(max_y - min_y, h * .22)
    factor = min(w * .64 / span_x, h * .50 / span_y)
    base = np.column_stack(((xy[:, 0] - ref[:, 0].mean()) * factor + origin_x,
                            (xy[:, 1] - ref[:, 1].max()) * factor + origin_y - h*.06))
    depth = np.linspace(0, 1, len(xy)) * w * .055
    # Screen-space perspective contribution from depth is deliberately subtle.
    projected = np.column_stack((base[:, 0] + depth*.55, base[:, 1] - depth*.8)).astype(int)
    # Fixed base pedestal
    bx, by = tuple(projected[0])
    cv2.ellipse(canvas, (bx, by + round(h*.035)), (round(w*.12), round(h*.026)), 0, 0, 360,
                (62, 70, 79), -1, cv2.LINE_AA)
    cv2.rectangle(canvas, (bx-round(w*.045), by), (bx+round(w*.045), by+round(h*.045)),
                  (73, 82, 92), -1)
    cv2.ellipse(canvas, (bx, by), (round(w*.045), round(h*.018)), 0, 0, 360,
                (120, 132, 146), -1, cv2.LINE_AA)

    # Extruded links with dark edge, metallic body and a highlight stroke.
    for i in range(len(projected)-1):
        p1 = tuple(projected[i]); p2 = tuple(projected[i+1])
        thickness = max(12, round(w * (.055 - .003 * i)))
        cv2.line(canvas, p1, p2, (13, 16, 20), thickness + 10, cv2.LINE_AA)
        cv2.line(canvas, p1, p2, (74, 86, 99), thickness, cv2.LINE_AA)
        cv2.line(canvas, p1, p2, (143, 155, 168), max(2, thickness//5), cv2.LINE_AA)
        # A short side ridge suggests the cylindrical link has volume.
        cv2.line(canvas, (p1[0]+4,p1[1]+7), (p2[0]+4,p2[1]+7), (42,50,59),
                 max(2, thickness//3), cv2.LINE_AA)
    for i, p in enumerate(projected):
        radius = max(11, round(w * (.036 - .002*i)))
        cv2.circle(canvas, tuple(p), radius+5, (16, 19, 23), -1, cv2.LINE_AA)
        cv2.circle(canvas, tuple(p), radius, (97, 111, 126), -1, cv2.LINE_AA)
        cv2.circle(canvas, tuple(p), max(3, radius//3), (205, 215, 225), -1, cv2.LINE_AA)
        cv2.circle(canvas, tuple(p), max(5, radius-2), (51, 60, 69), 2, cv2.LINE_AA)
        label = names[i]
        cv2.putText(canvas, label, (p[0]+radius+4, p[1]-radius), cv2.FONT_HERSHEY_SIMPLEX,
                    max(.35, .65*w/1080), (205, 215, 225), 1, cv2.LINE_AA)
    return canvas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--seeds", type=Path, required=True,
                        help="JSON with ordered joint_names and first-frame points_px")
    parser.add_argument("--output", type=Path, default=Path("outputs/video_twin"))
    parser.add_argument("--every", type=int, default=4,
                        help="process/render every N frames; default 4 (about 15 Hz for 60-fps video)")
    parser.add_argument("--max-width", type=int, default=720)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    out, samples = track_video(args.video.resolve(), args.seeds.resolve(), args.output.resolve(),
                               max(1, args.every), args.max_width)
    print(f"Wrote {out} with {samples} synchronized samples")
    print(f"Wrote {args.output / 'joints.csv'} and {args.output / 'joints.json'}")
    print(f"Wrote {args.output / 'metrics.json'}")


if __name__ == "__main__":
    main()
