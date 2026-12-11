// React（src/game/input.ts）から input.js を読むための型。中身は input.js のとおり。
export interface InputUI {
  setHelp(text: string): void;
  setStatus(text: string): void;
  camEl(): HTMLElement;
}
export function startInput(send: (msg: object) => void, ui: InputUI): void;
