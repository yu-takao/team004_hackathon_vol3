// 筋トレの試験台（髙尾さん）：カメラの骨格から種目ごとの値をグラフにし、回数を数える。録画して web/input/out/ に保存し、再生もできる。
import { openCamera, createPose, assignPlayers, BONES } from "./pose.js";
import { EXERCISES, RepCounter } from "./reps.js";

const $ = (s) => document.querySelector(s);
const status = (t) => ($("#status").textContent = t);
const COLORS = { 1: "#2f7dd1", 2: "#d1442f" };
const SPAN = 8; // グラフに出す秒数

const counters = { 1: new RepCounter(), 2: new RepCounter() };
const history = { 1: [], 2: [] }; // [{t, values}]

// ---- 右の欄 ----
$("#panels").innerHTML = [1, 2].map((pid) => `
  <div class="player p${pid}"><h2>${pid}P</h2>
    ${Object.entries(EXERCISES).map(([name, c]) => `
      <div class="ex"><span>${c.label}<br><small class="v" data-p="${pid}" data-e="${name}">-</small></span>
        <b data-p="${pid}" data-c="${name}">0</b><canvas data-p="${pid}" data-g="${name}"></canvas></div>`).join("")}
  </div>`).join("");

function drawGraph(pid, name) {
  const cv = document.querySelector(`canvas[data-p="${pid}"][data-g="${name}"]`);
  const W = (cv.width = cv.clientWidth), H = (cv.height = cv.clientHeight);
  const g = cv.getContext("2d");
  const c = EXERCISES[name];
  const [lo, hi] = c.range;
  const y = (v) => H - ((v - lo) / (hi - lo)) * H;
  const lines = c.abs ? [c.on, -c.on, c.off, -c.off] : [c.on, c.off];
  lines.forEach((v, i) => { g.strokeStyle = (c.abs ? i < 2 : i === 0) ? "#c0392b" : "#27ae60"; g.beginPath(); g.moveTo(0, y(v)); g.lineTo(W, y(v)); g.stroke(); });
  const h = history[pid];
  if (!h.length) return;
  const t1 = h[h.length - 1].t;
  c.keys.forEach((key, k) => {
    g.strokeStyle = k === 0 ? "#e6e400" : "#7fd3ff";
    g.beginPath();
    let pen = false;
    for (const p of h) {
      const v = p.values[key];
      if (v == null) { pen = false; continue; }
      const x = W - ((t1 - p.t) / SPAN) * W;
      pen ? g.lineTo(x, y(v)) : g.moveTo(x, y(v));
      pen = true;
    }
    g.stroke();
  });
}

function fmt(name, values) {
  const c = EXERCISES[name];
  return c.keys.map((k) => (values[k] == null ? "見えない" : values[k].toFixed(name === "squat" ? 0 : 2))).join(" / ");
}

// ---- 骨格を描く ----
const overlay = $("#overlay");
function drawSkeleton(people, w, h) {
  overlay.width = w; overlay.height = h;
  const g = overlay.getContext("2d");
  g.clearRect(0, 0, w, h);
  g.lineWidth = 4;
  for (const p of people) {
    g.strokeStyle = COLORS[p.player];
    for (const [a, b] of BONES) {
      g.beginPath(); g.moveTo(p.lm[a].x * w, p.lm[a].y * h); g.lineTo(p.lm[b].x * w, p.lm[b].y * h); g.stroke();
    }
    g.save(); g.scale(-1, 1); g.fillStyle = COLORS[p.player]; g.font = "bold 40px sans-serif";
    g.fillText(`${p.player}P`, -p.lm[0].x * w - 20, p.lm[0].y * h - 30); g.restore();
  }
}

// ---- 1コマを処理する（カメラでも再生でも同じ） ----
let ws = null;
function sendRep(pid, exercise) {
  if (!$("#send").checked) return;
  if (!ws || ws.readyState > 1) { ws = new WebSocket(`ws://${location.host}/ws`); }
  if (ws.readyState === 1) ws.send(JSON.stringify({ type: "rep", player: pid, exercise, count: 1 }));
}

let recording = null;
function process(t, people, w, h) {
  drawSkeleton(people, w, h);
  for (const p of people) {
    const done = counters[p.player].update(t, p.w, p.lm);
    done.forEach((ex) => sendRep(p.player, ex));
    const hs = history[p.player];
    hs.push({ t, values: { ...counters[p.player].values } });
    while (hs.length && hs[0].t < t - SPAN) hs.shift();
  }
  for (const pid of [1, 2]) for (const name of Object.keys(EXERCISES)) {
    document.querySelector(`b[data-p="${pid}"][data-c="${name}"]`).textContent = counters[pid].counts[name];
    const vals = history[pid].length ? history[pid][history[pid].length - 1].values : {};
    document.querySelector(`.v[data-p="${pid}"][data-e="${name}"]`).textContent = fmt(name, vals);
    drawGraph(pid, name);
  }
  if (recording) recording.frames.push({ t: +t.toFixed(3), people: people.map(slim) });
}
const r4 = (v) => Math.round(v * 1e4) / 1e4;
const slim = (p) => ({
  player: p.player,
  lm: p.lm.map((q) => ({ x: r4(q.x), y: r4(q.y), z: r4(q.z), visibility: r4(q.visibility ?? 1) })),
  w: p.w.map((q) => ({ x: r4(q.x), y: r4(q.y), z: r4(q.z) })),
});

// ---- カメラ ----
let pose = null, replaying = false;
$("#cam").onclick = async () => {
  try {
    status("カメラを開いています…");
    const video = await openCamera($("#video"));
    status("モデルを読み込んでいます…");
    pose = await createPose({ model: $("#model").value });
    status("");
    let lastT = -1;
    const tick = () => {
      if (!replaying && video.currentTime !== lastT) {
        lastT = video.currentTime;
        const now = performance.now();
        process(now / 1000, assignPlayers(pose.detectForVideo(video, now)), video.videoWidth, video.videoHeight);
      }
      requestAnimationFrame(tick);
    };
    tick();
  } catch (e) { status("カメラを使えません: " + e); console.error(e); }
};

// ---- 録画 ----
$("#rec").onclick = async () => {
  const btn = $("#rec");
  if (!recording) {
    recording = { label: $("#label").value, started: new Date().toISOString(), size: [$("#video").videoWidth, $("#video").videoHeight], frames: [] };
    btn.classList.add("on"); btn.textContent = "録画を止める";
    return;
  }
  const rec = recording; recording = null;
  btn.classList.remove("on"); btn.textContent = "録画";
  status(`保存しています（${rec.frames.length}コマ）…`);
  const r = await fetch("/dev/rec", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(rec) });
  status(r.ok ? `保存しました：${(await r.json()).file}` : `保存できません：${r.status}`);
  loadRecs();
};

// ---- 再生 ----
async function loadRecs() {
  try {
    const list = await (await fetch("/dev/recs")).json();
    $("#recs").innerHTML = `<option value="">録画を再生…</option>` + list.map((f) => `<option>${f}</option>`).join("");
  } catch { /* サーバーが古いときは再生なし */ }
}
loadRecs();

$("#recs").onchange = async () => {
  const f = $("#recs").value;
  if (!f) return;
  const rec = await (await fetch(`/input/out/${f}`)).json();
  [1, 2].forEach((pid) => { counters[pid] = new RepCounter(); history[pid] = []; });
  replaying = true;
  const [w, h] = rec.size?.[0] ? rec.size : [1280, 720];
  const t0 = rec.frames[0]?.t ?? 0, start = performance.now();
  let i = 0;
  status(`再生中：${f}`);
  const step = () => {
    const el = (performance.now() - start) / 1000;
    while (i < rec.frames.length && rec.frames[i].t - t0 <= el) { const fr = rec.frames[i++]; process(fr.t, fr.people, w, h); }
    if (i < rec.frames.length) requestAnimationFrame(step);
    else { replaying = false; status(`再生が終わりました：${f}`); $("#recs").value = ""; }
  };
  step();
};

$("#reset").onclick = () => [1, 2].forEach((pid) => counters[pid].reset());
