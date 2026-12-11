// ユーザーの入力（髙尾さん）：MediaPipe で骨格を読み、腕の角度・技・筋トレの回数をサーバーに送る。
// 送る形は mock/input.sample.json。カメラは URL に ?cam を付けたときだけ使う。キーボードはいつでも使える。
import { openCamera, createPose, personOf, screenPlayer } from "./pose.js";
import { RepCounter } from "./reps.js";

const COOL = 0.8; // 技を続けて出せるまでの秒数

const KEYS = {
  1: { punchL: "a", punchR: "s", kick: "d", dodgeL: "q", dodgeR: "e", pushup: "1", squat: "2" },
  2: { punchL: "j", punchR: "k", kick: "l", dodgeL: "u", dodgeR: "o", pushup: "8", squat: "9" },
};

export function startInput(send, ui) {
  ui.setHelp([
    "キーボード（Enter でスタート、Esc で最初から）",
    "1P  A/S パンチ  D キック  Q/E よけ  1/2 筋トレ",
    "2P  J/K パンチ  L キック  U/O よけ  8/9 筋トレ",
    "カメラで遊ぶときは URL に ?cam を付ける。2P の画面は ?cam&player=2（筋トレの調整は /input/dev.html）",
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
    if (k === "escape") send({ type: "reset" }); // いつでも最初から
    for (const pid of [1, 2]) {
      const m = KEYS[pid];
      if (k === m.kick) send({ type: "action", player: pid, action: "kick" });
      if (k === m.dodgeL) send({ type: "action", player: pid, action: "dodge_l" });
      if (k === m.dodgeR) send({ type: "action", player: pid, action: "dodge_r" });
      for (const ex of ["pushup", "squat"]) if (k === m[ex]) send({ type: "rep", player: pid, exercise: ex, count: 1 });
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
  const video = await openCamera(document.createElement("video"));
  ui.camEl().appendChild(video);
  ui.onVideo?.(video);
  const pose = await createPose({ model: "full" });
  const player = screenPlayer(); // 1画面に1人。2台目の画面は URL に ?player=2 を付ける
  const lastAction = { 1: 0, 2: 0 };
  const reps = { 1: new RepCounter(), 2: new RepCounter() };

  function tick() {
    const now = performance.now();
    const p = personOf(pose.detectForVideo(video, now), player);
    camPlayers.clear();
    if (!p) ui.onPose?.(null, reps[player]);
    if (p) {
      const pid = p.player;
      camPlayers.add(pid);
      const r = readBody(p.lm, p.w);
      send({ type: "pose", player: pid, t: now / 1000, arm_l: r.arm_l, arm_r: r.arm_r, leg_l: r.leg_l, leg_r: r.leg_r, lean: r.lean });
      if (now / 1000 - lastAction[pid] > COOL) {
        let action = null;
        if (r.kick) action = "kick";
        else if (r.lean > 0.25) action = "dodge_l";
        else if (r.lean < -0.25) action = "dodge_r";
        if (action) { send({ type: "action", player: pid, action }); lastAction[pid] = now / 1000; }
      }
      // 筋トレの回数（web/input/reps.js）。サーバーは筋トレタイムのときだけ数える
      for (const exercise of reps[pid].update(now / 1000, p.w, p.lm)) send({ type: "rep", player: pid, exercise, count: 1 });
      // 筋トレの画面（src/game/TrainingView.tsx）へ：骨格の線・種目のヒント・「浅い」の演出
      for (const exercise of reps[pid].misses) ui.onMiss?.(exercise);
      ui.onPose?.(p, reps[pid]);
    }
    requestAnimationFrame(tick);
  }
  tick();
}

const sub = (a, b) => [a.x - b.x, a.y - b.y, a.z - b.z];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const angle = (a, b) => Math.acos(Math.max(-1, Math.min(1, dot(a, b) / (Math.hypot(...a) * Math.hypot(...b) || 1))));
const unit = (a) => { const n = Math.hypot(...a) || 1; return a.map((v) => v / n); };
const mid = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, z: (a.z + b.z) / 2 });
const without = (a, n) => { const k = dot(a, n); return a.map((v, i) => v - k * n[i]); };   // a から n の向きの分を除く
const clamp1 = (v) => Math.max(-1, Math.min(1, v));

// 映像が左右反転するカメラのときは、URL に ?mirror を付けて、骨格の左右を入れ替える（12/11 佐藤さん）
const MIRROR = new URLSearchParams(location.search).has("mirror");
const SWAP = [[7, 8], [11, 12], [13, 14], [15, 16], [23, 24], [25, 26], [27, 28]];
const swapLR = (a) => { const b = a.slice(); for (const [i, j] of SWAP) { b[i] = a[j]; b[j] = a[i]; } return b; };

// 骨格（MediaPipe の33点）から、腕と脚の角度・体の傾き・キックを読む。
// 鼻 0、耳 7/8、肩 11/12、ひじ 13/14、手首 15/16、腰 23/24、ひざ 25/26、足首 27/28（左/右）
// 体の向きは体から決める（カメラの軸の正負に頼らない。12/11 佐藤さん）：
//   上＝画像の上（腰から肩の向きで確かめる）、左＝右の腰から左の腰、前＝顔の向く方（耳から鼻）
function readBody(lm, w) {
  if (MIRROR) { lm = swapLR(lm); w = swapLR(w); }
  const spine = sub(mid(w[11], w[12]), mid(w[23], w[24]));
  let up = [0, -1, 0];                                         // 画像の y は下向き
  if (dot(spine, up) < 0) up = up.map((v) => -v);
  const left = unit(without(sub(w[23], w[24]), up));           // 腰の線を水平にしたもの（上半身を倒しても変わらない）
  let fwd = unit(without(without([0, 0, -1], up), left));      // カメラの方
  if (dot(sub(w[0], mid(w[7], w[8])), fwd) < 0) fwd = fwd.map((v) => -v);   // 顔の向く方を前にする
  const lean = Math.atan2(dot(spine, left), dot(spine, up));   // 体を左に倒すと正
  // 上の骨（肩→ひじ、腰→ひざ）の向きを、ロボットの関節の順（前へ上げる → 横へ開く）に分ける。side は左 1、右 -1
  const swing = (a, b, side) => {
    const d = unit(sub(w[b], w[a]));
    let pitch = Math.atan2(dot(d, fwd), -dot(d, up));          // 下ろして 0、前へ水平で π/2
    if (pitch < -1.2) pitch += 2 * Math.PI;                    // 真上より後ろへ回ったとき
    return [pitch, Math.asin(clamp1(side * dot(d, left)))];    // 横へ開くと正（内へ寄せると負）
  };
  const bend = (a, b, c) => Math.PI - angle(sub(w[a], w[b]), sub(w[c], w[b]));   // 伸ばして 0
  const arm = (s, e, wr, side) => { const [p, r] = swing(s, e, side); return { shoulder_pitch: p, shoulder_roll: r, elbow: bend(s, e, wr) }; };
  // 脚は、腰とひざが映っているときだけ送る（映っていないと、推定がでたらめになるため）。蹴ったかは物理（sim/arena.py）が決める
  const seen = (...ids) => ids.every((i) => (lm[i].visibility ?? 1) > 0.5);
  const leg = (h, k, an, side) => {
    if (!seen(h, k)) return null;
    const [p, r] = swing(h, k, side);
    return { hip_pitch: p, hip_roll: r, knee: bend(h, k, an) };
  };
  const kick = lm[27].y < lm[25].y - 0.02 || lm[28].y < lm[26].y - 0.02;  // 足首がひざより上
  return { arm_l: arm(11, 13, 15, 1), arm_r: arm(12, 14, 16, -1), leg_l: leg(23, 25, 27, 1), leg_r: leg(24, 26, 28, -1), lean, kick };
}
