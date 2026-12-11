"""CPU の戦い方を強化学習（PPO）で学ぶ（髙尾さん）。

    uv sync --extra rl
    uv run python -m server.rl.train --steps 600000 --envs 14
    uv run python -m server.rl.train --fake --steps 20000 --envs 2     動くかだけ確かめる（仮の物理）

途中の記録とモデルは server/rl/out/（Git に入れない）。学び終えたら、ゲームで使う重み（numpy、PyTorch なしで動く）を
server/skills/cpu_rl.npz に書き出す。試合ごとの結果は server/rl/out/episodes.csv（勝ち 1・負け -1・時間切れ ±0.5）。
"""
from __future__ import annotations

import argparse
import csv
import time
from pathlib import Path

import numpy as np
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback, CheckpointCallback
from stable_baselines3.common.vec_env import SubprocVecEnv, DummyVecEnv

from server.rl.env import FightEnv

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
SKILL = HERE.parent / "skills" / "cpu_rl.npz"


def make_env(i: int, fake: bool):
    return lambda: FightEnv(seed=1000 + i, fake=fake)


class EpisodeLog(BaseCallback):
    """試合ごとの結果とほうびを CSV に書き、100 試合ごとに勝率を出す。"""

    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        self.ret = None
        self.rows = []
        self.t0 = time.time()

    def _on_training_start(self):
        self.ret = np.zeros(self.training_env.num_envs)
        self.f = open(self.path, "w", newline="", encoding="utf-8")
        self.w = csv.writer(self.f)
        self.w.writerow(["steps", "seconds", "result", "return"])

    def _on_step(self):
        self.ret += self.locals["rewards"]
        for i, (d, info) in enumerate(zip(self.locals["dones"], self.locals["infos"])):
            if d:
                r = info.get("result", 0)
                self.w.writerow([self.num_timesteps, round(time.time() - self.t0), r, round(float(self.ret[i]), 3)])
                self.rows.append(r)
                self.ret[i] = 0
                if len(self.rows) % 100 == 0:
                    last = self.rows[-100:]
                    win = sum(1 for x in last if x > 0) / len(last)
                    out = sum(1 for x in last if x == 1) / len(last)
                    print(f"[{self.num_timesteps:>8} 手 / {time.time() - self.t0:6.0f} 秒] 直近100試合 勝率 {win:.0%}（場外で勝ち {out:.0%}）", flush=True)
                    self.f.flush()
        return True

    def _on_training_end(self):
        self.f.close()


def export_npz(model: PPO, path: Path):
    """方策の網（MlpPolicy の policy_net と action_net）を numpy の重みにする。server/rl_cpu.py が読む。"""
    pol = model.policy
    layers = [m for m in pol.mlp_extractor.policy_net if hasattr(m, "weight")] + [pol.action_net]
    arrays = {}
    for i, m in enumerate(layers):
        arrays[f"w{i}"] = m.weight.detach().cpu().numpy()
        arrays[f"b{i}"] = m.bias.detach().cpu().numpy()
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, n=len(layers), **arrays)
    print("ゲームで使う重みを書き出した:", path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=600_000)
    ap.add_argument("--envs", type=int, default=14)
    ap.add_argument("--fake", action="store_true", help="仮の物理で（動くかの確認用）")
    ap.add_argument("--resume", type=str, default=None, help="続きから学ぶモデル（.zip）")
    a = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    fns = [make_env(i, a.fake) for i in range(a.envs)]
    venv = SubprocVecEnv(fns) if a.envs > 1 else DummyVecEnv(fns)
    if a.resume:
        model = PPO.load(a.resume, env=venv)
    else:
        model = PPO("MlpPolicy", venv, n_steps=256, batch_size=512, n_epochs=5, learning_rate=3e-4,
                    gamma=0.99, gae_lambda=0.95, ent_coef=0.01, verbose=0, seed=0)
    cbs = [EpisodeLog(OUT / "episodes.csv"),
           CheckpointCallback(save_freq=max(1, 50_000 // a.envs), save_path=str(OUT / "ckpt"), name_prefix="cpu")]
    try:
        model.learn(total_timesteps=a.steps, callback=cbs)
    finally:
        model.save(OUT / "cpu_last")
        export_npz(model, SKILL if not a.fake else OUT / "cpu_rl_fake.npz")
        venv.close()


if __name__ == "__main__":
    main()
