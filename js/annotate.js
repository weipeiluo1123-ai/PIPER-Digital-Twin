const NAMES = ['base', 'shoulder', 'elbow', 'wrist', 'tool', 'tip'];
const video = document.getElementById('srcVideo');
const canvas = document.getElementById('annotateCanvas');
const ctx = canvas.getContext('2d');
const hint = document.getElementById('annotateHint');
const list = document.getElementById('pointList');
const preview = document.getElementById('seedPreview');
let points = [];
let sourceName = '';

function draw() {
  if (!video.videoWidth) return;
  const maxW = 900;
  const scale = Math.min(1, maxW / video.videoWidth);
  const w = Math.round(video.videoWidth * scale);
  const h = Math.round(video.videoHeight * scale);
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  ctx.drawImage(video, 0, 0, w, h);
  points.forEach((p, i) => {
    const x = p[0] * scale, y = p[1] * scale;
    ctx.strokeStyle = i < 3 ? '#22d3ee' : '#fb7185';
    ctx.lineWidth = 3;
    ctx.strokeRect(x - 16, y - 16, 32, 32);
    ctx.fillStyle = '#fff';
    ctx.font = '13px monospace';
    ctx.fillText(`${i + 1} ${NAMES[i]}`, x + 20, y - 20);
  });
  list.querySelectorAll('li').forEach((li, i) => {
    li.className = i < points.length ? 'done' : '';
    li.textContent = `${NAMES[i]}${i < points.length ? `  [${points[i][0].toFixed(0)}, ${points[i][1].toFixed(0)}]` : ''}`;
  });
  preview.textContent = points.length === NAMES.length
    ? JSON.stringify({ joint_names: NAMES, points_px: points.map(p => p.map(v => Math.round(v))), note: `first-frame landmarks for ${sourceName}` }, null, 2)
    : `已标 ${points.length} / 6 个点`;
}

function loadVideo(file) {
  if (!file) return;
  sourceName = file.name;
  points = [];
  video.src = URL.createObjectURL(file);
  video.currentTime = 0;
  video.load();
  hint.textContent = '正在载入视频…';
  video.addEventListener('loadeddata', () => {
    hint.classList.add('hidden');
    draw();
  }, { once: true });
}

document.getElementById('videoFile').addEventListener('change', e => loadVideo(e.target.files?.[0]));
canvas.addEventListener('click', e => {
  if (!video.videoWidth) return;
  if (points.length >= NAMES.length) return;
  const rect = canvas.getBoundingClientRect();
  const x = (e.clientX - rect.left) / rect.width * video.videoWidth;
  const y = (e.clientY - rect.top) / rect.height * video.videoHeight;
  points.push([x, y]);
  draw();
});
document.getElementById('undoPoint').addEventListener('click', () => { points.pop(); draw(); });
document.getElementById('clearPoints').addEventListener('click', () => { points = []; draw(); });
document.getElementById('exportSeed').addEventListener('click', () => {
  if (points.length !== NAMES.length) { hint.textContent = '请先点满 6 个点'; hint.classList.remove('hidden'); return; }
  const payload = { joint_names: NAMES, points_px: points.map(p => p.map(v => Math.round(v))), note: `first-frame landmarks for ${sourceName}` };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `${sourceName.replace(/\.[^.]+$/, '') || 'piper'}-seed.json`;
  a.click();
});
