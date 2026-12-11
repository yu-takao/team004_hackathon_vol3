/**
 * 対戦の画面：3D の空間（scene.ts）・入力（input.ts）・サーバーとのつなぎ（connection.ts）・表示と演出（Hud.tsx）を組み合わせる。
 */
import { useEffect, useRef, useState } from "react";
import { connect, type Connection } from "./connection";
import { Hud, type HudHandle } from "./Hud";
import { startInput } from "./input";
import { createScene } from "./scene";
import { ROBOT_PARTS, type Frame } from "./types";

export function GameView() {
  const rootRef = useRef<HTMLDivElement>(null);
  const stageRef = useRef<HTMLDivElement>(null);
  const camRef = useRef<HTMLDivElement>(null);
  const connRef = useRef<Connection | null>(null);
  const hudRef = useRef<HudHandle>(null);
  const [frame, setFrame] = useState<Frame | null>(null);
  const [status, setStatus] = useState("");
  const [help, setHelp] = useState("");

  useEffect(() => {
    const scene = createScene(stageRef.current!, ROBOT_PARTS);
    let last = 0;
    const conn = connect({
      onFrame(f) {
        scene.update(f);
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
    startInput(conn.send, { camEl: camRef.current!, setStatus, setHelp }); // キーボードとカメラは画面を閉じるまで動かしたまま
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
      <Hud ref={hudRef} frame={frame} status={status} help={help} onShake={shake}
        onStart={() => connRef.current?.send({ type: "start" })} />
      <div ref={camRef} className="pointer-events-none fixed bottom-4 right-4 w-60 overflow-hidden rounded-xl empty:hidden border-4 border-black shadow-[5px_5px_0_#111]" />
    </div>
  );
}
