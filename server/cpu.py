"""CPU（髙尾さん）：対戦のときだけ、片方のロボットを人の代わりに動かす。

人と同じ入力（pose・action。mock/input.sample.json の形）を作って、物理へ渡すだけ。物理の側は人か CPU かを区別しない。
筋トレはしない（筋肉量は初めの 1.0 のまま）。

    uv run python -m server.main --cpu          2P を CPU にする
    uv run python -m server.main --cpu 1        1P を CPU にする

強さは下の数値で変える。人が勝てる程度にしてある。
"""
from __future__ import annotations

import math
import random

PUNCH_EVERY = (0.7, 1.5)    # 秒。パンチの間隔（この幅でばらつかせる）
PUNCH_HOLD = 0.25           # 秒。腕を伸ばしたままにする時間（物理の側がこれを合図に1発まるごと出す）
COMBO = 0.3                 # パンチのあと、すぐ逆の腕でもう1発出す確率
REACH = 2.0                 # m。相手の腰がこれより近いときだけ攻める（物理の側が踏み込んで間合いを詰める）
KICK_RATE = 0.15            # 攻めるときにパンチの代わりにキックを出す確率
KICK_COOL = 0.8             # 秒。キックのあと、次のキックを出さない時間（ゲームデザインの決まり）
DODGE_RATE = 0.3            # 相手のパンチの出かかりを見て、よける確率
DODGE_DELAY = (0.12, 0.25)  # 秒。よけるまでの反応の遅れ
DODGE_COOL = 1.0            # 秒。よけたあと、次によけない時間
START_DELAY = 1.0           # 秒。1本が始まってから攻め始めるまで

GUARD = {"shoulder_pitch": 0.3, "shoulder_roll": 0.0, "elbow": 1.6}     # 構え（キーボードで腕を下ろした姿勢と同じ）
EXTEND = {"shoulder_pitch": 1.57, "shoulder_roll": 0.0, "elbow": 0.0}   # 腕を前へまっすぐ伸ばした姿勢


def _cue(arm: dict) -> float:
    """入力の腕がパンチの出かかりか（sim/arena.py のパンチの合図と同じ式）。0〜1。"""
    pitch = float(arm.get("shoulder_pitch", GUARD["shoulder_pitch"]))
    elbow = float(arm.get("elbow", GUARD["elbow"]))
    return min(1.0, max(0.0, (pitch - 0.5) / 0.9)) * min(1.0, max(0.0, 1 - elbow / 1.6))


class Cpu:
    def __init__(self, player: int = 2, seed: int | None = None):
        self.player = player
        self.foe = 3 - player
        self.rng = random.Random(seed)
        self.reset()

    def reset(self):
        """1本の始まりに呼ぶ。"""
        self.t = 0.0
        self.next_attack = START_DELAY
        self.arm_until = {"l": 0.0, "r": 0.0}   # この時刻まで腕を伸ばしておく
        self.kick_ready = 0.0
        self.dodge_at = None                   # よける予定の時刻
        self.dodge_ready = 0.0
        self.foe_cue = {"l": 0.0, "r": 0.0}

    # ---- 相手（人）の入力を見る ----
    def observe(self, msg: dict):
        """相手の pose を見て、パンチの出かかりなら、確率でよけを予約する。"""
        if msg.get("type") != "pose":
            return
        for side in ("l", "r"):
            cue = _cue(msg.get(f"arm_{side}") or {})
            rising = cue >= 0.2 > self.foe_cue[side]
            self.foe_cue[side] = cue
            if rising and self.dodge_at is None and self.t >= self.dodge_ready and self.rng.random() < DODGE_RATE:
                self.dodge_at = self.t + self.rng.uniform(*DODGE_DELAY)

    # ---- 1コマごと ----
    def step(self, dt: float, states: list[dict]) -> list[dict]:
        """対戦の1コマ分の入力を返す。states は arena.state()。"""
        self.t += dt
        me = next((s for s in states if s["id"] == self.player), None)
        foe = next((s for s in states if s["id"] == self.foe), None)
        out: list[dict] = []
        busy = bool(me and (me.get("fallen") or me.get("out")))   # 仮の物理には fallen・out が無い。そのときは常に動ける
        foe_down = bool(foe and (foe.get("fallen") or foe.get("out")))

        # よけ
        if self.dodge_at is not None and self.t >= self.dodge_at:
            self.dodge_at = None
            self.dodge_ready = self.t + DODGE_COOL
            if not busy:
                out.append(self._action(self.rng.choice(("dodge_l", "dodge_r"))))

        # 攻め
        if self.t >= self.next_attack and not busy and not foe_down and self._dist(me, foe) < REACH:
            if self.t >= self.kick_ready and self.rng.random() < KICK_RATE:
                out.append(self._action("kick"))
                self.kick_ready = self.t + KICK_COOL
            else:
                side = self.rng.choice(("l", "r"))
                self.arm_until[side] = self.t + PUNCH_HOLD
                if self.rng.random() < COMBO:   # 逆の腕で続けてもう1発
                    other = "r" if side == "l" else "l"
                    self.arm_until[other] = self.t + PUNCH_HOLD * 2.2
            self.next_attack = self.t + self.rng.uniform(*PUNCH_EVERY)

        # 腕の姿勢は毎コマ送る（人のブラウザと同じ）。伸ばす時間を過ぎたら構えへ戻す（戻すと次のパンチを受け付ける）
        arms = {}
        for side in ("l", "r"):
            arms[side] = EXTEND if self.t < self.arm_until[side] and not busy else GUARD
        # 逆の腕の2発目は、1発目を戻してから伸ばす（同時に伸ばすと、物理の側で2発が重なるため）
        for side, other in (("l", "r"), ("r", "l")):
            if arms[side] is EXTEND and arms[other] is EXTEND and self.arm_until[side] > self.arm_until[other]:
                arms[side] = GUARD
        out.append({"type": "pose", "player": self.player, "t": round(self.t, 3),
                    "arm_l": dict(arms["l"]), "arm_r": dict(arms["r"]), "lean": 0.0})
        return out

    def _action(self, name: str) -> dict:
        return {"type": "action", "player": self.player, "action": name}

    @staticmethod
    def _dist(me: dict | None, foe: dict | None) -> float:
        try:
            a, b = me["parts"]["pelvis"]["pos"], foe["parts"]["pelvis"]["pos"]
        except (TypeError, KeyError):
            return 0.0
        return math.hypot(a[0] - b[0], a[1] - b[1])
