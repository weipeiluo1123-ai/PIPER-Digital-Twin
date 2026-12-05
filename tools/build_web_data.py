#!/usr/bin/env python3
"""Convert tracked landmark CSV into a browser track JSON and register it.

The tracked angles are projected 2D link orientations (visual proxy), not
calibrated robot joint angles. The frontend reads data/library.json, so adding a
new video requires no frontend code change: generate a track and append an entry.
"""
from pathlib import Path
import argparse, csv, json, math

ROOT = Path(__file__).resolve().parent.parent
NAMES = ['base', 'shoulder', 'elbow', 'wrist', 'tool', 'tip']
DEFAULT_Q0 = [math.pi, 1.0, -1.3, 0.5, 0.0, 0.0]
DEFAULT_CAMERA = {'position': [0.95, 0.78, 1.15], 'target': [0.0, 0.3, 0.0], 'fov': 36}

ap = argparse.ArgumentParser()
ap.add_argument('--track', type=Path, required=True)
ap.add_argument('--video', required=True, help='path relative to project root')
ap.add_argument('--id', required=True)
ap.add_argument('--label', default=None)
ap.add_argument('--source', default=None)
ap.add_argument('--input-width', type=float, default=2160)
ap.add_argument('--input-height', type=float, default=3840)
ap.add_argument('--width', type=int, required=True)
ap.add_argument('--height', type=int, required=True)
ap.add_argument('--crop-y0', type=float, default=0)
ap.add_argument('--crop-y1', type=float, default=3840)
ap.add_argument('--sizes', default='40,36,32,28,30,22')
ap.add_argument('--duration', type=float, required=True)
ap.add_argument('--q0', default=','.join(str(v) for v in DEFAULT_Q0))
ap.add_argument('--camera-json', default=json.dumps(DEFAULT_CAMERA))
ap.add_argument('--out', type=Path, default=None)
ap.add_argument('--library', type=Path, default=ROOT / 'data/library.json')
ap.add_argument('--no-register', action='store_true')
args = ap.parse_args()

rows = list(csv.DictReader(args.track.open(encoding='utf-8')))
sizes = [int(x) for x in args.sizes.split(',')]
samples = []
for r in rows:
    stable = [[float(r[f'{n}_stable_x_px']), float(r[f'{n}_stable_y_px'])] for n in NAMES]
    vecs = []
    for i in range(len(stable) - 1):
        dx = stable[i + 1][0] - stable[i][0]
        dy = stable[i + 1][1] - stable[i][1]
        vecs.append(math.atan2(-dy, dx))
    rel = [vecs[0]] + [vecs[i] - vecs[i - 1] for i in range(1, len(vecs))]
    rel = [math.atan2(math.sin(-a), math.cos(-a)) for a in rel]
    q = [0.0] + rel
    full = [[float(r[f'{n}_x_px']), float(r[f'{n}_y_px'])] for n in NAMES]
    px = [[x * args.width / args.input_width,
           (y - args.crop_y0) * args.height / (args.crop_y1 - args.crop_y0)] for x, y in full]
    boxes = [[round(x - s / 2, 1), round(y - s / 2, 1), s, s]
             for (x, y), s in zip(px, sizes)]
    samples.append({
        't': round(float(r['timestamp_sec']), 3),
        'p': [[round(x, 1), round(y, 1)] for x, y in px],
        'boxes': boxes,
        'q': [round(v, 4) for v in q],
    })

payload = {'source': Path(args.video).name, 'width': args.width, 'height': args.height,
           'fps': 30.0, 'duration': args.duration, 'points': NAMES, 'samples': samples}
out = args.out or (ROOT / 'data' / f'track_{args.id}.json')
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
print(f'wrote {out} with {len(samples)} samples ({args.width}x{args.height})')

if not args.no_register:
    library = json.loads(args.library.read_text(encoding='utf-8'))
    q0 = [float(x) for x in args.q0.split(',')]
    camera = json.loads(args.camera_json)
    entry = {
        'id': args.id,
        'label': args.label or args.id,
        'source': args.source or args.video,
        'video': args.video,
        'track': str(out.resolve().relative_to(ROOT.resolve())),
        'width': args.width,
        'height': args.height,
        'duration': args.duration,
        'q0': q0,
        'camera': camera,
    }
    entries = [e for e in library['entries'] if e['id'] != args.id]
    entries.append(entry)
    library['entries'] = entries
    args.library.write_text(json.dumps(library, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'registered {args.id} in {args.library}')
