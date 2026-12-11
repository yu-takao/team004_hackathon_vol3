// ユーザーの入力（髙尾さん）：MediaPipe で骨格を読み、腕の角度・技・筋トレの回数をサーバーに送る。
// 送る形は mock/input.sample.json。カメラは URL に ?cam を付けたときだけ使う。キーボードはいつでも使える。
import { PoseLandmarker, FilesetResolver } from "@mediapipe/tasks-vision";

const WASM = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.3.0/wasm";
const POSE_MODEL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task";
const COOL = 0.8; // 技を続けて出せるまでの秒数

const KEYS = {
  1: { punchL: "a", punchR: "s", kick: "d", dodgeL: "q", dodgeR: "e", jab: "1", squat: "2", side_bend: "3" },
  2: { punchL: "j", punchR: "k", kick: "l", dodgeL: "u", dodgeR: "o", jab: "8", squat: "9", side_bend: "0" },
};

export function startInput(send, ui) {
  ui.setHelp([
    "キーボード（Enter でスタート）",
    "1P  A/S パンチ  D キック  Q/E よけ  1/2/3 筋トレ",
    "2P  J/K パンチ  L キック  U/O よけ  8/9/0 筋トレ",
    "カメラで遊ぶときは URL に ?cam を付ける",
  ].join("\n"));
  startKeyboard(send);
  if (new URLSearchParams(location.search).has("cam")) startCamera(send, ui).catch((e) => ui.setStatus("カメラを使えません: " + e));
}

// ---- キーボード（カメラなしで試すとき） ----
function startKeyboard(send) {
  const down = new Set();
  const arm = { 1: { l: 0, r: 0 }, 2: { l: 0, r: 0 } }; // 0 = 下ろす、1 = 突き出す
  addEventListener("keydown", (e) => {
    const k = e.key.toLowerCase();
    if (e.repeat) return;
    down.add(k);
    if (k === "enter") send({ type: "start" });
    for (const pid of [1, 2]) {
      const m = KEYS[pid];
      if (k === m.kick) send({ type: "action", player: pid, action: "kick" });
      if (k === m.dodgeL) send({ type: "action", player: pid, action: "dodge_l" });
      if (k === m.dodgeR) send({ type: "action", player: pid, action: "dodge_r" });
      for (const ex of ["jab", "squat", "side_bend"]) if (k === m[ex]) send({ type: "rep", player: pid, exercise: ex, count: 1 });
    }
  });
  addEventListener("keyup", (e) => down.delete(e.key.toLowerCase()));
  const last = performance.now();
  setInterval(() => {
    for (const pid of [1, 2]) {
      const m = KEYS[pid];
      for (const [side, key] of [["l", m.punchL], ["r", m.punchR]]) {
        const target = down.has(key) ? 1 : 0;
        arm[pid][side] += (target - arm[pid][side]) * 0.5;
      }
      if (camPlayers.has(pid)) continue; // カメラで読めている人は、キーボードの姿勢を送らない
      const a = (v) => ({ shoulder_pitch: 0.3 + 1.27 * v, shoulder_roll: 0, elbow: 1.6 * (1 - v) });
      send({ type: "pose", player: pid, t: (performance.now() - last) / 1000, arm_l: a(arm[pid].l), arm_r: a(arm[pid].r), lean: 0 });
    }
  }, 1000 / 30);
}

// ---- カメラ（MediaPipe） ----
const camPlayers = new Set();

async function startCamera(send, ui) {
  const video = document.createElement("video");
  video.autoplay = true;
  video.playsInline = true;
  video.srcObject = await navigator.mediaDevices.getUserMedia({ video: { width: 1280, height: 720 } });
  ui.camEl().appendChild(video);
  await video.play();

  const files = await FilesetResolver.forVisionTasks(WASM);
  const pose = await PoseLandmarker.createFromOptions(files, {
    baseOptions: { modelAssetPath: POSE_MODEL, delegate: "GPU" },
    runningMode: "VIDEO",
    numPoses: 2,
  });
  const lastAction = { 1: 0, 2: 0 };

  function tick() {
    const now = performance.now();
    const res = pose.detectForVideo(video, now);
    camPlayers.clear();
    // 画面は鏡写しに見せるので、カメラの画像で右にいる人が、画面の左（1P）になる
    const people = res.landmarks.map((lm, i) => ({ lm, w: res.worldLandmarks[i], x: (lm[23].x + lm[24].x) / 2 }))
      .sort((a, b) => b.x - a.x);
    people.slice(0, 2).forEach((p, i) => {
      const pid = i + 1;
      camPlayers.add(pid);
      const r = readBody(p.lm, p.w);
      send({ type: "pose", player: pid, t: now / 1000, arm_l: r.arm_l, arm_r: r.arm_r, lean: r.lean });
      if (now / 1000 - lastAction[pid] > COOL) {
        let action = null;
        if (r.kick) action = "kick";
        else if (r.lean > 0.25) action = "dodge_l";
        else if (r.lean < -0.25) action = "dodge_r";
        if (action) { send({ type: "action", player: pid, action }); lastAction[pid] = now / 1000; }
      }
      // TODO（髙尾）：筋トレの回数を数えて { type: "rep" } を送る（ジャブ・スクワット・体を左右に倒す）
    });
    requestAnimationFrame(tick);
  }
  tick();
}

const sub = (a, b) => [a.x - b.x, a.y - b.y, a.z - b.z];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const angle = (a, b) => Math.acos(Math.max(-1, Math.min(1, dot(a, b) / (Math.hypot(...a) * Math.hypot(...b) || 1))));

// 骨格（MediaPipe の33点）から、腕の角度・体の傾き・キックを読む。
// 肩 11/12、ひじ 13/14、手首 15/16、腰 23/24、ひざ 25/26、足首 27/28（左/右）
function readBody(lm, w) {
  const armOf = (s, e, wr, h) => ({
    shoulder_pitch: angle(sub(w[h], w[s]), sub(w[e], w[s])),   // 腕を下ろして 0、上げるほど大きい（前か横かは、まだ分けていない）
    shoulder_roll: 0,
    elbow: Math.PI - angle(sub(w[s], w[e]), sub(w[wr], w[e])),  // 伸ばして 0
  });
  const sh = [(w[11].x + w[12].x) / 2, (w[11].y + w[12].y) / 2];
  const hp = [(w[23].x + w[24].x) / 2, (w[23].y + w[24].y) / 2];
  const lean = Math.atan2(sh[0] - hp[0], hp[1] - sh[1]);         // 向きの正負は、実際に体を倒して確かめる
  const kick = lm[27].y < lm[25].y - 0.02 || lm[28].y < lm[26].y - 0.02;  // 足首がひざより上
  return { arm_l: armOf(11, 13, 15, 23), arm_r: armOf(12, 14, 16, 24), lean, kick };
}
