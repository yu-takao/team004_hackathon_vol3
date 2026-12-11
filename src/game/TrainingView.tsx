/**
 * 筋トレタイムの画面（矢島さん）。髙尾さんの部品（web/input/training.js：タイマー・種目のカード・回数・筋肉のバー・骨格の線）を
 * そのまま差し込み、右下に自分のアバター（筋肉量で太る）と部位ごとの段階（貧弱・そこそこ・特化）、左下に相手の体を足す。
 * 筋トレタイムのときだけ画面いっぱいに出す。
 */
import { useEffect, useRef, useState } from "react";
import { createTrainingView, type TrainingView as TrainingApi } from "../../web/input/training.js";
import "../../web/input/training.css";
import { AvatarPreview } from "./AvatarPreview";
import { muscleStep, stepName } from "./muscleLook";
import type { Exercise, Frame, Group, PlayerId, PlayerState } from "./types";

/** カメラの入力（input.js）から筋トレの画面へ渡す口。GameView が input.js とこの画面の間に置く */
export interface TrainingBus {
  onPose?(person: unknown, counter: unknown): void;
  onMiss?(exercise: string): void;
}

const GROUPS: Group[] = ["arm_l", "arm_r", "leg_l", "leg_r"];
const GROUP_LABEL: Record<Group, string> = { arm_l: "左腕", arm_r: "右腕", leg_l: "左脚", leg_r: "右脚" };
const PAIRS: [string, Group[]][] = [["腕", ["arm_l", "arm_r"]], ["脚", ["leg_l", "leg_r"]]];
const STEP_COLOR = ["#9aa0ad", "#ffd23f", "#ff5a36"];
const AVATAR_NAME: Record<PlayerId, string> = { 1: "アヒル", 2: "ニワトリ" }; // Hud.tsx の NAME と同じ
const P_COLOR: Record<PlayerId, string> = { 1: "#2f9bff", 2: "#ff3b3b" }; // Hud.tsx の COLOR と同じ

function Steps({ muscle, small }: { muscle?: Record<Group, number>; small?: boolean }) {
  return (
    <div className={`grid grid-cols-2 gap-1.5 ${small ? "text-[1.6vh]" : "text-[2vh]"}`}>
      {GROUPS.map((g) => {
        const s = muscleStep(muscle?.[g] ?? 1);
        return (
          <div key={g} className="flex items-center justify-between rounded-md bg-white/10 px-2 py-0.5">
            <span>{GROUP_LABEL[g]}</span>
            <b style={{ color: STEP_COLOR[s] }}>{stepName(s)}</b>
          </div>
        );
      })}
    </div>
  );
}

export function TrainingView({ frame, player, camEl, register }: {
  frame: Frame | null;
  player: PlayerId;
  camEl: HTMLElement | null;
  /** カメラの入力の受け口を GameView に渡す（null で外す） */
  register(bus: TrainingBus | null): void;
}) {
  const boxRef = useRef<HTMLDivElement>(null);
  const [view, setView] = useState<TrainingApi | null>(null);
  const prev = useRef<{ phase?: string; reps?: Record<Exercise, number>; steps?: Record<Group, number>; duration: number; video: HTMLVideoElement | null }>({ duration: 60, video: null });

  const training = frame?.phase === "training";
  const me = frame?.players.find((p) => p.id === player);
  const rival: PlayerState | undefined = frame?.players.find((p) => p.id !== player);
  const rivalId: PlayerId = player === 1 ? 2 : 1;

  // 髙尾さんの部品を作る
  useEffect(() => {
    const v = createTrainingView(boxRef.current!, { player });
    setView(v);
    return () => { v.destroy(); setView(null); };
  }, [player]);

  // カメラの1コマ（骨格の線・ヒント）と「浅い」を、筋トレタイムの間だけ受ける
  useEffect(() => {
    if (!view) return;
    register({
      onPose: (person, counter) => { if (prev.current.phase === "training") view.pose(person, counter); },
      onMiss: (ex) => { if (prev.current.phase === "training") view.miss(ex); },
    });
    return () => register(null);
  }, [view, register]);

  // カメラの映像は、筋トレタイムの間だけ大きく背景に出し、終わったら小窓（camEl）に戻す
  useEffect(() => {
    if (!view || !camEl) return;
    const p = prev.current;
    if (training && !p.video) {
      const v = camEl.querySelector("video");
      if (v) { p.video = v; view.setVideo(v); }
    } else if (!training && p.video) {
      const v = p.video;
      p.video = null;
      v.classList.remove("trn-video");
      camEl.appendChild(v);
      view.setVideo(null);
    }
  });

  // サーバーの1コマから：残り時間・回数・筋肉量、回数が増えた・段階が上がったときの演出
  useEffect(() => {
    if (!view || !frame) return;
    const p = prev.current;
    if (frame.phase !== p.phase) {
      if (frame.phase === "training") {
        p.duration = Math.max(1, Math.round(frame.time_left)); // 始まりの知らせは Hud のカットイン（筋トレタイム！）
      } else if (p.phase === "training") {
        view.message("おわり！", 1200);
      }
      p.phase = frame.phase;
      p.reps = me && { ...me.reps };
      p.steps = undefined;
    }
    view.state({ phase: frame.phase, time_left: frame.time_left, duration: p.duration, round: frame.round, counts: me?.reps, muscle: me?.muscle });
    if (!training || !me) return;

    for (const ex of Object.keys(me.reps) as Exercise[]) {
      if (p.reps && me.reps[ex] > (p.reps[ex] ?? 0)) view.rep(ex);
    }
    p.reps = { ...me.reps };

    const steps = Object.fromEntries(GROUPS.map((g) => [g, muscleStep(me.muscle[g])])) as Record<Group, number>;
    if (p.steps) {
      const ups = GROUPS.filter((g) => steps[g] > p.steps![g]);
      if (ups.length) {
        const pair = PAIRS.find(([, gs]) => gs.every((g) => ups.includes(g)));
        const label = pair && ups.length === 2 ? pair[0] : ups.map((g) => GROUP_LABEL[g]).join("・");
        view.message(`${label} ${stepName(steps[ups[0]])}に！`, 1600);
      }
    }
    p.steps = steps;
  }, [view, frame, me, training]);

  return (
    <div className={`fixed inset-0 transition-opacity duration-300 ${training ? "opacity-100" : "pointer-events-none opacity-0"}`}>
      {/* training.css の .trn が position: relative にするので、位置はここで直に決める */}
      <div ref={boxRef} style={{ position: "absolute", inset: 0 }} />

      {/* 右下：自分の体（髙尾さんの「筋肉」の欄の下の空き） */}
      <div className="pointer-events-none absolute bottom-[3vh] right-[2.5vw] flex h-[46vh] w-[23vw] flex-col rounded-2xl bg-black/55 p-3 text-white backdrop-blur"
        style={{ borderTop: `4px solid ${P_COLOR[player]}` }}>
        <div className="text-center text-[2.4vh] font-bold">あなたの{AVATAR_NAME[player]}</div>
        {training && <AvatarPreview player={player} muscle={me?.muscle} className="min-h-0 flex-1" />}
        <Steps muscle={me?.muscle} />
      </div>

      {/* 左下：相手の体（種目のカードの下の空き）。2人プレイのとき、相手がどれだけ鍛えたかが見える */}
      {rival && (
        <div className="pointer-events-none absolute bottom-[9vh] left-[2.5vw] flex h-[24vh] w-[27vw] gap-2 rounded-2xl bg-black/55 p-2.5 text-white backdrop-blur"
          style={{ borderTop: `4px solid ${P_COLOR[rivalId]}` }}>
          {training && <AvatarPreview player={rivalId} muscle={rival.muscle} className="h-full w-[38%]" />}
          <div className="flex min-w-0 flex-1 flex-col gap-1.5">
            <div className="text-[2.1vh] font-bold">相手（{rivalId}P {AVATAR_NAME[rivalId]}）</div>
            <div className="flex flex-wrap gap-x-3 text-[1.8vh] opacity-85">
              <span className="whitespace-nowrap">腕立て伏せ <b className="text-[2.4vh]">{rival.reps.pushup ?? 0}</b> 回</span>
              <span className="whitespace-nowrap">スクワット <b className="text-[2.4vh]">{rival.reps.squat ?? 0}</b> 回</span>
            </div>
            <Steps muscle={rival.muscle} small />
          </div>
        </div>
      )}
    </div>
  );
}
