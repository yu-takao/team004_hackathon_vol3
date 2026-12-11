"""強化学習の CPU の「目」と「手」（髙尾さん）。学習の環境（env.py）とゲームの CPU（server/rl_cpu.py）で同じものを使う。

目（Observer）：arena.state() と相手の入力から、学習の入力にする数の並び（OBS_SIZE 個）を作る。
手（Actuator）：0.2 秒ごとに選んだ技（ACTIONS）を、人と同じ入力（pose・action）に変えて物理へ渡す。
技そのもの（パンチの出し方・踏み込み・キック・よけ）は佐藤さんの物理（sim/arena.py）がやる。CPU が学ぶのは「いつ何を出すか」。
"""
from __future__ import annotations

import math

import numpy as np

DECIDE = 0.2   # 秒。この間隔で技を選ぶ
ACTIONS = ["wait", "punch_l", "punch_r", "kick", "dodge_l", "dodge_r"]
OBS_SIZE = 20
BASE_MASS = 58.5            # kg。筋肉量 1.0 のときの体重（sim/robot.xml）
FIGHT = 60.0                # 秒。1本の長さ（server/rules.py の FIGHT）

PUNCH_HOLD = 0.25           # 秒。腕を伸ばしたままにする時間（物理はこれを合図に1発まるごと出す）
KICK_COOL = 0.8             # 秒。キックのあと次を出せるまで（ゲームデザインの決まり）
DODGE_COOL = 0.8            # 秒。よけのあと次を出せるまで（web/input/input.js の COOL と同じ）
GUARD = {"shoulder_pitch": 0.3, "shoulder_roll": 0.0, "elbow": 1.6}     # 構え
EXTEND = {"shoulder_pitch": 1.57, "shoulder_roll": 0.0, "elbow": 0.0}   # 前へまっすぐ伸ばした腕


def arm_cue(arm: dict) -> float:
    """入力の腕がパンチの出かかりか（sim/arena.py のパンチの合図と同じ式）。0〜1。"""
    pitch = float(arm.get("shoulder_pitch", GUARD["shoulder_pitch"]))
    elbow = float(arm.get("elbow", GUARD["elbow"]))
    return min(1.0, max(0.0, (pitch - 0.5) / 0.9)) * min(1.0, max(0.0, 1 - elbow / 1.6))


class Actuator:
    """選んだ技を、人と同じ入力に変える。"""

    def __init__(self, player: int):
        self.player = player
        self.reset()

    def reset(self):
        self.t = 0.0
        self.arm_until = {"l": 0.0, "r": 0.0}
        self.kick_ready = 0.0
        self.dodge_ready = 0.0

    def act(self, action: int, busy: bool) -> list[dict]:
        """技を出す（出せないときは何もしない）。返すのは action の入力。腕の姿勢は tick が毎コマ送る。"""
        name = ACTIONS[int(action)]
        if busy:
            return []
        if name in ("punch_l", "punch_r"):
            side = name[-1]
            if self.t >= self.arm_until[side] + 0.05:   # 前のパンチの腕を構えへ戻してから
                self.arm_until[side] = self.t + PUNCH_HOLD
        elif name == "kick" and self.t >= self.kick_ready:
            self.kick_ready = self.t + KICK_COOL
            return [{"type": "action", "player": self.player, "action": "kick"}]
        elif name in ("dodge_l", "dodge_r") and self.t >= self.dodge_ready:
            self.dodge_ready = self.t + DODGE_COOL
            return [{"type": "action", "player": self.player, "action": name}]
        return []

    def tick(self, dt: float, busy: bool) -> dict:
        """1コマ進め、腕の姿勢（pose）を返す。人のブラウザと同じく毎コマ送る。"""
        self.t += dt
        arms = {s: (EXTEND if self.t < self.arm_until[s] and not busy else GUARD) for s in ("l", "r")}
        if arms["l"] is EXTEND and arms["r"] is EXTEND:   # 両腕を同時に伸ばすと物理で2発が重なるので、後の方を待たせる
            later = "l" if self.arm_until["l"] > self.arm_until["r"] else "r"
            arms[later] = GUARD
        return {"type": "pose", "player": self.player, "t": round(self.t, 3),
                "arm_l": dict(arms["l"]), "arm_r": dict(arms["r"]), "lean": 0.0}

    def cooldowns(self) -> tuple[float, float, float, float]:
        """左右の腕が伸びているか、キック・よけを出せるまでの残り（0〜1）。"""
        return (float(self.t < self.arm_until["l"]), float(self.t < self.arm_until["r"]),
                max(0.0, self.kick_ready - self.t) / KICK_COOL, max(0.0, self.dodge_ready - self.t) / DODGE_COOL)


class Observer:
    """学習の入力を作る。相手の入力（pose）を見て、パンチの出かかりも覚えておく。"""

    def __init__(self, player: int, radius: float):
        self.player, self.foe, self.radius = player, 3 - player, radius
        self.reset()

    def reset(self):
        self.foe_cue = [0.0, 0.0]
        self.prev = None

    def see_input(self, msg: dict):
        if msg.get("type") == "pose" and int(msg.get("player", 0)) == self.foe:
            self.foe_cue = [arm_cue(msg.get("arm_l") or {}), arm_cue(msg.get("arm_r") or {})]

    def obs(self, states: list[dict], act: Actuator, time_left: float) -> np.ndarray:
        me = next(s for s in states if s["id"] == self.player)
        foe = next(s for s in states if s["id"] == self.foe)
        a = np.array(me["parts"]["pelvis"]["pos"][:2]); b = np.array(foe["parts"]["pelvis"]["pos"][:2])
        az, bz = me["parts"]["pelvis"]["pos"][2], foe["parts"]["pelvis"]["pos"][2]
        rel = b - a
        dist = float(np.linalg.norm(rel)) or 1e-6
        u = rel / dist
        ra, rb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
        # 自分の背中側が縁か（自分の位置の向きと、相手→自分の向きがそろうほど、押されると落ちる）
        back = float(np.dot(a / (ra or 1e-6), -u)) if ra > 0.05 else 0.0
        # 相手の背中側が縁か（相手を外へ押せる向きか）
        push = float(np.dot(b / (rb or 1e-6), u)) if rb > 0.05 else 0.0
        if self.prev is None:
            self.prev = (dist, ra, rb)
        dd, dra, drb = dist - self.prev[0], ra - self.prev[1], rb - self.prev[2]
        self.prev = (dist, ra, rb)
        cd = act.cooldowns()
        o = [
            min(dist, 6.0) / 6.0, ra / self.radius, rb / self.radius, back, push,
            float(me.get("fallen", False)), float(foe.get("fallen", False)),
            min(max(az, 0.0), 1.5) / 1.5, min(max(bz, 0.0), 1.5) / 1.5,
            self.foe_cue[0], self.foe_cue[1],
            *cd,
            me.get("mass", BASE_MASS) / BASE_MASS - 1.0, foe.get("mass", BASE_MASS) / BASE_MASS - 1.0,
            max(0.0, time_left) / FIGHT,
            float(np.clip(dd / 0.5, -1, 1)), float(np.clip((drb - dra) / 0.5, -1, 1)),
        ]
        return np.array(o, dtype=np.float32)


def busy_of(states: list[dict], player: int) -> bool:
    me = next((s for s in states if s["id"] == player), None)
    return bool(me and (me.get("fallen") or me.get("out")))
