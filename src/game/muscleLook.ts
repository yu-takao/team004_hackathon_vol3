/**
 * 筋肉量（1.0 が基準）→ 見た目の段階（貧弱・そこそこ・特化）。表は assets/robot/muscle_look.json（ふっとびの計算に合わせて書き換えてよい）。
 */
import muscleLook from "../../assets/robot/muscle_look.json";

interface Step { name: string; below: number | null; weight: number }
export const MORPH = muscleLook.morph;
export const STEPS = muscleLook.steps as Step[];

/** 段階の番号（0 = 貧弱、1 = そこそこ、2 = 特化） */
export function muscleStep(v: number): number {
  const i = STEPS.findIndex((s) => s.below === null || v < s.below);
  return i < 0 ? STEPS.length - 1 : i;
}
export const stepName = (i: number) => STEPS[i].name;
