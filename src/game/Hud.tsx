/**
 * 対戦の画面の上に重ねる表示（矢島さん）：場面・残り時間・本数・筋肉量と、出来事の知らせ。
 * web/ui から移した仮のもの。shadcn/ui の部品やデザインで作り直してよい。
 */
import type { Frame, GameEvent, Group } from "./types";
import { ROBOT_PARTS } from "./types";

const PHASE: Record<string, string> = { lobby: "待ち", training: "筋トレタイム", fight: "対戦", round_end: "1本", result: "結果" };
const GROUP: Record<Group, string> = { arm_l: "左腕", arm_r: "右腕", leg_l: "左脚", leg_r: "右脚" };
const COLOR = { 1: "#2f7dd1", 2: "#d1442f" } as const;

export function eventText(e: GameEvent): string | null {
  switch (e.kind) {
    case "phase": return PHASE[e.phase] ?? e.phase;
    case "ring_out": return `${e.player}P 場外！`;
    case "part_off": return `${e.player}P の部位がとれた`;
    case "round_end": return `${e.winner}P が1本（${e.reason === "ring_out" ? "場外" : "時間切れ"}）`;
    case "result": return `${e.winner}P の勝ち！`;
    default: return null;
  }
}

export function Hud({ frame, toast, status, help, onStart }: {
  frame: Frame | null;
  toast: string | null;
  status: string;
  help: string;
  onStart(): void;
}) {
  const idle = !frame || frame.phase === "lobby" || frame.phase === "result";
  return (
    <div className="pointer-events-none fixed inset-0 text-white">
      {frame && (
        <div className="absolute inset-x-0 top-3 text-center text-3xl font-bold">
          <span className="mx-4">{PHASE[frame.phase] ?? frame.phase}</span>
          {!idle && <span className="mx-4">{Math.ceil(frame.time_left)}</span>}
          <span className="mx-4">{frame.score[0]} - {frame.score[1]}</span>
        </div>
      )}
      {frame?.players.map((pl) => (
        <div key={pl.id} className="absolute top-[70px] w-56 rounded-lg bg-black/50 px-3 py-2"
          style={{ [pl.id === 1 ? "left" : "right"]: 16, borderTop: `4px solid ${COLOR[pl.id]}` }}>
          <h3 className="mb-1 font-bold">{pl.id}P <small className="font-normal">{pl.mass}kg</small></h3>
          {ROBOT_PARTS.groups.map((g) => (
            <div key={g} className="my-1 flex items-center gap-2 text-xs">
              <span className="w-8">{GROUP[g]}</span>
              <i className="block h-2.5 rounded bg-yellow-300" style={{ width: `${Math.min(100, pl.muscle[g] * 50)}%` }} />
              <b className="ml-auto font-normal">{pl.muscle[g].toFixed(2)}</b>
            </div>
          ))}
        </div>
      ))}
      {idle && (
        <button className="pointer-events-auto absolute left-1/2 top-[45%] -translate-x-1/2 -translate-y-1/2 rounded-xl bg-yellow-300 px-10 py-3 text-2xl text-black"
          onClick={onStart}>スタート</button>
      )}
      <div className={`absolute inset-x-0 top-[30%] text-center text-5xl font-extrabold drop-shadow transition-opacity ${toast ? "opacity-100" : "opacity-0"}`}>{toast}</div>
      <div className="absolute inset-x-0 bottom-3 text-center text-red-300">{status}</div>
      <div className="absolute bottom-4 left-4 whitespace-pre text-xs text-zinc-400">{help}</div>
    </div>
  );
}
