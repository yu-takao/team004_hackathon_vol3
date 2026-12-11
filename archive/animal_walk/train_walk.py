"""土台の学習：ランダムな体型で歩くAIを作り、何分で歩けるかを測る。

使い方: python train_walk.py <分> <出力フォルダ>
"""
import csv
import os
import sys
import time

import numpy as np
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.vec_env import SubprocVecEnv, VecMonitor

from walk_env import WalkEnv

MINUTES = float(sys.argv[1]) if len(sys.argv) > 1 else 10
OUT = sys.argv[2] if len(sys.argv) > 2 else "out/walk"
N_ENV = 12


def evaluate(model, n=6):
    """ランダムな体型6匹で20秒歩かせ、目標へ近づいた速さ（m/s）と横転の数を返す。"""
    speeds, flips = [], 0
    for k in range(n):
        env = WalkEnv(seed=1000 + k)
        obs, _ = env.reset()
        gained = 0.0
        for _ in range(400):
            a, _ = model.predict(obs, deterministic=True)
            d0 = env.dist
            obs, r, term, trunc, _ = env.step(a)
            gained += max(d0 - env.dist, -1.0) if env.dist < d0 + 1 else 0.0
            if term:
                flips += 1
                break
        speeds.append(gained / 20.0)
    return float(np.mean(speeds)), flips


class Clock(BaseCallback):
    def __init__(self):
        super().__init__()
        self.t0 = time.time()
        self.next = 0.0
        os.makedirs(OUT, exist_ok=True)
        self.f = open(os.path.join(OUT, "log.csv"), "w", newline="")
        self.w = csv.writer(self.f)
        self.w.writerow(["分", "ステップ", "毎秒ステップ", "近づく速さm/s", "横転/6"])

    def _on_step(self):
        mins = (time.time() - self.t0) / 60
        if mins >= self.next:
            spd, fl = evaluate(self.model)
            sps = self.num_timesteps / max(time.time() - self.t0, 1)
            row = [round(mins, 1), self.num_timesteps, round(sps), round(spd, 2), fl]
            self.w.writerow(row)
            self.f.flush()
            print(row, flush=True)
            self.model.save(os.path.join(OUT, "model_last"))
            self.next += 1.0
        return mins < MINUTES


if __name__ == "__main__":
    venv = VecMonitor(SubprocVecEnv([lambda i=i: WalkEnv(seed=i) for i in range(N_ENV)]))
    model = PPO("MlpPolicy", venv, n_steps=512, batch_size=2048, n_epochs=8,
                learning_rate=3e-4, gamma=0.99, gae_lambda=0.95, ent_coef=0.0,
                policy_kwargs=dict(net_arch=[128, 128]), verbose=0, device="cpu")
    model.learn(total_timesteps=10**9, callback=Clock())
    model.save(os.path.join(OUT, "model_last"))
