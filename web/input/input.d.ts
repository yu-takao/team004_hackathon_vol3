// React（src/game/input.ts）から input.js を読むための型。中身は input.js のとおり。
export interface InputUI {
  setHelp(text: string): void;
  setStatus(text: string): void;
  camEl(): HTMLElement;
  /** カメラの映像ができたとき */
  onVideo?(video: HTMLVideoElement): void;
  /** カメラの1コマごと。person は pose.js の personOf（映っていなければ null）、counter は reps.js の RepCounter */
  onPose?(person: unknown, counter: unknown): void;
  /** 浅くてノーカウントだったとき */
  onMiss?(exercise: string): void;
}
export function startInput(send: (msg: object) => void, ui: InputUI): void;
