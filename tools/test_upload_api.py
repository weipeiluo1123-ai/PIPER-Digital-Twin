#!/usr/bin/env python3
"""Smoke-test the upload -> job -> result API.

Start the server first:
  ROBOT_TWIN_NO_OPEN=1 node server.js
Then:
  python3 tools/test_upload_api.py
"""
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = 'http://127.0.0.1:8766'
REPORT = ROOT / 'outputs/upload_validation.json'


def request(path, data=None, headers=None):
    req = urllib.request.Request(BASE + path, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as res:
        return json.loads(res.read().decode('utf-8'))


def upload(filename, payload):
    return request('/api/upload', payload, {
        'Content-Type': 'application/octet-stream',
        'X-Filename': filename,
    })


def wait(job_id, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = request(f'/api/jobs/{job_id}')
        if job['status'] in ('ready', 'needs_model', 'failed'):
            return job
        time.sleep(0.5)
    raise TimeoutError(job_id)


video = (ROOT / 'datasets/piper_videos/piper_view.mp4').read_bytes()
known = upload('piper_view.mp4', video)
known_done = wait(known['id'])
unknown = upload('unknown.mp4', video)
unknown_done = wait(unknown['id'])

model_ready = (ROOT / 'models/piper_keypoint/best.pt').exists()
expected_unknown = 'ready' if model_ready else 'needs_model'
report = {
    'ok': known_done['status'] == 'ready' and unknown_done['status'] == expected_unknown,
    'known': {
        'status': known_done['status'],
        'entry': (known_done.get('result') or {}).get('entry'),
    },
    'unknown': {
        'status': unknown_done['status'],
        'expected': expected_unknown,
        'message': unknown_done.get('message'),
        'adapter': (unknown_done.get('result') or {}).get('analysis', {}).get('adapter'),
    },
}
REPORT.parent.mkdir(exist_ok=True)
REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'ok': report['ok'], 'known': report['known']['status'], 'unknown': report['unknown']['status']}, indent=2))
raise SystemExit(0 if report['ok'] else 1)
