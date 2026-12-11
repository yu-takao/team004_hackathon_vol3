"""強化学習の環境（髙尾さん）：佐藤さんの物理（sim/arena.py）で、学ぶ CPU（2P）と、決まりごとの CPU（server/cpu.py、1P）を戦わせる。

1手 = 0.2 秒（物理の 6 コマ）。技は brain.ACTIONS の 6 つ。1本（最大 60 秒）で1回の試合とし、場外が出たら終わる。
ほうび：
  当てた +HIT × 強さ、当てられた −HIT × 強さ
  相手を場外に出した +OUT、出された −OUT
  相手を縁へ押した分 +PUSH、自分が縁へ下がった分 −PUSH（土俵の半径を 1 として）
筋肉量は試合ごとにばらつかせる（人は筋トレで 1.0〜2.0 になるため）。
"""
from __future__ import annotations

import random

import gymnasium as gym
import numpy as np

from server.cpu import Cpu
from server.rl.brain import ACTIONS, DECIDE, FIGHT, OBS_SIZE, Actuator, Observer, busy_of

DT = 1 / 30
FRAMES = round(DECIDE / DT)
GROUPS = ["arm_l", "arm_r", "leg_l", "leg_r"]
HIT, OUT, PUSH = 0.3, 10.0, 2.0
AGENT, FOE = 2, 1


class FightEnv(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, seed: int | None = None, fake: bool = False):
        super().__init__()
        if fake:
            from mock.arena_api import FakeArena
            self.arena = FakeArena()
        else:
            from sim.arena import Arena
            self.arena = Arena()
        self.rng = random.Random(seed)
        self.observation_space = gym.spaces.Box(-2.0, 2.0, (OBS_SIZE,), np.float32)
        self.action_space = gym.spaces.Discrete(len(ACTIONS))
        self.act = Actuator(AGENT)
        self.eye = Observer(AGENT, self.arena.radius)
        self.foe = Cpu(FOE)

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if seed is not None:
            self.rng.seed(seed)
        self.arena.reset()
        me_base = 1.0 if self.rng.random() < 0.3 else None   # 3割は本番と同じ筋肉量 1.0
        for pid in (1, 2):
            for g in GROUPS:
                v = me_base if (pid == AGENT and me_base) else self.rng.uniform(0.6, 1.8)
                self.arena.set_muscle(pid, g, v)
        self.act.reset(); self.eye.reset()
        self.foe = Cpu(FOE, seed=self.rng.randrange(1 << 30))
        self.t = 0.0
        self.states = self.arena.state()
        return self.eye.obs(self.states, self.act, FIGHT), {}

    def step(self, action):
        busy = busy_of(self.states, AGENT)
        reward, done, result = 0.0, False, None
        prev = self.eye.prev
        for msg in self.act.act(int(action), busy):
            self.arena.apply_input(AGENT, msg)
        for _ in range(FRAMES):
            busy = busy_of(self.states, AGENT)
            pose = self.act.tick(DT, busy)
            self.arena.apply_input(AGENT, pose)
            self.foe.observe(pose)
            for msg in self.foe.step(DT, self.states):
                self.arena.apply_input(FOE, msg)
                self.eye.see_input(msg)
            for ev in self.arena.step(DT):
                if ev["kind"] == "hit":
                    reward += HIT * ev["power"] * (1 if ev["attacker"] == AGENT else -1)
                elif ev["kind"] == "ring_out" and not done:
                    done = True
                    result = 1 if ev["player"] == FOE else -1
                    reward += OUT * result
            self.states = self.arena.state()
            self.t += DT
            if done:
                break
        obs = self.eye.obs(self.states, self.act, FIGHT - self.t)
        if prev is not None:   # 相手を縁へ、自分は真ん中へ
            reward += PUSH * ((self.eye.prev[2] - prev[2]) - (self.eye.prev[1] - prev[1])) / self.arena.radius
        truncated = not done and self.t >= FIGHT
        info = {}
        if done or truncated:
            if result is None:   # 時間切れは重いほうの勝ち
                m = {s["id"]: s["mass"] for s in self.states}
                result = 0.5 if m[AGENT] >= m[FOE] else -0.5
            info["result"] = result
        return obs, float(reward), done, truncated, info
