/**
 * 3人のつなぎ目の型（mock/*.json と同じ形）。変えたら mock/ の見本も直し、チームのチャットで知らせる。
 */
import robotParts from "../../mock/robot_parts.json";

export type PlayerId = 1 | 2;

/** この画面の人。2P の画面は URL に ?player=2 */
export const ME: PlayerId = new URLSearchParams(location.search).get("player") === "2" ? 2 : 1;
export type Group = "arm_l" | "arm_r" | "leg_l" | "leg_r"; // 腰・胴・頭は筋肉量を持たない（group が null）
export type Exercise = "pushup" | "squat"; // 腕立て伏せ → 腕、スクワット → 脚（12/11 髙尾さん）
export type Phase = "lobby" | "training" | "fight" | "round_end" | "result";

export interface PartSpec {
  group: Group | null;
  size: [number, number, number];
  rest: [number, number, number];
  mass: number;
}
export interface RobotParts {
  parts: Record<string, PartSpec>;
  groups: Group[];
  exercises: Record<Exercise, Group[]>;
}
export const ROBOT_PARTS = robotParts as unknown as RobotParts;

/** ブラウザ → サーバー（mock/input.sample.json） */
export interface ArmAngles { shoulder_pitch: number; shoulder_roll: number; elbow: number }
export type InputMsg =
  | { type: "pose"; player: PlayerId; t: number; arm_l: ArmAngles; arm_r: ArmAngles; lean: number }
  | { type: "action"; player: PlayerId; action: "kick" | "dodge_l" | "dodge_r" }
  | { type: "rep"; player: PlayerId; exercise: Exercise; count: number }
  | { type: "start" }
  | { type: "reset" } // いつでも最初から（待ちの画面に戻す）
  | { type: "join"; player: PlayerId };

/** サーバー → ブラウザの1コマ（mock/frame.sample.json） */
export interface PartPose { pos: [number, number, number]; quat: [number, number, number, number] }
export interface PlayerState {
  id: PlayerId;
  muscle: Record<Group, number>;
  mass: number;
  reps: Record<Exercise, number>;
  off: string[];
  parts: Record<string, PartPose>;
  /** 最後に受けた腕の角度と技（人でも CPU でも）。action_age は技を出してからの秒数。画面の骨格の表示に使う */
  input?: { arm_l?: ArmAngles; arm_r?: ArmAngles; lean?: number; action?: string; action_age?: number };
}
export interface Frame {
  type: "frame";
  t: number;
  phase: Phase;
  round: number;
  time_left: number;
  score: [number, number];
  arena: { radius: number };
  /** 1P・2P の画面がつながっているか */
  clients?: { "1": boolean; "2": boolean };
  /** 通しの見本（サーバーの --demo）。対戦は CPU が代わりに戦い、カメラの小窓の代わりに骨格を出す */
  demo?: boolean;
  players: PlayerState[];
}

/** サーバー → ブラウザの出来事（mock/event.sample.json） */
export type GameEvent = { type: "event" } & (
  | { kind: "phase"; phase: Phase; duration: number; round: number }
  | { kind: "hit"; attacker: PlayerId; target: PlayerId; part: string; power: number; pos: [number, number, number] }
  | { kind: "muscle"; player: PlayerId; group: Group; value: number }
  | { kind: "part_off"; player: PlayerId; part: string }
  | { kind: "ring_out"; player: PlayerId }
  | { kind: "round_end"; round: number; winner: PlayerId; reason: "ring_out" | "time_up"; score: [number, number] }
  | { kind: "result"; winner: PlayerId; score: [number, number] }
);
