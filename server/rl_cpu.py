"""強化学習で戦い方を学んだ CPU（髙尾さん）。server/cpu.py の Cpu と同じ関数（reset・observe・step）を持つ。

    uv run python -m server.main --cpu --rl       2P を、学んだ CPU にする

学び方は server/rl/（train.py で学び、重みを server/skills/cpu_rl.npz に書き出す）。
ゲームでは PyTorch を使わず、numpy で方策の網を計算する（3人とも uv sync だけで動く）。
0.2 秒ごとに、いちばん良いと学んだ技を選ぶ。技そのものは佐藤さんの物理（sim/arena.py）が出す。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from server.rl.brain import ACTIONS, DECIDE, FIGHT, Actuator, Observer, busy_of

SKILL = Path(__file__).resolve().parent / "skills" / "cpu_rl.npz"


class Policy:
    """MlpPolicy の方策の網（tanh の隠れ層 → 技ごとの点数）。"""

    def __init__(self, path: Path = SKILL):
        z = np.load(path)
        self.layers = [(z[f"w{i}"], z[f"b{i}"]) for i in range(int(z["n"]))]

    def __call__(self, obs: np.ndarray) -> int:
        x = obs.astype(np.float32)
        for i, (w, b) in enumerate(self.layers):
            x = w @ x + b
            if i < len(self.layers) - 1:
                x = np.tanh(x)
        return int(np.argmax(x))


class RlCpu:
    def __init__(self, player: int = 2, radius: float = 6.15, path: Path = SKILL):
        self.player = player
        self.policy = Policy(path)
        self.act = Actuator(player)
        self.eye = Observer(player, radius)
        self.reset()

    def reset(self):
        """1本の始まりに呼ぶ。"""
        self.t = 0.0
        self.next_decide = 0.0
        self.act.reset()
        self.eye.reset()
        self.last = "wait"

    def observe(self, msg: dict):
        """相手（人）の入力を見る（パンチの出かかりを覚える）。"""
        self.eye.see_input({**msg, "player": 3 - self.player} if "player" not in msg else msg)

    def step(self, dt: float, states: list[dict]) -> list[dict]:
        out: list[dict] = []
        busy = busy_of(states, self.player)
        if self.t >= self.next_decide:
            self.next_decide += DECIDE
            a = self.policy(self.eye.obs(states, self.act, FIGHT - self.t))
            self.last = ACTIONS[a]
            out += self.act.act(a, busy)
        out.append(self.act.tick(dt, busy))
        self.t += dt
        return out
