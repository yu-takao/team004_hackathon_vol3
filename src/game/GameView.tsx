/**
 * 対戦の画面：3D の空間（scene.ts）・入力（input.ts）・サーバーとのつなぎ（connection.ts）・表示と演出（Hud.tsx）を組み合わせる。
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { connect, type Connection } from "./connection";
import { Hud, type HudHandle } from "./Hud";
import { ClientsBadge } from "./screens";
import { startInput } from "./input";
import { createScene } from "./scene";
import { createOperatorView } from "./operator";
import { TrainingView, type TrainingBus } from "./TrainingView";
import type { Frame, PlayerId } from "./types";

/** この画面の人（2P の画面は URL に ?player=2。input.js の screenPlayer と同じ） */
const PLAYER: PlayerId = new URLSearchParams(location.search).get("player") === "2" ? 2 : 1;

export function GameView() {
  const rootRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const camRef = useRef<HTMLDivElement>(null);
  const connRef = useRef<Connection | null>(null);
  const hudRef = useRef<HudHandle>(null);
  const trainingBus = useRef<TrainingBus>({});
  const registerTraining = useCallback((bus: TrainingBus | null) => { trainingBus.current = bus ?? {}; }, []);
  const [frame, setFrame] = useState<Frame | null>(null);
  const [status, setStatus] = useState("");
  const [help, setHelp] = useState("");
  const [camEl, setCamEl] = useState<HTMLDivElement | null>(null);
  const camRefCb = useCallback((el: HTMLDivElement | null) => { camRef.current = el; setCamEl(el); }, []);
  const operatorRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const scene = createScene(stageRef.current!);
    const operator = createOperatorView(operatorRef.current!, PLAYER);
    let last = 0;
    const conn = connect({
      onFrame(f) {
        scene.update(f);
        if (f.demo && (f.phase === "fight" || f.phase === "round_end")) operator.update(f);
        const now = performance.now();
        if (now - last > 100) { setFrame(f); last = now; } // 表示の更新は1秒に10回まで
      },
      onEvent(e) {
        scene.onEvent(e);
        hudRef.current?.onEvent(e);
      },
      onStatus: setStatus,
    });
    connRef.current = conn;
    startInput(conn.send, {
      camEl: camRef.current!, setStatus, setHelp,
      onPose: (person, counter) => trainingBus.current.onPose?.(person, counter),
      onMiss: (ex) => trainingBus.current.onMiss?.(ex),
    }); // キーボードとカメラは画面を閉じるまで動かしたまま
    return () => {
      conn.close();
      scene.dispose();
    };
  }, []);

  /** 画面ごと揺らす（0〜1）。3D の中のカメラの揺れとは別に、枠ごと揺らす */
  function shake(level: number) {
    const el = rootRef.current;
    if (!el || level <= 0) return;
    const a = 6 + 18 * level;
    const r = () => (Math.random() - 0.5) * 2 * a;
    el.animate(
      [0, 1, 2, 3, 4, 5].map((i) => ({ transform: i === 5 ? "translate(0,0)" : `translate(${r() * (1 - i / 5)}px, ${r() * (1 - i / 5)}px) rotate(${(r() / a) * level * 1.2}deg)` })),
      { duration: 220 + 200 * level, easing: "ease-out" },
    );
  }

  return (
    <div className="fixed inset-0 overflow-hidden bg-[#1b1d24]">
      <div ref={rootRef} className="absolute inset-0">
        <div ref={stageRef} className="absolute inset-0" />
      </div>
      <TrainingView frame={frame} player={PLAYER} camEl={camEl} register={registerTraining} />
      <Hud ref={hudRef} frame={frame} status={status} help={help} onShake={shake}
        onStart={() => connRef.current?.send({ type: "start" })}
        onReset={() => connRef.current?.send({ type: "reset" })} />
      {(!frame || frame.phase === "lobby") && <ClientsBadge frame={frame} />}
      <div ref={camRefCb} className="pointer-events-none fixed bottom-4 right-4 w-60 overflow-hidden rounded-xl empty:hidden border-4 border-black shadow-[5px_5px_0_#111]" />
      {/* 通しの見本（--demo）の対戦中は、カメラの小窓の代わりに、操作している人の骨格を出す（operator.ts） */}
      <canvas ref={operatorRef} width={272} height={204}
        className="pointer-events-none fixed bottom-4 right-4 rounded-xl border-4 border-black shadow-[5px_5px_0_#111]"
        style={{ width: 272, height: 204, display: frame?.demo && (frame.phase === "fight" || frame.phase === "round_end") ? "block" : "none" }} />
    </div>
  );
}
