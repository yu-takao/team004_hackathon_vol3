/**
 * 対戦の画面：3D の空間（scene.ts）・入力（input.ts）・サーバーとのつなぎ（connection.ts）・表示（Hud.tsx）を組み合わせる。
 */
import { useEffect, useRef, useState } from "react";
import { connect, type Connection } from "./connection";
import { Hud, eventText } from "./Hud";
import { startInput } from "./input";
import { createScene } from "./scene";
import { ROBOT_PARTS, type Frame } from "./types";

export function GameView() {
  const stageRef = useRef<HTMLDivElement>(null);
  const camRef = useRef<HTMLDivElement>(null);
  const connRef = useRef<Connection | null>(null);
  const [frame, setFrame] = useState<Frame | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [help, setHelp] = useState("");

  useEffect(() => {
    const scene = createScene(stageRef.current!, ROBOT_PARTS);
    let toastTimer: ReturnType<typeof setTimeout> | undefined;
    let last = 0;
    const conn = connect({
      onFrame(f) {
        scene.update(f);
        const now = performance.now();
        if (now - last > 100) { setFrame(f); last = now; } // 表示の更新は1秒に10回まで
      },
      onEvent(e) {
        scene.onEvent(e);
        const text = eventText(e);
        if (text) {
          setToast(text);
          clearTimeout(toastTimer);
          toastTimer = setTimeout(() => setToast(null), 1200);
        }
      },
      onStatus: setStatus,
    });
    connRef.current = conn;
    startInput(conn.send, { camEl: camRef.current!, setStatus, setHelp }); // キーボードとカメラは画面を閉じるまで動かしたまま
    return () => {
      conn.close();
      scene.dispose();
      clearTimeout(toastTimer);
    };
  }, []);

  return (
    <div className="fixed inset-0 bg-[#1b1d24]">
      <div ref={stageRef} className="absolute inset-0" />
      <Hud frame={frame} toast={toast} status={status} help={help} onStart={() => connRef.current?.send({ type: "start" })} />
      <div ref={camRef} className="pointer-events-none fixed bottom-4 right-4 w-60 overflow-hidden rounded-md" />
    </div>
  );
}
