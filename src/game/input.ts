/**
 * ユーザーの入力（髙尾さん）。本体は web/input/（MediaPipe・筋トレの回数・キーボード。試験台 /input/dev.html と共有）。
 * ここは React の画面からつなぐだけ。カメラは URL に ?cam、2P の画面は ?cam&player=2。
 */
import { startInput as startWebInput } from "../../web/input/input.js";
import type { InputMsg } from "./types";

export function startInput(
  send: (msg: InputMsg) => void,
  ui: {
    camEl: HTMLElement; setStatus(text: string): void; setHelp(text: string): void;
    onPose?(person: unknown, counter: unknown): void; onMiss?(exercise: string): void;
  },
): void {
  startWebInput((msg) => send(msg as InputMsg), {
    setHelp: ui.setHelp,
    setStatus: ui.setStatus,
    camEl: () => ui.camEl,
    onPose: ui.onPose,
    onMiss: ui.onMiss,
  });
}
