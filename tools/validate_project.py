#!/usr/bin/env python3
"""Static validation of the manifest-driven PiPER-Digital-Twin demo."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
failures = []
checks = []

def check(cond, name, detail=''):
    checks.append({'name': name, 'ok': bool(cond), 'detail': detail})
    if not cond:
        failures.append(f'{name}: {detail}')

library = json.loads((ROOT / 'data/library.json').read_text(encoding='utf-8'))
check(library.get('robot') == 'agx_piper', 'library robot is agx_piper', str(library.get('robot')))
check(len(library.get('entries', [])) == 16, 'library entry count', str(len(library.get('entries', []))))

seen = set()
for entry in library['entries']:
    eid = entry['id']; seen.add(eid)
    for key in ('video', 'track', 'q0', 'camera', 'width', 'height', 'duration'):
        check(key in entry, f'{eid} entry has {key}')
    check(len(entry.get('q0', [])) == 6, f'{eid} q0 length')
    check(all(abs(v) < 4 for v in entry.get('q0', [1])), f'{eid} q0 finite-ish')

    vp = ROOT / entry['video']
    cap = cv2.VideoCapture(str(vp))
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)); h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    ok, frame = cap.read(); cap.release()
    check(vp.exists() and ok, f'{eid} video readable', str(vp))
    check(abs(fps - 30) < 0.1, f'{eid} video fps', f'{fps:.3f}')
    check((w, h) == (entry['width'], entry['height']), f'{eid} video size', f'{w}x{h}')
    check(frame is not None and frame.mean() > 5, f'{eid} first frame not black',
          str(frame.mean() if frame is not None else None))

    tp = ROOT / entry['track']
    check(tp.exists(), f'{eid} track exists', str(tp))
    track = json.loads(tp.read_text(encoding='utf-8')) if tp.exists() else None
    if track:
        check(track['width'] == entry['width'] and track['height'] == entry['height'],
              f'{eid} track size', f"{track['width']}x{track['height']}")
        samples = track['samples']
        check(len(samples) > 20, f'{eid} sample count', str(len(samples)))
        ts = [s['t'] for s in samples]
        check(all(b > a for a, b in zip(ts, ts[1:])), f'{eid} times monotonic')
        check(ts[0] >= 0 and ts[-1] <= track['duration'], f'{eid} time range', f'{ts[0]}..{ts[-1]}')
        for s in samples:
            check(len(s['q']) == 6 and np.isfinite(s['q']).all(), f'{eid} q finite/6', str(s['t']))
            for box in s['boxes']:
                check(0 <= box[0] and 0 <= box[1] and box[0] + box[2] <= entry['width']
                      and box[1] + box[3] <= entry['height'], f'{eid} box inside frame', str(s['t']))

check(seen == {'side4','left3','rear1','rear2','front1','front2','right1','right2','right3','right5','right6','left1','left2','left4','left5','left6'}, 'expected entries', str(seen))

# URDF
urdf = ROOT / 'models/piper/piper_with_gripper.urdf'
root = ET.parse(urdf).getroot()
links = root.findall('link'); joints = root.findall('joint')
revolute = [j for j in joints if j.get('type') == 'revolute']
check(len(links) >= 12, 'URDF links', str(len(links)))
check(len(revolute) == 6, 'URDF 6 revolute joints', str(len(revolute)))
for j in revolute:
    check(j.find('axis') is not None and j.find('limit') is not None, f"joint {j.get('name')} axis/limit")
mesh_paths = []
for mesh in root.iter('mesh'):
    fn = mesh.get('filename')
    if fn:
        mesh_paths.append(ROOT / 'models/piper' / fn)
check(len(mesh_paths) >= 10, 'URDF meshes', str(len(mesh_paths)))
check(all(p.exists() for p in mesh_paths), 'all meshes exist',
      str([str(p) for p in mesh_paths if not p.exists()]))

for rel in ['vendor/three.module.js', 'vendor/ColladaLoader.js', 'vendor/OrbitControls.js',
            'vendor/loaders/TGALoader.js', 'js/app.js', 'js/piper-model.js',
            'js/annotate.js', 'annotate.html', 'view3d.html', 'data/library.json',
            'server.js', 'tools/analyze_video.py', 'tools/test_upload_api.py',
            'docs/analyzer.md']:
    check((ROOT / rel).exists(), 'exists ' + rel)

report = {
    'ok': not failures,
    'library_entries': [{'id': e['id'], 'video': e['video'], 'track': e['track']} for e in library['entries']],
    'urdf_revolute_joints': len(revolute),
    'checks': checks,
    'failures': failures,
}
out = ROOT / 'outputs/validation.json'
out.write_text(json.dumps(report, indent=2), encoding='utf-8')
print(json.dumps({'ok': report['ok'], 'failures': failures, 'checks': len(checks)}, indent=2))
raise SystemExit(0 if report['ok'] else 1)
