// React（src/game/TrainingView.tsx）から training.js を読むための型。中身は training.js のとおり。
export interface TrainingState {
  phase: string;
  time_left: number;
  duration: number;
  round: number;
  counts?: Record<string, number>;
  muscle?: Record<string, number>;
}
export interface TrainingView {
  setVideo(video: HTMLVideoElement | null): void;
  pose(person: unknown, counter: unknown): void;
  rep(name: string): void;
  miss(name: string): void;
  state(s: TrainingState): void;
  message(text: string, ms?: number): void;
  destroy(): void;
}
export function createTrainingView(el: HTMLElement, opts?: { player?: number }): TrainingView;
