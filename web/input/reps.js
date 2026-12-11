// 筋トレの回数を数える（髙尾さん）。MediaPipe の骨格から、種目ごとの「値」を出し、行って戻ったら1回と数える。
// ブラウザにも Node にも依存しない（Node で録画を流して閾値を詰めるため）。
//
// 種目は腕立て伏せとスクワットの2つ（12/11 髙尾さん）。どちらをしているかは、体の向きで自動で決める：
//   体が立っている（胴が縦）    → スクワット（squat）。ひざを曲げて伸ばす
//   体が寝ている（胴が横）      → 腕立て伏せ（pushup）。ひじを曲げて伸ばす
// 今の種目でない方は数えない（スクワット中の腕の動き、腕立て中の脚の動きで数えすぎないように）。
//
// on まで曲げてから off まで伸ばして1回。反応を優先して on・off は浅めにしてあり、「浅い」の判定はしない（12/11 髙尾さん）。
// 閾値は仮。試験台（/input/dev.html）で値のグラフを見て、ここを直す。

// 骨格の点：肩 11/12、ひじ 13/14、手首 15/16、腰 23/24、ひざ 25/26、足首 27/28（左/右）
const L = { sh: 11, el: 13, wr: 15, hip: 23, kn: 25, an: 27 };
const R = { sh: 12, el: 14, wr: 16, hip: 24, kn: 26, an: 28 };

export const EXERCISES = {
  // 値：ひじの角度（度）。伸ばして 160〜180。ひじが 125° まで曲がり、145° まで伸びたら1回。横から撮ると片腕が隠れるので、よく見える方の腕を使う
  // 反応を優先して浅くても数える（12/11 髙尾さん「深くなくてもこの際いいので反応を優先して」。前は 90° まで下ろして 155° まで伸ばす）
  pushup: { label: "腕立て伏せ", keys: ["pushup"], posture: "flat", on: 125, off: 145, dir: -1, minGap: 0.2, range: [50, 185] },
  // 値：ひざの角度（度、見える脚の平均）。立って 170 前後。ひざが 135° まで曲がり、155° まで伸びたら1回
  // 反応を優先して浅くても数える（12/11 髙尾さん。前は 100° までしゃがんで 160° まで立つ）
  squat: { label: "スクワット", keys: ["squat"], posture: "upright", on: 135, off: 155, dir: -1, minGap: 0.2, range: [60, 185] },
};

// 体の向き：胴（腰の中心→肩の中心）の、縦からの傾き（度）。UPRIGHT より小さければ立っている、FLAT より大きければ寝ている。
// あいだは前の判定のまま（しゃがむと前かがみになるので、余裕を持たせる）
// 寝ている判定は甘めにする（腕立て伏せの反応を優先。12/11 髙尾さん）。肩や腰が見えず傾きが出ないまま STALE 秒たったら、向きは「分からない」に戻す
export const POSTURE = { UPRIGHT: 40, FLAT: 50, STALE: 0.7 };
// 「浅い」とみなす深さ：off から on までのうち、この割合より深く曲げたのに on に届かなかったとき。
// 「浅い」の判定はやめた（12/11 髙尾さん「浅い判定はやっぱりいいです」）ので、Infinity にして出さない。戻すときは 0.4
export const MISS = Infinity;

const VIS = 0.5; // これより見えにくい点は使わない
// ならしの強さ（1 でならさない）。速くやっても数えるように 0.5 から上げた（12/11 髙尾さん）
const SMOOTH = 0.75;
const sub = (a, b) => [a.x - b.x, a.y - b.y, a.z - b.z];
const len = (v) => Math.hypot(v[0], v[1], v[2]);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const angleDeg = (a, o, b) => {
  const u = sub(a, o), v = sub(b, o);
  return (Math.acos(Math.max(-1, Math.min(1, dot(u, v) / (len(u) * len(v) || 1)))) * 180) / Math.PI;
};
const vis = (lm, ...idx) => Math.min(...idx.map((i) => lm[i].visibility ?? 1));
const seen = (lm, ...idx) => vis(lm, ...idx) >= VIS;
const mid = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, z: (a.z + b.z) / 2 });

// 骨格1人分から、種目ごとの値と体の傾きを出す。見えない部分は null。
// w：実寸の点（worldLandmarks、腰の中心が原点、m、y が下。軸はカメラにそろう）、lm：画像の点（visibility を使う）
export function features(w, lm) {
  const out = { pushup: null, squat: null, tilt: null };
  // 体の傾き：肩と腰が1つずつでも見えていれば出す（横から撮ると反対側が隠れるため）
  const shs = [11, 12].filter((i) => seen(lm, i)), hips = [23, 24].filter((i) => seen(lm, i));
  if (shs.length && hips.length) {
    const sh = shs.length === 2 ? mid(w[11], w[12]) : w[shs[0]];
    const hp = hips.length === 2 ? mid(w[23], w[24]) : w[hips[0]];
    const v = sub(sh, hp);
    out.tilt = (Math.acos(Math.min(1, Math.abs(v[1]) / (len(v) || 1))) * 180) / Math.PI;
  }
  // 腕立て伏せ：よく見える方の腕のひじの角度
  const arms = [L, R].filter((s) => seen(lm, s.sh, s.el, s.wr)).sort((a, b) => vis(lm, b.sh, b.el, b.wr) - vis(lm, a.sh, a.el, a.wr));
  if (arms.length) out.pushup = angleDeg(w[arms[0].sh], w[arms[0].el], w[arms[0].wr]);
  // スクワット：見える脚のひざの角度の平均
  const knees = [L, R].filter((s) => seen(lm, s.hip, s.kn, s.an)).map((s) => angleDeg(w[s.hip], w[s.kn], w[s.an]));
  if (knees.length) out.squat = knees.reduce((a, b) => a + b, 0) / knees.length;
  return out;
}

// 1つの値の「行って戻る」を数える。行き：on を越える、戻り：off まで戻る。
class Hysteresis {
  constructor(cfg) { this.cfg = cfg; this.active = false; this.last = -Infinity; this.ema = null; this.peak = 0; this.missed = false; }
  observe(v) {
    if (v != null) this.ema = this.ema == null ? v : this.ema + (v - this.ema) * SMOOTH; // ぶれを少しならす
  }
  // 1回数えたら true。浅かったときは false を返し、this.missed を true にする
  update(t, v) {
    this.missed = false;
    if (v == null) return false;
    this.observe(v);
    const c = this.cfg;
    let x = c.abs ? Math.abs(this.ema) : this.ema;
    if (c.dir < 0) x = -x;
    const on = c.dir < 0 ? -c.on : c.on, off = c.dir < 0 ? -c.off : c.off;
    this.peak = Math.max(this.peak, (x - off) / (on - off)); // 今の1回で、どこまで深く行ったか（0〜1、1 で on）
    if (!this.active && x >= on) { this.active = true; return false; }
    if (x <= off) {
      const deep = this.active, peak = this.peak;
      this.active = false;
      this.peak = 0;
      if (deep && t - this.last >= c.minGap) { this.last = t; return true; }
      if (!deep && peak >= (c.miss ?? MISS)) this.missed = true;
    }
    return false;
  }
}

// 1人分の数え役。update で、この1コマで数えた種目の一覧を返す。posture は今の体の向き（"upright"・"flat"・null）。
export class RepCounter {
  constructor(exercises = EXERCISES) {
    this.ex = exercises;
    this.counts = Object.fromEntries(Object.keys(exercises).map((k) => [k, 0]));
    this.missCounts = Object.fromEntries(Object.keys(exercises).map((k) => [k, 0])); // 浅くてノーカウントだった回数
    this.misses = [];
    this.hs = {};
    for (const cfg of Object.values(exercises)) for (const key of cfg.keys) this.hs[key] = new Hysteresis(cfg);
    this.values = {};
    this.posture = null;
    this.tilt = null;
  }
  update(t, w, lm) {
    this.values = features(w, lm);
    const tl = this.values.tilt;
    if (tl == null && this.posture && t - (this.tiltAt ?? t) > POSTURE.STALE) { this.posture = null; this.tilt = null; }
    if (tl != null) {
      this.tiltAt = t;
      this.tilt = this.tilt == null ? tl : this.tilt + (tl - this.tilt) * 0.3;
      if (this.tilt < POSTURE.UPRIGHT) this.posture = "upright";
      else if (this.tilt > POSTURE.FLAT) this.posture = "flat";
    }
    const done = [];
    this.misses = []; // この1コマで「浅い」と判定した種目
    for (const [name, cfg] of Object.entries(this.ex)) {
      let hit = false, missed = false;
      for (const key of cfg.keys) {
        const h = this.hs[key];
        if (cfg.posture && !this.allowed(cfg.posture)) { h.observe(this.values[key]); h.active = false; h.peak = 0; continue; }
        hit = h.update(t, this.values[key]) || hit;
        if (h.missed) missed = true;
      }
      if (hit) { this.counts[name]++; done.push(name); }
      else if (missed) { this.missCounts[name]++; this.misses.push(name); }
    }
    return done;
  }
  // その種目を数えてよい体の向きか。腕立て伏せ（flat）は、はっきり立っているとき以外は数える（寝ている向きが読めないことが多いため）
  allowed(posture) {
    return posture === this.posture || (posture === "flat" && this.posture !== "upright");
  }
  // 今している種目（体の向きから）。分からなければ null
  current() {
    return Object.keys(this.ex).find((n) => this.ex[n].posture === this.posture) ?? null;
  }
  reset() { for (const k in this.counts) this.counts[k] = this.missCounts[k] = 0; }

  // 画面の手応え用。種目ごとに { progress: 0〜1（戻りの位置で 0、行きの閾値で 1）, armed: 行ききって戻り待ちか, seen: 映っているか, active: 今の種目か }
  status() {
    const out = {};
    for (const [name, cfg] of Object.entries(this.ex)) {
      let progress = 0, armed = false, seen = false;
      for (const key of cfg.keys) {
        const h = this.hs[key];
        if (this.values[key] != null) seen = true;
        if (h.ema == null) continue;
        const x = cfg.abs ? Math.abs(h.ema) : h.ema;
        const p = (x - cfg.off) / (cfg.on - cfg.off); // dir が負でも、on と off の向きで正しく 0〜1 になる
        progress = Math.max(progress, Math.min(1, Math.max(0, p)));
        armed = armed || h.active;
      }
      out[name] = { progress, armed, seen, active: this.allowed(cfg.posture) && (cfg.posture === this.posture || this.posture == null) };
    }
    return out;
  }
}
