/**
 * 対戦の画面の上に重ねる 2D の表示と演出。バカゲーなので、シンプルに派手に。
 * - 上：1P・2P の札（名前・本数・筋肉のゲージ）と、まん中の残り時間
 * - 出来事：当たった（擬音・星・羽根・揺れ）、場面の切り替え（カットイン）、部位がとれた・場外・1本・勝ち
 * - 音：fx/sfx.ts（合成音）。粒：fx/particles.ts（canvas）
 * 3D の空間（scene.ts）とアバターには触らない。
 */
import { useEffect, useImperativeHandle, useRef, useState, type Ref } from "react";
import "./fx/fx.css";
import { createParticles, type Particles } from "./fx/particles";
import { isMuted, setMuted, sfx, unlockAudio } from "./fx/sfx";
import type { Frame, GameEvent, Group, PlayerId, PlayerState } from "./types";

// ---- 2羽 ----
const NAME: Record<PlayerId, string> = { 1: "アヒル", 2: "ニワトリ" };
const FACE: Record<PlayerId, string> = { 1: "🦆", 2: "🐔" };
const COLOR: Record<PlayerId, string> = { 1: "#2f9bff", 2: "#ff3b3b" };
const FEATHER: Record<PlayerId, string> = { 1: "#fff3b0", 2: "#ffffff" };
const GROUP: Record<Group, string> = { arm_l: "左手羽", arm_r: "右手羽", leg_l: "左もも", leg_r: "右もも" };
const PHASE: Record<string, string> = { lobby: "待ち", training: "筋トレ", fight: "対戦", round_end: "1本！", result: "決着" };
const ME: PlayerId = new URLSearchParams(location.search).get("player") === "2" ? 2 : 1;

// 擬音。強さで段を変える
const SOUNDS = [
  { max: 0.4, words: ["ペチッ", "ポコッ", "ぺしっ", "ぽふっ"] },
  { max: 1.0, words: ["ドカッ！", "バキッ！", "ボコッ！", "ゴスッ！", "メキッ！"] },
  { max: 1.8, words: ["ドゴォッ！！", "バゴォン！！", "ズドン！！", "グシャア！！"] },
  { max: Infinity, words: ["ドッカーン！！！", "会心の一撃！！", "ギャラクシー！！"] },
];
const pick = <T,>(a: T[]) => a[(Math.random() * a.length) | 0];

export interface HudHandle {
  onEvent(e: GameEvent): void;
}
interface Pop { id: number; text: string; x: number; y: number; rot: number; s: number; color: string }
interface Cut { id: number; mode: "band" | "zoom" | "drop"; title: string; sub?: string; color: string; dur: number }

export function Hud({ ref, frame, status, help, onStart, onReset, onShake }: {
  ref?: Ref<HudHandle>;
  frame: Frame | null;
  status: string;
  help: string;
  onStart(): void;
  /** いつでも最初から（待ちの画面に戻す。12/11 髙尾さん） */
  onReset?(): void;
  onShake(level: number): void;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const fx = useRef<Particles | null>(null);
  const nextId = useRef(1);
  const [pops, setPops] = useState<Pop[]>([]);
  const [cut, setCut] = useState<Cut | null>(null);
  const [flash, setFlash] = useState<{ id: number; color: string } | null>(null);
  const [combo, setCombo] = useState<{ id: number; player: PlayerId; n: number } | null>(null);
  const [muted, setMutedState] = useState(isMuted());
  const hits = useRef<Record<PlayerId, { t: number; n: number }>>({ 1: { t: 0, n: 0 }, 2: { t: 0, n: 0 } });
  const lastOff = useRef<Record<string, number>>({});
  const prevReps = useRef<Record<PlayerId, Record<string, number>> | null>(null);
  const lastSec = useRef(0);

  useEffect(() => {
    fx.current = createParticles(canvasRef.current!);
    unlockAudio();
    return () => fx.current?.dispose();
  }, []);

  const id = () => nextId.current++;
  const panelXY = (pid: PlayerId) => ({ x: pid === 1 ? 150 : innerWidth - 150, y: 130 });

  function showCut(c: Omit<Cut, "id">) {
    const cid = id();
    setCut({ ...c, id: cid });
    setTimeout(() => setCut((v) => (v?.id === cid ? null : v)), c.dur * 1000);
  }
  function showFlash(color: string) {
    setFlash({ id: id(), color });
  }

  // ---- 出来事 ----
  useImperativeHandle(ref, () => ({
    onEvent(e) {
      const W = innerWidth, H = innerHeight;
      const p = fx.current;
      switch (e.kind) {
        case "phase":
          if (e.phase === "training") {
            sfx.gong();
            showCut(e.round > 1
              ? { mode: "band", title: "鍛え直せ！", sub: `${Math.round(e.duration)}秒で筋肉を取り戻せ`, color: "#ffe14d", dur: 2 }
              : { mode: "band", title: "筋トレタイム！", sub: "腕立て伏せ → 手羽　スクワット → もも", color: "#ffe14d", dur: 2.4 });
            p?.emoji(W / 2, H * 0.62, "💪", 6);
          } else if (e.phase === "fight") {
            sfx.whistle();
            showCut({ mode: "zoom", title: "ファイッ！！", sub: `ROUND ${e.round}`, color: "#ff5a1f", dur: 1.6 });
            p?.stars(W / 2, H * 0.42, "#ffe14d", 24);
            onShake(0.6);
          }
          break;
        case "hit": {
          const power = e.power ?? 0.5;
          const tier = SOUNDS.find((s) => power < s.max)!;
          const x = W * (0.3 + Math.random() * 0.4), y = H * (0.28 + Math.random() * 0.2);
          const s = 0.6 + 0.35 * Math.min(power, 2);
          const pid = id();
          setPops((a) => [...a.slice(-5), { id: pid, text: pick(tier.words), x, y, rot: (Math.random() - 0.5) * 30, s, color: COLOR[e.attacker] }]);
          setTimeout(() => setPops((a) => a.filter((q) => q.id !== pid)), 900);
          sfx.hit(power);
          if (Math.random() < 0.6) setTimeout(() => sfx.squawk(e.target), 90);
          p?.stars(x, y, power > 1 ? "#ffe14d" : "#ffffff", 8 + Math.round(power * 8));
          if (power > 0.6) p?.feathers(x, y, FEATHER[e.target], Math.round(4 + power * 6));
          p?.sweat(x, y, 3 + Math.round(power * 3));
          if (e.target === ME) showFlash("rgba(255,0,40,.55)");
          else if (power > 1) showFlash("rgba(255,255,255,.45)");
          onShake(Math.min(1, 0.2 + power * 0.4));
          // 連打（同じ側が 1.2 秒以内に続けて当てる）
          const h = hits.current[e.attacker];
          const now = performance.now();
          h.n = now - h.t < 1200 ? h.n + 1 : 1;
          h.t = now;
          if (h.n >= 2) setCombo({ id: id(), player: e.attacker, n: h.n });
          break;
        }
        case "part_off": {
          // 同じまとまり（上腕と前腕など）が続けて届くので、1回にまとめる
          const kind = e.part.includes("arm") ? "手羽" : "もも";
          const key = `${e.player}${kind}`;
          if (performance.now() - (lastOff.current[key] ?? 0) < 1000) break;
          lastOff.current[key] = performance.now();
          sfx.squeak();
          showCut({ mode: "drop", title: `${kind}がもげた！！`, sub: `${FACE[e.player]} ${NAME[e.player]}、ピンチ！`, color: "#ff8a3d", dur: 2.2 });
          p?.feathers(W / 2, H * 0.45, FEATHER[e.player], 30);
          p?.emoji(W / 2, H * 0.5, "🍗", 3);
          onShake(1);
          break;
        }
        case "ring_out":
          sfx.fall();
          showCut({ mode: "zoom", title: "場外ーーッ！！", sub: `${FACE[e.player]} ${NAME[e.player]}、谷底へ…`, color: "#b46bff", dur: 2.2 });
          p?.feathers(W / 2, H * 0.4, FEATHER[e.player], 40);
          onShake(1);
          break;
        case "round_end":
          setTimeout(() => sfx.fanfare(), 300);
          showCut({ mode: "band", title: `${FACE[e.winner]} ${NAME[e.winner]} 1本！`,
            sub: e.reason === "ring_out" ? "場外で決まり！" : "時間切れ。重いほうの勝ち！", color: COLOR[e.winner], dur: 2.6 });
          p?.confetti(0, H, 60);
          p?.confetti(W, H, 60);
          break;
        case "result":
          sfx.fanfare(true);
          p?.rain(8);
          p?.feathers(W / 2, H * 0.3, FEATHER[e.winner], 40);
          if (e.winner === ME) showFlash("rgba(255,215,0,.6)");
          break;
      }
    },
  }));

  // ---- 1コマ：筋トレの回数と、残り5秒 ----
  useEffect(() => {
    if (!frame) return;
    const prev = prevReps.current;
    if (prev) {
      for (const pl of frame.players) {
        for (const [ex, n] of Object.entries(pl.reps)) {
          if (n > (prev[pl.id]?.[ex] ?? 0)) {
            sfx.pop();
            const { x, y } = panelXY(pl.id);
            fx.current?.emoji(x, y + 150, ex === "pushup" ? "💪" : "🦵", 2);
            fx.current?.sweat(x, y + 120, 4);
          }
        }
      }
    }
    prevReps.current = Object.fromEntries(frame.players.map((pl) => [pl.id, { ...pl.reps }])) as never;
    const sec = Math.ceil(frame.time_left);
    if (frame.phase === "fight" && sec !== lastSec.current && sec <= 5 && sec > 0) sfx.tick();
    lastSec.current = sec;
  }, [frame]);

  const idle = !frame || frame.phase === "lobby";
  const result = frame?.phase === "result";
  const winner: PlayerId | null = result && frame ? (frame.score[0] > frame.score[1] ? 1 : 2) : null;
  const sec = frame ? Math.ceil(frame.time_left) : 0;
  const urgent = frame?.phase === "fight" && sec <= 10;

  return (
    <div className="fx-font pointer-events-none fixed inset-0 select-none overflow-hidden text-white">
      {/* 上：札と残り時間 */}
      {frame && !idle && frame.phase !== "training" && ( /* 筋トレタイムは TrainingView が札とタイマーを出す */
        <>
          {frame.players.map((pl) => (
            <PlayerCard key={pl.id} pl={pl} wins={frame.score[pl.id - 1]} training={frame.phase === "training"}
              pump={(pl.reps.pushup ?? 0) + (pl.reps.squat ?? 0)} />
          ))}
          <div className="absolute left-1/2 top-3 flex -translate-x-1/2 flex-col items-center">
            <div className="rounded-full border-4 border-black bg-white px-4 py-0.5 text-sm text-black shadow-[3px_3px_0_#111]">
              ROUND {frame.round}・{PHASE[frame.phase] ?? frame.phase}
            </div>
            {frame.phase !== "round_end" && (
              <div key={urgent ? sec : "t"}
                className={`fx-outline mt-1 flex h-24 w-24 items-center justify-center rounded-full border-[5px] border-black text-5xl shadow-[5px_5px_0_#111] ${urgent ? "fx-heartbeat bg-red-500" : "bg-yellow-300"}`}
                style={{ ["--stroke" as string]: "5px", ["--drop" as string]: "3px" }}>
                {sec}
              </div>
            )}
          </div>
        </>
      )}

      {/* 待ち：タイトル */}
      {idle && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/45">
          <div className="fx-speedlines fx-rotate absolute -inset-[50%] opacity-40" />
          <div className="relative flex items-center gap-6 text-7xl">
            <span className="fx-wiggle inline-block">{FACE[1]}</span>
            <span className="fx-outline text-5xl text-yellow-300">VS</span>
            <span className="fx-wiggle inline-block [animation-delay:.3s]">{FACE[2]}</span>
          </div>
          <h1 className="fx-bob fx-outline relative mt-2 text-center text-[min(13vw,120px)] leading-[1.05]"
            style={{ ["--stroke" as string]: "10px", ["--drop" as string]: "10px" }}>
            <span className="text-yellow-300">ムキムキ</span><br />
            <span className="text-[#ff5a1f]">鳥ずもう</span>
          </h1>
          <p className="fx-outline relative mt-4 text-2xl" style={{ ["--stroke" as string]: "5px", ["--drop" as string]: "3px" }}>
            筋トレして、殴って、谷へ落とせ！
          </p>
          <StartButton label="スタート！" onClick={onStart} />
          <p className="relative mt-4 rounded-full bg-black/60 px-4 py-1 font-sans text-sm font-bold text-white">Enter でも始まる・{FACE[ME]} あなたは {ME}P（{NAME[ME]}）</p>
        </div>
      )}

      {/* 決着 */}
      {result && winner && (
        <div className="absolute inset-0 flex flex-col items-center justify-center" style={{ background: `radial-gradient(circle, ${COLOR[winner]}cc, #000c 75%)` }}>
          <div className="fx-speedlines fx-rotate absolute -inset-[50%] opacity-60" />
          <div className="fx-wiggle relative text-[120px] leading-none">🏆</div>
          <div className="fx-bob relative mt-2 text-[110px] leading-none">{FACE[winner]}</div>
          <h1 className="fx-outline relative mt-3 text-[min(10vw,96px)] text-yellow-300" style={{ ["--stroke" as string]: "10px", ["--drop" as string]: "8px" }}>
            {NAME[winner]}の勝ち！！
          </h1>
          <p className="fx-outline relative text-4xl" style={{ ["--stroke" as string]: "6px", ["--drop" as string]: "4px" }}>
            {frame!.score[0]} - {frame!.score[1]}{winner === ME ? "　あなたの勝ち！" : "　くやしい…"}
          </p>
          <StartButton label="もう一回！" onClick={onStart} />
        </div>
      )}

      {/* 粒 */}
      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" />

      {/* 画面のふちの光 */}
      {flash && (
        <div key={flash.id} className="fx-flash absolute inset-0"
          style={{ boxShadow: `inset 0 0 160px 50px ${flash.color}`, ["--dur" as string]: "0.5s" }} />
      )}

      {/* 擬音 */}
      {pops.map((q) => (
        <div key={q.id} className="fx-pop absolute" style={{ left: q.x, top: q.y, ["--rot" as string]: `${q.rot}deg`, ["--s" as string]: q.s }}>
          <div className="fx-burst absolute left-1/2 top-1/2 h-[170%] w-[150%] -translate-x-1/2 -translate-y-1/2 bg-black" />
          <div className="fx-burst absolute left-1/2 top-1/2 h-[150%] w-[132%] -translate-x-1/2 -translate-y-1/2" style={{ background: q.color }} />
          <div className="fx-outline relative whitespace-nowrap text-5xl text-yellow-300">{q.text}</div>
        </div>
      ))}

      {/* 連打 */}
      {combo && (
        <div key={combo.id} className="fx-combo absolute top-[230px]" style={{ [combo.player === 1 ? "left" : "right"]: 40 }}>
          <span className="fx-outline text-6xl" style={{ color: COLOR[combo.player] }}>{combo.n}</span>
          <span className="fx-outline ml-1 text-3xl text-yellow-300">連打！</span>
        </div>
      )}

      {/* カットイン */}
      {cut && <CutIn key={cut.id} c={cut} />}

      {/* 下：つながりの知らせ・操作の説明・音の切り替え */}
      {status && (
        <div className="absolute bottom-4 left-1/2 -translate-x-1/2 rounded-full border-4 border-black bg-red-500 px-5 py-1 text-sm shadow-[3px_3px_0_#111]">{status}</div>
      )}
      <div className="absolute bottom-4 left-4 flex items-end gap-3">
        <button className="pointer-events-auto rounded-full border-4 border-black bg-white px-3 py-1 text-xl text-black shadow-[3px_3px_0_#111] active:translate-y-0.5"
          onClick={() => { setMuted(!muted); setMutedState(!muted); }} title="音">
          {muted ? "🔇" : "🔊"}
        </button>
        {onReset && frame && frame.phase !== "lobby" && (
          <button className="pointer-events-auto rounded-full border-4 border-black bg-white px-3 py-1 text-base font-bold text-black shadow-[3px_3px_0_#111] active:translate-y-0.5"
            onClick={onReset} title="待ちの画面に戻す（Esc）">
            ↺ 最初から
          </button>
        )}
        {frame?.phase !== "training" && <div className="whitespace-pre font-sans text-xs text-white/60">{help}</div>}
      </div>
    </div>
  );
}

function StartButton({ label, onClick }: { label: string; onClick(): void }) {
  return (
    <button onClick={onClick}
      className="fx-wiggle pointer-events-auto relative mt-8 rounded-2xl border-[5px] border-black bg-yellow-300 px-14 py-4 text-4xl text-black shadow-[7px_7px_0_#111] transition-transform hover:scale-110 active:translate-y-1 active:shadow-[3px_3px_0_#111]">
      {label}
    </button>
  );
}

function PlayerCard({ pl, wins, training, pump }: { pl: PlayerState; wins: number; training: boolean; pump: number }) {
  const left = pl.id === 1;
  const groups = Object.keys(GROUP) as Group[];
  const avg = groups.reduce((s, g) => s + (pl.muscle[g] ?? 0), 0) / groups.length;
  return (
    <div className={`absolute top-3 w-[min(330px,38vw)] ${left ? "left-3 -rotate-2" : "right-3 rotate-2"}`}>
      <div className="rounded-2xl border-4 border-black p-3 shadow-[6px_6px_0_#111]" style={{ background: COLOR[pl.id] }}>
        <div className={`flex items-center gap-3 ${left ? "" : "flex-row-reverse"}`}>
          <div key={pump} className="fx-pump flex h-16 w-16 shrink-0 items-center justify-center rounded-full border-4 border-black bg-white text-5xl">
            {FACE[pl.id]}
          </div>
          <div className={`min-w-0 flex-1 ${left ? "" : "text-right"}`}>
            <div className="fx-outline truncate text-3xl" style={{ ["--stroke" as string]: "5px", ["--drop" as string]: "3px" }}>
              {NAME[pl.id]}
              {pl.id === ME && <span className="ml-2 rounded-md border-2 border-black bg-yellow-300 px-1.5 align-middle text-sm text-black [-webkit-text-stroke:0] [text-shadow:none]">YOU</span>}
            </div>
            <div className={`mt-1 flex gap-1 ${left ? "" : "justify-end"}`}>
              {[0, 1].map((i) => (
                <span key={i} className={`flex h-7 w-7 items-center justify-center rounded-full border-[3px] border-black text-base ${i < wins ? "bg-yellow-300" : "bg-black/30"}`}>
                  {i < wins ? "★" : ""}
                </span>
              ))}
              <span className="ml-1 self-center text-sm text-white/90">{pl.mass}kg</span>
            </div>
          </div>
        </div>
        {/* 筋肉のゲージ（4か所の平均。2.0 で満タン） */}
        <div className="mt-2 h-6 overflow-hidden rounded-full border-4 border-black bg-black/50">
          <div key={pump} className={`fx-gauge h-full ${left ? "" : "ml-auto"}`}
            style={{ width: `${Math.min(100, avg * 50)}%`, backgroundColor: avg < 0.5 ? "#ff3b3b" : avg < 1 ? "#ffb020" : "#7dff6b" }} />
        </div>
        <div className="mt-1.5 grid grid-cols-4 gap-1 font-sans text-[11px] font-bold">
          {groups.map((g) => {
            const v = pl.muscle[g] ?? 0;
            return (
              <div key={g} className="rounded-md border-2 border-black bg-black/40 px-1 py-0.5 text-center leading-tight">
                <div>{v <= 0 ? "🍗" : GROUP[g]}</div>
                <div>{v <= 0 ? "もげた" : `×${v.toFixed(2)}`}</div>
              </div>
            );
          })}
        </div>
        {training && (
          <div className={`mt-2 flex gap-2 text-lg ${left ? "" : "justify-end"}`}>
            <span className="rounded-lg border-[3px] border-black bg-white px-2 text-black">💪 {pl.reps.pushup ?? 0}</span>
            <span className="rounded-lg border-[3px] border-black bg-white px-2 text-black">🦵 {pl.reps.squat ?? 0}</span>
          </div>
        )}
      </div>
    </div>
  );
}

function CutIn({ c }: { c: Cut }) {
  const dur = { ["--dur" as string]: `${c.dur}s` };
  if (c.mode === "band")
    return (
      <div className="absolute inset-x-0 top-[34%] flex justify-center">
        <div className="fx-cutin w-[120vw] border-y-[6px] border-black py-4 text-center shadow-[0_10px_0_#111]" style={{ ...dur, background: c.color }}>
          <div className="fx-outline text-[min(11vw,96px)] leading-none" style={{ ["--stroke" as string]: "9px", ["--drop" as string]: "6px" }}>{c.title}</div>
          {c.sub && <div className="fx-outline mt-2 text-3xl" style={{ ["--stroke" as string]: "5px", ["--drop" as string]: "3px" }}>{c.sub}</div>}
        </div>
      </div>
    );
  const anim = c.mode === "zoom" ? "fx-zoomin" : "fx-drop";
  return (
    <div className="absolute inset-0 flex flex-col items-center justify-center">
      {c.mode === "zoom" && <div className="fx-speedlines fx-flash absolute -inset-[30%]" style={dur} />}
      <div className={`${anim} text-center`} style={dur}>
        <div className="fx-outline text-[min(14vw,140px)] leading-none" style={{ color: c.color, ["--stroke" as string]: "12px", ["--drop" as string]: "10px" }}>{c.title}</div>
        {c.sub && <div className="fx-outline mt-3 text-3xl" style={{ ["--stroke" as string]: "6px", ["--drop" as string]: "4px" }}>{c.sub}</div>}
      </div>
    </div>
  );
}
