#!/usr/bin/env python3
"""Analysis adapter for uploaded videos.

Current implementation is a *known-source adapter*: it matches an uploaded file
name against data/library.json and returns the precomputed track. It does not
pretend to detect joints in arbitrary videos.

A real PiPER keypoint/pose model should implement the same result.json schema:
  status: ready
  entry: {id,label,source,video,track,width,height,duration,q0,camera}
  analysis: {model, version, ...}
The Node server and frontend do not need any change when that model is plugged in.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote
import math


def _norm_points(points):
    ox, oy = points[0]
    pts = [[x - ox, y - oy] for x, y in points]
    scale = max((math.hypot(x, y) for x, y in pts), default=1.0) or 1.0
    return [[x / scale, y / scale] for x, y in pts]


def choose_view(track, library, library_path):
    """Pick the known view whose first-frame keypoint shape is closest.

    This avoids applying a right-side q0 to a left/front/rear upload.
    """
    query = _norm_points(track['samples'][0]['p'])
    best = None
    for entry in library['entries']:
        path = library_path.parent.parent / entry['track']
        try:
            t = json.loads(path.read_text(encoding='utf-8'))
            ref = _norm_points(t['samples'][0]['p'])
        except Exception:
            continue
        if len(ref) != len(query):
            continue
        score = sum(math.dist(a, b) for a, b in zip(query, ref)) / len(query)
        if best is None or score < best[0]:
            best = (score, entry)
    return best


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', type=Path, required=True)
    ap.add_argument('--job', required=True)
    ap.add_argument('--job-dir', type=Path, required=True)
    ap.add_argument('--library', type=Path, required=True)
    ap.add_argument('--model', type=Path, default=Path(__file__).resolve().parent.parent / 'models/piper_keypoint/best.pt')
    args = ap.parse_args()

    args.job_dir.mkdir(parents=True, exist_ok=True)
    library = json.loads(args.library.read_text(encoding='utf-8'))
    uploaded = args.video.name.lower()

    match = None
    for entry in library['entries']:
        candidates = {
            Path(entry.get('source', '')).name.lower(),
            Path(entry.get('video', '')).name.lower(),
            entry['id'].lower(),
        }
        if any(c and (uploaded == c or uploaded.endswith('-' + c)) for c in candidates):
            match = entry
            break

    if match is None and args.model.exists():
        # Real model path: run the trained 6-keypoint detector on the upload.
        track_out = args.job_dir / 'track.json'
        try:
            subprocess.run([
                sys.executable, str(Path(__file__).resolve().parent / 'piper_keypoint_infer.py'),
                '--model', str(args.model),
                '--video', str(args.video),
                '--out', str(track_out),
            ], cwd=args.library.parent.parent, check=True)
            track = json.loads(track_out.read_text(encoding='utf-8'))
            best_view = choose_view(track, library, args.library)
            view_entry = best_view[1] if best_view else None
            result = {
                'status': 'ready',
                'message': 'PiPER keypoint model inference',
                'entry': {
                    'id': f'upload-{args.job}',
                    'label': f'上传 · {Path(args.video).name}',
                    'source': Path(args.video).name,
                    'video': '/uploads/' + quote(Path(args.video).name),
                    'track': f'/api/jobs/{args.job}/track',
                    'width': track['width'], 'height': track['height'],
                    'duration': track['duration'],
                    'q0': view_entry['q0'] if view_entry else [3.141592653589793, 1.47, -1.22, 0.79, -0.03, 0.04],
                    'camera': view_entry['camera'] if view_entry else {'position': [0.95, 0.78, 1.15], 'target': [0, 0.3, 0], 'fov': 36},
                },
                'analysis': {'adapter': 'piper_keypoint', 'model': str(args.model), 'version': '0.1',
                             'matched_view': view_entry['id'] if view_entry else None,
                             'view_score': round(best_view[0], 4) if best_view else None},
            }
            (args.job_dir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        except Exception as err:
            print(f'piper keypoint inference failed: {err}', file=sys.stderr)
            # fall through to needs_model
    if match is None:
        result = {
            'status': 'needs_model',
            'message': 'No PiPER joint detector is configured for this video yet. '
                       'The known-source adapter only resolves the 16 validated clips; '
                       'plug in the PiPER keypoint/pose model to analyze arbitrary videos.',
            'analysis': {'adapter': 'known-source', 'version': '0.1'},
        }
        (args.job_dir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(result['message'], file=sys.stderr)
        return 2

    # Make the job self-contained: copy the track and expose it through the job API.
    track_src = args.library.parent.parent / match['track']
    track_dst = args.job_dir / 'track.json'
    if not track_src.exists():
        result = {'status': 'failed', 'message': f'track missing: {track_src}'}
        (args.job_dir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        return 1
    shutil.copy2(track_src, track_dst)

    entry = {
        'id': f'upload-{args.job}',
        'label': f'上传 · {Path(match.get("source", match["id"])).name}',
        'source': match.get('source', match['id']),
        'video': '/' + match['video'].lstrip('/'),
        'track': f'/api/jobs/{args.job}/track',
        'width': match['width'],
        'height': match['height'],
        'duration': match.get('duration'),
        'q0': match['q0'],
        'camera': match['camera'],
    }
    result = {
        'status': 'ready',
        'message': 'matched validated source; using precomputed PiPER track',
        'entry': entry,
        'analysis': {
            'adapter': 'known-source',
            'version': '0.1',
            'model': None,
            'input': str(args.video),
            'matched_entry': match['id'],
        },
    }
    (args.job_dir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
