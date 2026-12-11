// 筋トレタイムの画面を単体で試すページ（/input/training.html）。
//   カメラ：/input/training.html            2台目の画面は ?player=2
//   録画の再生：/input/training.html?rec=rec-000000-synth.json（カメラなしで画面を確かめる。くり返し再生する）
// サーバーにつながっていれば、スタートでゲームを始め、残り時間・回数・筋肉量はサーバーの1コマを使う。
// つながっていなければ、この画面だけで60秒の筋トレタイムを回す。
import { openCamera, createPose, personOf, screenPlayer } from "./pose.js";
import { RepCounter } from "./reps.js";
import { createTrainingView } from "./training.js";

const $ = (s) => document.querySelector(s);
const status = (t) => ($("#status").textContent = t);
const params = new URLSearchParams(location.search);
const player = screenPlayer();
const view = createTrainingView($("#trn"), { player });
const counter = new RepCounter();

// ---- サーバー ----
let ws = null, online = false, phase = "lobby", lastPhase = null;
function connect() {
  ws = new WebSocket(`ws://${location.host}/ws`);
  ws.onopen = () => { online = true; status(""); };
  ws.onclose = () => { online = false; status("サーバーなし（この画面だけで動かす）"); setTimeout(connect, 2000); };
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.type === "frame") onFrame(m);
  };
}
connect();
const send = (msg) => { if (online && ws.readyState === 1) ws.send(JSON.stringify(msg)); };

const DURATION = { training: 60 };
function onFrame(f) {
  const me = f.players.find((p) => p.id === player);
  if (f.phase === "training" && lastPhase !== "training") DURATION.training = Math.max(f.time_left, 1);
  setPhase(f.phase);
  view.state({ phase: f.phase, time_left: f.time_left, duration: DURATION.training, round: f.round, counts: me?.reps, muscle: me?.muscle });
}

function setPhase(p) {
  if (p === lastPhase) return;
  if (p === "training") view.message("スタート！");
  else if (lastPhase === "training") view.message(p === "fight" ? "おわり！ 対戦へ" : "おわり！", 0);
  $("#start").style.display = p === "lobby" || p === "result" || (p !== "training" && !online) ? "" : "none";
  phase = lastPhase = p;
}

// ---- サーバーなしのとき：この画面で60秒を回す ----
const local = { t: 0, counts: { pushup: 0, squat: 0 }, muscle: { arm_l: 1, arm_r: 1, leg_l: 1, leg_r: 1 } };
const GROUPS = { pushup: ["arm_l", "arm_r"], squat: ["leg_l", "leg_r"] };
setInterval(() => {
  if (online) return;
  if (phase === "training") {
    local.t -= 0.1;
    if (local.t <= 0) setPhase("done");
  }
  view.state({ phase: phase === "training" ? "training" : "lobby", time_left: Math.max(0, local.t), duration: 60, counts: local.counts, muscle: local.muscle });
}, 100);

function start() {
  if (online) return send({ type: "start" });
  Object.assign(local, { t: 60, counts: { pushup: 0, squat: 0 }, muscle: { arm_l: 1, arm_r: 1, leg_l: 1, leg_r: 1 } });
  lastPhase = null;
  setPhase("training");
}
$("#start").onclick = start;
addEventListener("keydown", (e) => { if (e.key === "Enter") start(); });

// ---- 1コマごと（カメラでも録画でも同じ） ----
function onPose(t, person) {
  if (person) {
    const done = counter.update(t, person.w, person.lm);
    if (phase === "training") counter.misses.forEach((ex) => view.miss(ex));
    for (const ex of done) {
      if (phase !== "training") continue; // 筋トレタイムの外では数えない（サーバーも数えない）
      view.rep(ex);
      send({ type: "rep", player, exercise: ex, count: 1 });
      if (!online) {
        local.counts[ex]++;
        for (const g of GROUPS[ex]) local.muscle[g] = Math.min(2, local.muscle[g] + 0.05);
      }
    }
  }
  view.pose(person, counter);
}

if (params.get("rec")) {
  // 録画をくり返し再生する
  view.setVideo(null);
  const rec = await (await fetch(`/input/out/${params.get("rec")}`, { cache: "no-store" })).json();
  const frames = rec.frames, t0 = frames[0].t, span = frames.at(-1).t - t0 + 0.5;
  let start0 = performance.now(), i = 0, loop = 0;
  const step = () => {
    const el = (performance.now() - start0) / 1000;
    while (i < frames.length && frames[i].t - t0 <= el) { const fr = frames[i++]; onPose(fr.t + loop * span, fr.people[0] ?? null); }
    if (i >= frames.length) { i = 0; loop++; start0 = performance.now(); }
    requestAnimationFrame(step);
  };
  step();
} else {
  try {
    status("カメラを開いています…");
    const video = await openCamera(document.createElement("video"));
    view.setVideo(video);
    status("モデルを読み込んでいます…");
    const pose = await createPose({ model: params.get("model") === "lite" ? "lite" : "full" });
    status("");
    let lastT = -1;
    const tick = () => {
      if (video.currentTime !== lastT) {
        lastT = video.currentTime;
        const now = performance.now();
        onPose(now / 1000, personOf(pose.detectForVideo(video, now), player));
      }
      requestAnimationFrame(tick);
    };
    tick();
  } catch (e) { status("カメラを使えません: " + e); console.error(e); }
}
