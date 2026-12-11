/**
 * 効果音（Web Audio で合成する。音のファイルは使わない）。
 * ブラウザは人がクリックかキーを押すまで音を出せないので、最初の操作で鳴らせるようにする。
 */
let ctx: AudioContext | null = null;
let master: GainNode | null = null;
let muted = localStorage.getItem("fx-muted") === "1";

function ac(): AudioContext | null {
  if (!ctx) {
    try {
      ctx = new AudioContext();
      master = ctx.createGain();
      master.gain.value = muted ? 0 : 0.6;
      master.connect(ctx.destination);
    } catch {
      return null;
    }
  }
  if (ctx.state === "suspended") void ctx.resume();
  return ctx;
}

export function unlockAudio() {
  const wake = () => ac();
  addEventListener("pointerdown", wake);
  addEventListener("keydown", wake);
}

export function isMuted() {
  return muted;
}
export function setMuted(v: boolean) {
  muted = v;
  localStorage.setItem("fx-muted", v ? "1" : "0");
  if (master) master.gain.value = v ? 0 : 0.6;
}

/** 高さ（Hz）を時間で動かす音を1つ鳴らす */
function tone(o: {
  type?: OscillatorType;
  f: number[]; // 高さの折れ線（等間隔）
  dur: number;
  gain?: number;
  at?: number;
  attack?: number;
  filter?: { type: BiquadFilterType; f: number; q?: number };
}) {
  const a = ac();
  if (!a || !master) return;
  const t0 = a.currentTime + (o.at ?? 0);
  const osc = a.createOscillator();
  osc.type = o.type ?? "sine";
  osc.frequency.setValueAtTime(o.f[0], t0);
  o.f.slice(1).forEach((f, i) => osc.frequency.exponentialRampToValueAtTime(Math.max(20, f), t0 + (o.dur * (i + 1)) / (o.f.length - 1)));
  const g = a.createGain();
  g.gain.setValueAtTime(0.0001, t0);
  g.gain.exponentialRampToValueAtTime(o.gain ?? 0.3, t0 + (o.attack ?? 0.005));
  g.gain.exponentialRampToValueAtTime(0.0001, t0 + o.dur);
  let node: AudioNode = osc;
  if (o.filter) {
    const bq = a.createBiquadFilter();
    bq.type = o.filter.type;
    bq.frequency.value = o.filter.f;
    bq.Q.value = o.filter.q ?? 1;
    osc.connect(bq);
    node = bq;
  }
  node.connect(g).connect(master);
  osc.start(t0);
  osc.stop(t0 + o.dur + 0.05);
}

function noise(dur: number, gain: number, filterF: number, at = 0) {
  const a = ac();
  if (!a || !master) return;
  const t0 = a.currentTime + at;
  const buf = a.createBuffer(1, Math.ceil(a.sampleRate * dur), a.sampleRate);
  const d = buf.getChannelData(0);
  for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / d.length) ** 2;
  const src = a.createBufferSource();
  src.buffer = buf;
  const bq = a.createBiquadFilter();
  bq.type = "lowpass";
  bq.frequency.value = filterF;
  const g = a.createGain();
  g.gain.value = gain;
  src.connect(bq).connect(g).connect(master);
  src.start(t0);
}

export const sfx = {
  /** 殴った音。power が大きいほど重い */
  hit(power: number) {
    const p = Math.min(2, Math.max(0.2, power));
    noise(0.12 + 0.08 * p, 0.5 + 0.3 * p, 1200 + 1500 * p);
    tone({ f: [160 + 60 * p, 45], dur: 0.18 + 0.1 * p, gain: 0.5 + 0.2 * p });
    if (p > 1) tone({ type: "square", f: [90, 30], dur: 0.35, gain: 0.25, at: 0.03, filter: { type: "lowpass", f: 400 } });
  },
  /** やられた鳥の声。1P はアヒル（ガー）、2P はニワトリ（コケッ） */
  squawk(player: 1 | 2) {
    if (player === 1) {
      tone({ type: "sawtooth", f: [420, 380, 260], dur: 0.22, gain: 0.22, filter: { type: "bandpass", f: 1100, q: 3 } });
    } else {
      tone({ type: "sawtooth", f: [900, 1500, 700], dur: 0.12, gain: 0.18, filter: { type: "bandpass", f: 1800, q: 4 } });
      tone({ type: "sawtooth", f: [1100, 1700, 800], dur: 0.14, gain: 0.16, at: 0.13, filter: { type: "bandpass", f: 1900, q: 4 } });
    }
  },
  /** 筋トレの1回 */
  pop() {
    tone({ type: "triangle", f: [520, 1250], dur: 0.12, gain: 0.25 });
  },
  /** 部位がとれた：ゴム製のニワトリの「プギュー」 */
  squeak() {
    tone({ type: "sawtooth", f: [700, 1600, 1300, 500], dur: 0.6, gain: 0.25, filter: { type: "bandpass", f: 1400, q: 5 } });
    noise(0.15, 0.4, 3000);
  },
  /** 場外：すべり笛で落ちていく */
  fall() {
    tone({ f: [1800, 1500, 900, 300, 120], dur: 1.3, gain: 0.25, attack: 0.05 });
    tone({ type: "triangle", f: [1810, 1510, 905, 302, 121], dur: 1.3, gain: 0.12, attack: 0.05 });
  },
  /** 対戦の始まり：ピッ、ピーッ */
  whistle() {
    const v = (at: number, dur: number) =>
      tone({ type: "square", f: [2300, 2500, 2300, 2500, 2300], dur, gain: 0.12, at, filter: { type: "lowpass", f: 4000 } });
    v(0, 0.12);
    v(0.2, 0.5);
  },
  /** 筋トレの始まり：ゴーン */
  gong() {
    [110, 220, 331, 440, 587].forEach((f, i) => tone({ f: [f, f * 0.99], dur: 2.2 - i * 0.3, gain: 0.25 / (i + 1), attack: 0.01 }));
  },
  /** 1本・勝ち：ファンファーレ */
  fanfare(long = false) {
    const notes = long ? [523, 659, 784, 1047, 784, 1047] : [523, 659, 784, 1047];
    const step = 0.13;
    notes.forEach((f, i) => {
      const last = i === notes.length - 1;
      tone({ type: "square", f: [f, f], dur: last ? 0.7 : step * 0.9, gain: 0.12, at: i * step, filter: { type: "lowpass", f: 3000 } });
      tone({ type: "triangle", f: [f / 2, f / 2], dur: last ? 0.7 : step * 0.9, gain: 0.15, at: i * step });
    });
  },
  /** 残り5秒のカウント */
  tick(final = false) {
    tone({ type: "square", f: final ? [1320, 1320] : [880, 880], dur: final ? 0.4 : 0.08, gain: 0.1, filter: { type: "lowpass", f: 3000 } });
  },
};
