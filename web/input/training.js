// 筋トレタイムの画面（髙尾さん）。表示だけを受け持つ部品。矢島さんの画面（web/ や src/ の React）から差し込んで使う。
//
//   import { createTrainingView } from "/input/training.js";   // 見た目は /input/training.css
//   const view = createTrainingView(el, { player: 1 });
//   view.setVideo(video);                 // カメラの映像（鏡写しで背景に出す）。録画の再生なら null
//   view.pose(person, counter);           // カメラの1コマごと。person は pose.js の personOf、counter は reps.js の RepCounter
//   view.rep("pushup");                   // 1回数えたとき（演出）
//   view.miss("pushup");                  // 浅くてノーカウントのとき（演出）
//   view.state({ phase, time_left, duration, round, counts, muscle });  // サーバーの1コマから（1秒に30回でよい）
//   view.message("スタート！");           // 真ん中に大きく出す
import { EXERCISES } from "./reps.js";
import { BONES } from "./pose.js";

const MUSCLE_MAX = 2.0; // server/rules.py の MUSCLE_MAX
const INFO = {
  pushup: { part: "腕", groups: ["arm_l", "arm_r"], idle: "体を下ろそう", near: "もう少し下へ！", back: "押し上げて！", hidden: "腕が映っていない", other: "床に手をつくと腕立て伏せ" },
  squat: { part: "脚", groups: ["leg_l", "leg_r"], idle: "しゃがもう", near: "もう少し深く！", back: "立って！", hidden: "足まで映るように下がって", other: "立つとスクワット" },
};
// 骨格の線のうち、種目で光らせるところ
const LIMBS = {
  pushup: [[11, 13], [13, 15], [12, 14], [14, 16]],
  squat: [[23, 25], [25, 27], [24, 26], [26, 28]],
};
const COLOR = { pushup: "#ffb02e", squat: "#3fd0ff" };

export function createTrainingView(el, { player = 1 } = {}) {
  const names = Object.keys(EXERCISES).filter((n) => INFO[n]);
  el.classList.add("trn");
  el.innerHTML = `
    <div class="trn-bg"><canvas class="trn-sk"></canvas></div>
    <div class="trn-top">
      <span class="trn-p p${player}">${player}P</span>
      <div class="trn-title">筋トレタイム<small class="trn-round"></small><div class="trn-now"></div></div>
      <div class="trn-timer"><svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="44" class="bg"/><circle cx="50" cy="50" r="44" class="fg"/></svg><b>--</b></div>
    </div>
    <div class="trn-muscle">
      <h3>ロボットの筋肉</h3>
      ${names.map((n) => `<div class="trn-m" data-e="${n}"><span>${INFO[n].part}</span><i><em></em></i><b>1.00</b></div>`).join("")}
    </div>
    <div class="trn-cards">
      ${names.map((n) => `
        <div class="trn-card" data-e="${n}" style="--c:${COLOR[n]}">
          <div class="trn-name">${EXERCISES[n].label}<small>→ ${INFO[n].part}が強くなる</small></div>
          <div class="trn-count"><b>0</b><span>回</span></div>
          <div class="trn-meter"><i></i></div>
          <div class="trn-hint"></div>
          <div class="trn-plus">+1</div>
          <div class="trn-miss">浅い！ノーカウント</div>
        </div>`).join("")}
    </div>
    <div class="trn-msg"></div>`;
  const $ = (s) => el.querySelector(s);
  const card = (n) => el.querySelector(`.trn-card[data-e="${n}"]`);
  const sk = $(".trn-sk");
  const glow = {}; // 種目 → 光らせ終わる時刻
  let video = null;

  let curName = null;
  function drawSkeleton(person) {
    const w = video?.videoWidth || 1280, h = video?.videoHeight || 720;
    if (sk.width !== w) sk.width = w;
    if (sk.height !== h) sk.height = h;
    const g = sk.getContext("2d");
    g.clearRect(0, 0, w, h);
    if (!person) return;
    const lm = person.lm, now = performance.now();
    const seg = (a, b, color, width, blur) => {
      g.strokeStyle = color; g.lineWidth = width; g.shadowColor = color; g.shadowBlur = blur;
      g.beginPath(); g.moveTo(lm[a].x * w, lm[a].y * h); g.lineTo(lm[b].x * w, lm[b].y * h); g.stroke();
    };
    g.lineCap = "round";
    for (const [a, b] of BONES) seg(a, b, "rgba(255,255,255,.55)", 5, 0);
    for (const n of names) {
      const on = (glow[n] ?? 0) > now;
      if (curName && curName !== n && !on) continue; // 今の種目の手足だけ色を付ける
      for (const [a, b] of LIMBS[n]) seg(a, b, COLOR[n], on ? 16 : 8, on ? 30 : 8);
    }
    g.shadowBlur = 0;
    g.fillStyle = "#fff";
    for (const i of [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]) { g.beginPath(); g.arc(lm[i].x * w, lm[i].y * h, 6, 0, 7); g.fill(); }
  }

  let msgTimer;
  const api = {
    setVideo(v) {
      video = v;
      const bg = $(".trn-bg");
      bg.querySelector("video")?.remove();
      if (v) { v.classList.add("trn-video"); bg.prepend(v); }
      el.classList.toggle("no-video", !v);
    },
    pose(person, counter) {
      curName = counter.current();
      drawSkeleton(person);
      el.querySelector(".trn-now").textContent = !person ? "" : curName ? `いま：${EXERCISES[curName].label}` : "立つか、床に手をつこう";
      const st = counter.status();
      for (const n of names) {
        const s = st[n], c = card(n), info = INFO[n];
        c.querySelector(".trn-meter i").style.width = `${Math.round((s.armed ? 1 : s.progress) * 100)}%`;
        const cur = counter.posture != null;
        c.classList.toggle("armed", s.active && s.armed);
        c.classList.toggle("now", s.active);
        c.classList.toggle("rest", cur && !s.active);
        c.querySelector(".trn-hint").textContent = !person ? "カメラの前に立とう" : cur && !s.active ? info.other
          : !s.seen ? info.hidden : s.armed ? info.back : s.progress > 0.5 ? info.near : info.idle;
        c.classList.toggle("hidden", !!person && s.active && !s.seen);
        if (!s.active) c.querySelector(".trn-meter i").style.width = "0%";
      }
    },
    rep(name) {
      if (!INFO[name]) return;
      glow[name] = performance.now() + 450;
      const c = card(name);
      for (const k of [c, ...el.querySelectorAll(`.trn-m[data-e="${name}"]`)]) { k.classList.remove("pop"); void k.offsetWidth; k.classList.add("pop"); }
    },
    miss(name) {
      if (!INFO[name]) return;
      const c = card(name);
      c.classList.remove("missed"); void c.offsetWidth; c.classList.add("missed");
      clearTimeout(c._missTimer);
      c._missTimer = setTimeout(() => c.classList.remove("missed"), 1100);
    },
    state({ phase = "training", time_left = 0, duration = 60, round = 0, counts = {}, muscle = {} } = {}) {
      el.classList.toggle("off", phase !== "training");
      el.classList.toggle("hurry", phase === "training" && time_left <= 5);
      // 筋トレタイムの外（待ち・対戦）では、対戦の残り時間を出さない。待ちは満タン、それ以外は 0
      const left = phase === "training" ? time_left : phase === "lobby" ? duration : 0;
      $(".trn-timer b").textContent = Math.ceil(left);
      $(".trn-timer .fg").style.strokeDashoffset = `${276.5 * (1 - Math.max(0, Math.min(1, left / duration)))}`;
      $(".trn-round").textContent = round > 1 ? `（${round}本目の前）` : "";
      for (const n of names) {
        card(n).querySelector(".trn-count b").textContent = counts[n] ?? 0;
        const gs = INFO[n].groups.map((g) => muscle[g]).filter((v) => v != null);
        const v = gs.length ? gs.reduce((a, b) => a + b, 0) / gs.length : 1;
        const m = el.querySelector(`.trn-m[data-e="${n}"]`);
        m.querySelector("em").style.width = `${(v / MUSCLE_MAX) * 100}%`;
        m.querySelector("b").textContent = v >= MUSCLE_MAX ? "MAX" : v.toFixed(2);
      }
    },
    message(text, ms = 1400) {
      const m = $(".trn-msg");
      m.textContent = text;
      m.classList.add("on");
      clearTimeout(msgTimer);
      if (ms) msgTimer = setTimeout(() => m.classList.remove("on"), ms);
    },
    destroy() { el.innerHTML = ""; el.classList.remove("trn"); },
  };
  return api;
}
