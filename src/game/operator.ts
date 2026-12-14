/**
 * 対戦中の「操作している人の骨格」の小窓（髙尾さん、12/12）。
 * 1コマの players[].input（最後に受けた腕の角度と技）から、カメラに映った人の骨格を描く。
 * 通しの見本（サーバーの --demo）で、対戦を CPU が代わりに戦うときに、カメラの小窓の代わりに出す。
 * 腕の角度は input.js がカメラから読むものと同じ（shoulder_pitch：下ろして0・前へ水平でπ/2、elbow：伸ばして0）。
 */
import type { Frame, PlayerId } from "./types";

type Arm = { shoulder_pitch: number; shoulder_roll: number; elbow: number };
type V3 = [number, number, number];

const GUARD: Arm = { shoulder_pitch: 0.3, shoulder_roll: 0, elbow: 1.6 };
const ARM_COLOR = "#ffb02e"; // 筋トレの画面（web/input/training.js）の骨格の色と同じ
const LEG_COLOR = "#3fd0ff";
const BODY_COLOR = "#ffffff";
const YAW = 0.85;            // 人を斜め前から見る（前へのパンチが横へ伸びて見えるように）

export function createOperatorView(canvas: HTMLCanvasElement, player: PlayerId) {
  const ctx = canvas.getContext("2d")!;
  const cur = { l: { ...GUARD }, r: { ...GUARD }, lean: 0, kick: 0 };
  let lastT = performance.now();

  function update(f: Frame) {
    const now = performance.now();
    const dt = Math.min(0.1, (now - lastT) / 1000);
    lastT = now;
    const inp = f.players.find((p) => p.id === player)?.input;
    // 目標の姿勢。技は出してから少しのあいだだけ形に出す（よけ：上体を倒す、キック：右脚を上げる）
    const age = inp?.action_age ?? 99;
    const act = age < 0.5 ? inp?.action : undefined;
    const lean = act === "dodge_l" ? 0.45 : act === "dodge_r" ? -0.45 : (inp?.lean ?? 0);
    const k = 1 - Math.exp(-dt * 18); // 角度をなめらかに追う（カメラの人の腕は一瞬では動かないため）
    for (const side of ["l", "r"] as const) {
      const want = (inp?.[`arm_${side}`] as Arm | undefined) ?? GUARD;
      const c = cur[side];
      c.shoulder_pitch += (want.shoulder_pitch - c.shoulder_pitch) * k;
      c.shoulder_roll += ((want.shoulder_roll ?? 0) - c.shoulder_roll) * k;
      c.elbow += (want.elbow - c.elbow) * k;
    }
    cur.lean += (lean - cur.lean) * k;
    cur.kick += ((act === "kick" ? 1 : 0) - cur.kick) * k;
    draw(f.phase);
  }

  function draw(phase: string) {
    const W = canvas.width, H = canvas.height;
    ctx.fillStyle = "#14161c";
    ctx.fillRect(0, 0, W, H);
    // 床の線
    ctx.strokeStyle = "rgba(255,255,255,0.08)";
    for (let i = 1; i < 6; i++) { ctx.beginPath(); ctx.moveTo(0, H * (0.55 + i * 0.09)); ctx.lineTo(W, H * (0.55 + i * 0.09)); ctx.stroke(); }

    // 人の体の座標（m）：x 人の左、y 上、z 前（カメラの方）
    const hip: V3 = [0, 0.95, 0];
    const lean = cur.lean;
    const up: V3 = [-Math.sin(lean), Math.cos(lean), 0]; // 上体の向き（左へ倒すと正）
    const leftAx: V3 = [Math.cos(lean), Math.sin(lean), 0];
    const at = (o: V3, a: V3, s: number): V3 => [o[0] + a[0] * s, o[1] + a[1] * s, o[2] + a[2] * s];
    const chest = at(hip, up, 0.5);
    const neck = at(hip, up, 0.6);
    const head = at(hip, up, 0.78);
    const sh = { l: at(chest, leftAx, 0.2), r: at(chest, leftAx, -0.2) };
    const hp = { l: at(hip, leftAx, 0.1), r: at(hip, leftAx, -0.1) };

    // 腕：上の骨は下向きから前へ shoulder_pitch だけ回し、外へ shoulder_roll 開く。前腕はさらに elbow だけ曲げる
    const arm = (side: "l" | "r") => {
      const a = cur[side], s = side === "l" ? 1 : -1;
      const dir = (pitch: number): V3 => {
        const d: V3 = [s * Math.sin(a.shoulder_roll), -Math.cos(pitch) * Math.cos(a.shoulder_roll), Math.sin(pitch) * Math.cos(a.shoulder_roll)];
        // 上体の傾きに合わせて回す
        return [d[0] * Math.cos(lean) - d[1] * Math.sin(lean), d[0] * Math.sin(lean) + d[1] * Math.cos(lean), d[2]];
      };
      const elbow = at(sh[side], dir(a.shoulder_pitch), 0.3);
      const hand = at(elbow, dir(a.shoulder_pitch + a.elbow), 0.28);
      return { elbow, hand };
    };
    const L = arm("l"), R = arm("r");

    // 脚：キックのときは右脚を前へ上げる
    const leg = (side: "l" | "r", kick: number) => {
      const s = side === "l" ? 1 : -1;
      const hipP = hp[side];
      const knee: V3 = [hipP[0] + s * 0.03, hipP[1] - 0.45 * Math.cos(kick * 1.3), 0.45 * Math.sin(kick * 1.3)];
      const ankle: V3 = [knee[0], knee[1] - 0.45 * Math.cos(kick * 0.4), knee[2] + 0.45 * Math.sin(kick * 0.4)];
      return { knee, ankle };
    };
    const LL = leg("l", 0), RL = leg("r", cur.kick);

    // カメラ：人の正面から少し斜め、少し上から
    const P = (v: V3): [number, number] => {
      const x = v[0] * Math.cos(YAW) + v[2] * Math.sin(YAW);
      const z = -v[0] * Math.sin(YAW) + v[2] * Math.cos(YAW);
      const y = v[1] - 0.95;
      const d = 2.6 - z;
      const f = H * 1.05;
      return [W * 0.5 + (x * f) / d, H * 0.57 - (y * f) / d];
    };
    const line = (a: V3, b: V3, color: string, w = 5) => {
      const [x1, y1] = P(a), [x2, y2] = P(b);
      ctx.strokeStyle = color; ctx.lineWidth = w; ctx.lineCap = "round";
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
    };
    const dot = (a: V3, color = "#fff", r = 4) => {
      const [x, y] = P(a);
      ctx.fillStyle = color; ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
    };

    // 奥のものから描く（YAW で人の左側がカメラから見て奥になる）
    line(hp.l, LL.knee, LEG_COLOR); line(LL.knee, LL.ankle, LEG_COLOR);
    line(sh.l, L.elbow, ARM_COLOR); line(L.elbow, L.hand, ARM_COLOR);
    line(hp.l, hp.r, BODY_COLOR, 4); line(sh.l, sh.r, BODY_COLOR, 4);
    line(hp.l, sh.l, BODY_COLOR, 4); line(hp.r, sh.r, BODY_COLOR, 4); line(chest, neck, BODY_COLOR, 3);
    line(hp.r, RL.knee, LEG_COLOR); line(RL.knee, RL.ankle, LEG_COLOR);
    line(sh.r, R.elbow, ARM_COLOR); line(R.elbow, R.hand, ARM_COLOR);
    for (const j of [sh.l, sh.r, hp.l, hp.r, L.elbow, R.elbow, LL.knee, RL.knee, LL.ankle, RL.ankle]) dot(j);
    dot(L.hand, ARM_COLOR, 6); dot(R.hand, ARM_COLOR, 6);
    const [hx, hy] = P(head);
    ctx.strokeStyle = BODY_COLOR; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.arc(hx, hy, H * 0.06, 0, Math.PI * 2); ctx.stroke();

    // 見出し
    ctx.fillStyle = "rgba(0,0,0,0.55)";
    ctx.fillRect(0, 0, W, 26);
    ctx.fillStyle = "#fff";
    ctx.font = "bold 14px sans-serif";
    ctx.fillText(`${player}P の動き（カメラの骨格）`, 8, 18);
    if (phase === "fight") {
      ctx.fillStyle = "#ff4d4d";
      ctx.beginPath(); ctx.arc(W - 14, 13, 5, 0, Math.PI * 2); ctx.fill();
    }
  }

  return { update };
}
