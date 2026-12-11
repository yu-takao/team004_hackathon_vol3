// 筋トレの試験台（髙尾さん）：カメラの骨格から種目ごとの値をグラフにし、回数を数える。録画して web/input/out/ に保存し、再生もできる。
import { openCamera, createPose, personOf, BONES } from "./pose.js";
import { EXERCISES, RepCounter } from "./reps.js";

const $ = (s) => document.querySelector(s);
const status = (t) => ($("#status").textContent = t);
const COLORS = { 1: "#2f7dd1", 2: "#d1442f" };
const SPAN = 8; // グラフに出す秒数

// 1画面に1人。試験台はいつも 1P として数える（録画の中の人も 1P として扱う）
const P = 1;
let counter = new RepCounter();
let history = []; // [{t, values}]

// ---- 右の欄 ----
$("#panels").innerHTML = `
  <div class="player p1"><h2>1P <small id="posture"></small></h2>
    ${Object.entries(EXERCISES).map(([name, c]) => `
      <div class="ex"><span>${c.label}<br><small class="v" data-e="${name}">-</small></span>
        <b data-c="${name}">0</b><canvas data-g="${name}"></canvas></div>`).join("")}
  </div>`;

function drawGraph(name) {
  const cv = document.querySelector(`canvas[data-g="${name}"]`);
  const W = (cv.width = cv.clientWidth), H = (cv.height = cv.clientHeight);
  const g = cv.getContext("2d");
  const c = EXERCISES[name];
  const [lo, hi] = c.range;
  const y = (v) => H - ((v - lo) / (hi - lo)) * H;
  const lines = c.abs ? [c.on, -c.on, c.off, -c.off] : [c.on, c.off];
  lines.forEach((v, i) => { g.strokeStyle = (c.abs ? i < 2 : i === 0) ? "#c0392b" : "#27ae60"; g.beginPath(); g.moveTo(0, y(v)); g.lineTo(W, y(v)); g.stroke(); });
  const h = history;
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
function drawSkeleton(p, w, h) {
  overlay.width = w; overlay.height = h;
  const g = overlay.getContext("2d");
  g.clearRect(0, 0, w, h);
  if (!p) return;
  g.lineWidth = 4;
  g.strokeStyle = COLORS[P];
  for (const [a, b] of BONES) {
    g.beginPath(); g.moveTo(p.lm[a].x * w, p.lm[a].y * h); g.lineTo(p.lm[b].x * w, p.lm[b].y * h); g.stroke();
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
// p：{ lm, w } か null（映っていない）
function process(t, p, w, h) {
  drawSkeleton(p, w, h);
  if (p) {
    counter.update(t, p.w, p.lm).forEach((ex) => sendRep(P, ex));
    history.push({ t, values: { ...counter.values } });
    while (history.length && history[0].t < t - SPAN) history.shift();
  }
  const pn = { upright: "立っている → スクワット", flat: "寝ている → 腕立て伏せ" }[counter.posture] ?? "体の向きが分からない";
  $("#posture").textContent = `${pn}（胴の傾き ${counter.tilt == null ? "-" : Math.round(counter.tilt)}°）`;
  for (const name of Object.keys(EXERCISES)) {
    document.querySelector(`b[data-c="${name}"]`).textContent = counter.counts[name] + (counter.missCounts[name] ? `（浅い ${counter.missCounts[name]}）` : "");
    const vals = history.length ? history[history.length - 1].values : {};
    document.querySelector(`.v[data-e="${name}"]`).textContent = p ? fmt(name, vals) : "映っていない";
    drawGraph(name);
  }
  if (recording) recording.frames.push({ t: +t.toFixed(3), people: p ? [slim(p)] : [] });
}
const r4 = (v) => Math.round(v * 1e4) / 1e4;
const slim = (p) => ({
  player: P,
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
        process(now / 1000, personOf(pose.detectForVideo(video, now), P), video.videoWidth, video.videoHeight);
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
  const rec = await (await fetch(`/input/out/${f}`, { cache: "no-store" })).json();
  counter = new RepCounter(); history = [];
  replaying = true;
  const [w, h] = rec.size?.[0] ? rec.size : [1280, 720];
  const t0 = rec.frames[0]?.t ?? 0, start = performance.now();
  let i = 0;
  status(`再生中：${f}`);
  const step = () => {
    const el = (performance.now() - start) / 1000;
    while (i < rec.frames.length && rec.frames[i].t - t0 <= el) { const fr = rec.frames[i++]; process(fr.t, fr.people[0] ?? null, w, h); }
    if (i < rec.frames.length) requestAnimationFrame(step);
    else { replaying = false; status(`再生が終わりました：${f}`); $("#recs").value = ""; }
  };
  step();
};

$("#reset").onclick = () => counter.reset();
