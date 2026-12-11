// 筋トレの回数を数える（髙尾さん）。MediaPipe の骨格から、種目ごとの「値」を出し、行って戻ったら1回と数える。
// ブラウザにも Node にも依存しない（Node で録画を流して閾値を詰めるため）。
//
// 種目（mock/robot_parts.json の exercises）：
//   jab        シャドーのジャブ。腕を前へ伸ばして戻す。左右どちらの腕でも1回
//   squat      スクワット。ひざを曲げて伸ばす
// （体を左右に倒す side_bend は、胴の筋肉量とともに 12/11 14:33 になくなった）
//
// 閾値は仮。試験台（/input/dev.html）で値のグラフを見て、ここを直す。

// 骨格の点：肩 11/12、ひじ 13/14、手首 15/16、腰 23/24、ひざ 25/26、足首 27/28（左/右）
const L = { sh: 11, el: 13, wr: 15, hip: 23, kn: 25, an: 27 };
const R = { sh: 12, el: 14, wr: 16, hip: 24, kn: 26, an: 28 };

export const EXERCISES = {
  // 値：腕の伸び（肩〜手首の距離 ÷ 腕の長さ）。構えで 0.4 前後、伸ばしきって 1。手首が胸より下なら数えない（腕を下ろしているだけ）
  jab: { label: "ジャブ", keys: ["jab_l", "jab_r"], on: 0.85, off: 0.6, dir: 1, minGap: 0.2, range: [0, 1.1] },
  // 値：ひざの角度（度、左右の平均）。立って 170 前後、しゃがんで 90〜110
  squat: { label: "スクワット", keys: ["squat"], on: 120, off: 155, dir: -1, minGap: 0.5, range: [60, 185] },
};

const VIS = 0.5; // これより見えにくい点は使わない
const sub = (a, b) => [a.x - b.x, a.y - b.y, a.z - b.z];
const len = (v) => Math.hypot(v[0], v[1], v[2]);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const angleDeg = (a, o, b) => {
  const u = sub(a, o), v = sub(b, o);
  return (Math.acos(Math.max(-1, Math.min(1, dot(u, v) / (len(u) * len(v) || 1)))) * 180) / Math.PI;
};
const seen = (lm, ...idx) => idx.every((i) => (lm[i].visibility ?? 1) >= VIS);

// 骨格1人分から、種目ごとの値を出す。見えない部分は null。
// w：実寸の点（worldLandmarks、腰の中心が原点、m、y が下）、lm：画像の点（visibility を使う）
export function features(w, lm) {
  const out = { jab_l: null, jab_r: null, squat: null };
  const chestY = (w[11].y + w[12].y + w[23].y + w[24].y) / 4; // 肩と腰の中ほど
  for (const [key, s] of [["jab_l", L], ["jab_r", R]]) {
    if (!seen(lm, s.sh, s.el, s.wr)) continue;
    const arm = len(sub(w[s.el], w[s.sh])) + len(sub(w[s.wr], w[s.el]));
    const reach = len(sub(w[s.wr], w[s.sh])) / (arm || 1);
    out[key] = w[s.wr].y < chestY ? reach : 0; // y は下が正。手首が胸の中ほどより下なら 0
  }
  const knees = [L, R].filter((s) => seen(lm, s.hip, s.kn, s.an)).map((s) => angleDeg(w[s.hip], w[s.kn], w[s.an]));
  if (knees.length) out.squat = knees.reduce((a, b) => a + b, 0) / knees.length;
  return out;
}

// 1つの値の「行って戻る」を数える。行き：on を越える、戻り：off まで戻る。
class Hysteresis {
  constructor(cfg) { this.cfg = cfg; this.active = false; this.last = -Infinity; this.ema = null; }
  update(t, v) {
    if (v == null) return false;
    const c = this.cfg;
    this.ema = this.ema == null ? v : this.ema + (v - this.ema) * 0.5; // ぶれを少しならす
    let x = c.abs ? Math.abs(this.ema) : this.ema;
    if (c.dir < 0) x = -x;
    const on = c.dir < 0 ? -c.on : c.on, off = c.dir < 0 ? -c.off : c.off;
    if (!this.active && x >= on) { this.active = true; return false; }
    if (this.active && x <= off) {
      this.active = false;
      if (t - this.last >= c.minGap) { this.last = t; return true; }
    }
    return false;
  }
}

// 1人分の数え役。update で、この1コマで数えた種目の一覧を返す。
export class RepCounter {
  constructor(exercises = EXERCISES) {
    this.ex = exercises;
    this.counts = Object.fromEntries(Object.keys(exercises).map((k) => [k, 0]));
    this.hs = {};
    for (const [name, cfg] of Object.entries(exercises)) for (const key of cfg.keys) this.hs[key] = new Hysteresis(cfg);
    this.values = {};
  }
  update(t, w, lm) {
    this.values = features(w, lm);
    const done = [];
    for (const [name, cfg] of Object.entries(this.ex)) {
      let hit = false;
      for (const key of cfg.keys) hit = this.hs[key].update(t, this.values[key]) || hit;
      if (hit) { this.counts[name]++; done.push(name); }
    }
    return done;
  }
  reset() { for (const k in this.counts) this.counts[k] = 0; }

  // 画面の手応え用。種目ごとに { progress: 0〜1（戻りの位置で 0、行きの閾値で 1）, armed: 行ききって戻り待ちか, seen: 映っているか }
  status() {
    const out = {};
    for (const [name, cfg] of Object.entries(this.ex)) {
      let progress = 0, armed = false, seen = false;
      for (const key of cfg.keys) {
        const h = this.hs[key];
        if (this.values[key] != null) seen = true;
        if (h.ema == null) continue;
        let x = cfg.abs ? Math.abs(h.ema) : h.ema;
        const p = (x - cfg.off) / (cfg.on - cfg.off); // dir が負でも、on と off の向きで正しく 0〜1 になる
        progress = Math.max(progress, Math.min(1, Math.max(0, p)));
        armed = armed || h.active;
      }
      out[name] = { progress, armed, seen };
    }
    return out;
  }
}
