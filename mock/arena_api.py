"""ゲームの進行（server/）が物理（sim/）を呼ぶときの関数の形と、それを真似る仮の物理。

本物の物理は sim/arena.py に `Arena` という名前で、下の ArenaAPI と同じ関数を持つクラスを作る（佐藤さん）。
sim/arena.py がまだ無いあいだは、server/main.py が FakeArena を使う。

FakeArena は MuJoCo を使わない。腕の角度から拳の位置を計算し、拳が相手の体に速く当たったら押し出すだけ。
画面とゲームの進行を、本物の物理を待たずに作るためのもの。
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Protocol

PARTS = json.loads((Path(__file__).parent / "robot_parts.json").read_text(encoding="utf-8"))


class ArenaAPI(Protocol):
    radius: float  # 土俵の半径（m）

    def reset(self) -> None:
        """2体を開始の位置に立たせる。筋肉量はそのまま。"""

    def set_muscle(self, player: int, group: str, value: float) -> None:
        """筋肉量（1.0 が基準）を物理に反映する。重さ＝基準の重さ×筋肉量、モーターの力も比例。0 ならその部位を外す。
        group は arm_l・arm_r・leg_l・leg_r の4つだけ（腰・胴・頭は筋肉量を持たない）。よけの速さは脚の筋肉量で決める。"""

    def apply_input(self, player: int, msg: dict) -> None:
        """ブラウザからの入力（mock/input.sample.json の pose か action）を渡す。"""

    def step(self, dt: float) -> list[dict]:
        """dt 秒だけ進め、起きたことを返す。
        {"kind": "hit", "attacker": 1, "target": 2, "part": "torso", "power": 0.8, "pos": [x, y, z]}
        {"kind": "ring_out", "player": 2}
        """

    def state(self) -> list[dict]:
        """2体の今の姿。[{"id": 1, "mass": 47.5, "parts": {"torso": {"pos": [x,y,z], "quat": [w,x,y,z]}, ...}}, ...]"""


# ---- ここから仮の物理 ----

def _qmul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return [w1*w2 - x1*x2 - y1*y2 - z1*z2, w1*x2 + x1*w2 + y1*z2 - z1*y2,
            w1*y2 - x1*z2 + y1*w2 + z1*x2, w1*z2 + x1*y2 - y1*x2 + z1*w2]


def _qyaw(a):
    return [math.cos(a/2), 0.0, 0.0, math.sin(a/2)]


def _qpitch(a):
    """横の軸（y）まわりの回転。正で、下へ垂れた腕が前（x）へ上がる。"""
    return [math.cos(-a/2), 0.0, math.sin(-a/2), 0.0]


class _Robot:
    def __init__(self, pid: int):
        self.id = pid
        self.home_x = -0.3 if pid == 1 else 0.3
        self.yaw = 0.0 if pid == 1 else math.pi
        self.muscle = {g: 1.0 for g in PARTS["groups"]}
        self.reset()

    def reset(self):
        self.x, self.y, self.vx, self.vy = self.home_x, 0.0, 0.0, 0.0
        self.arm = {"l": [0.0, 0.0], "r": [0.0, 0.0]}  # [肩の前への上げ, ひじの曲げ]
        self.lean = 0.0
        self.kick_t = 0.0
        self.dodge_t, self.dodge_dir = 0.0, 0
        self.fist_prev = {}
        self.cool = {}  # 部位ごとの、次に当てられるまでの秒数
        self.out = False

    def m(self, group):
        """まとまりの筋肉量。まとまりのない部位（腰・胴・頭、group が null）は 1.0 のまま。"""
        return self.muscle.get(group, 1.0)

    def dodge_len(self):
        """よけにかかる秒数。脚の筋肉量（左右の平均）が多いほど速くよける。"""
        legs = (self.m("leg_l") + self.m("leg_r")) / 2
        return 0.4 / max(0.3, legs)

    def mass(self):
        return sum(p["mass"] * self.m(p["group"]) for p in PARTS["parts"].values()) + 5.0

    def local_to_world(self, v):
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        return [self.x + c*v[0] - s*v[1], self.y + s*v[0] + c*v[1], v[2]]

    def parts(self):
        out = {}
        q0 = _qyaw(self.yaw)
        dodge = 0.25 * self.dodge_dir * math.sin(math.pi * min(self.dodge_t / self.dodge_len(), 1.0)) if self.dodge_t > 0 else 0.0
        for name, p in PARTS["parts"].items():
            g = p["group"]
            rest = list(p["rest"])
            q = q0
            if g and g.startswith("arm"):
                side = g[-1]
                sp, el = self.arm[side]
                shoulder = [0.0, rest[1], 1.01]
                L = p["size"][2]
                if name.startswith("upper"):
                    d = [math.sin(sp), 0.0, -math.cos(sp)]
                    rest = [shoulder[0] + d[0]*L, shoulder[1], shoulder[2] + d[2]*L]
                    q = _qmul(q0, _qpitch(sp))
                else:
                    e = [shoulder[0] + math.sin(sp)*2*L, shoulder[1], shoulder[2] - math.cos(sp)*2*L]
                    a = sp + el
                    rest = [e[0] + math.sin(a)*L, e[1], e[2] - math.cos(a)*L]
                    q = _qmul(q0, _qpitch(a))
            elif name == "thigh_r" and self.kick_t > 0:
                a = 1.3 * math.sin(math.pi * min(self.kick_t / 0.5, 1.0))
                hip = [0.0, rest[1], 0.56]
                L = p["size"][2]
                rest = [math.sin(a)*L, rest[1], hip[2] - math.cos(a)*L]
                q = _qmul(q0, _qpitch(a))
            elif name == "shin_r" and self.kick_t > 0:
                a = 1.3 * math.sin(math.pi * min(self.kick_t / 0.5, 1.0))
                L = p["size"][2]
                rest = [math.sin(a)*3*L, rest[1], 0.56 - math.cos(a)*3*L]
                q = _qmul(q0, _qpitch(a))
            rest[1] += dodge
            if g is None and name != "pelvis":  # 胴と頭は、体を倒した向きへ傾ける
                rest[1] += self.lean * (rest[2] - 0.62)
            out[name] = {"pos": [round(v, 4) for v in self.local_to_world(rest)], "quat": [round(v, 4) for v in q]}
        return out


class FakeArena:
    radius = 1.6

    def __init__(self):
        self.robots = {1: _Robot(1), 2: _Robot(2)}

    def reset(self):
        for r in self.robots.values():
            r.reset()

    def set_muscle(self, player, group, value):
        self.robots[player].muscle[group] = max(0.0, float(value))

    def apply_input(self, player, msg):
        r = self.robots[player]
        if msg.get("type") == "pose":
            for side in ("l", "r"):
                a = msg.get(f"arm_{side}") or {}
                r.arm[side] = [float(a.get("shoulder_pitch", 0.0)), float(a.get("elbow", 0.0))]
            r.lean = float(msg.get("lean", 0.0))
        elif msg.get("type") == "action":
            if msg["action"] == "kick" and r.kick_t <= 0:
                r.kick_t = 1e-6
            elif msg["action"] in ("dodge_l", "dodge_r") and r.dodge_t <= 0:
                r.dodge_t, r.dodge_dir = 1e-6, (1 if msg["action"] == "dodge_l" else -1)

    def step(self, dt):
        events = []
        for r in self.robots.values():
            if r.kick_t > 0:
                r.kick_t = r.kick_t + dt if r.kick_t < 0.5 else 0.0
            if r.dodge_t > 0:
                r.dodge_t = r.dodge_t + dt if r.dodge_t < r.dodge_len() else 0.0
        poses = {pid: r.parts() for pid, r in self.robots.items()}
        for pid, r in self.robots.items():
            foe = self.robots[3 - pid]
            strikers = [("lower_arm_l", r.muscle["arm_l"]), ("lower_arm_r", r.muscle["arm_r"])]
            if r.kick_t > 0:
                strikers.append(("shin_r", r.muscle["leg_r"] * 1.5))
            for part, power in strikers:
                if r.m(PARTS["parts"][part]["group"]) <= 0:
                    continue
                p = poses[pid][part]["pos"]
                prev = r.fist_prev.get(part, p)
                speed = math.dist(p, prev) / dt
                r.fist_prev[part] = p
                r.cool[part] = max(0.0, r.cool.get(part, 0.0) - dt)
                if speed < 1.0 or r.cool[part] > 0:
                    continue
                for tname, tp in poses[3 - pid].items():
                    if foe.m(PARTS["parts"][tname]["group"]) <= 0:
                        continue
                    if math.dist(p, tp["pos"]) < 0.25:
                        imp = 8.0 * power * speed  # 打撃の衝撃（ゲームのために足す分）
                        dx, dy = foe.x - r.x, foe.y - r.y
                        n = math.hypot(dx, dy) or 1.0
                        foe.vx += imp / foe.mass() * dx / n
                        foe.vy += imp / foe.mass() * dy / n
                        events.append({"kind": "hit", "attacker": pid, "target": 3 - pid, "part": tname,
                                       "power": round(power * speed / 4, 3), "pos": p})
                        r.cool[part] = 0.3  # 同じ振りで何度も当てない
                        break
        for r in self.robots.values():
            foe = self.robots[3 - r.id]
            if not r.out and math.hypot(r.vx, r.vy) < 0.3:  # 押されていないときは、相手との間を 0.6m まで歩いて詰める
                dx, dy = foe.x - r.x, foe.y - r.y
                n = math.hypot(dx, dy) or 1.0
                step = max(-0.3 * dt, min(0.3 * dt, n - 0.6))
                r.x += dx / n * step
                r.y += dy / n * step
            r.x += r.vx * dt
            r.y += r.vy * dt
            k = math.exp(-3.0 * dt)  # 床の摩擦
            r.vx, r.vy = r.vx * k, r.vy * k
            if not r.out and math.hypot(r.x, r.y) > self.radius:
                r.out = True
                r.out_t = 0.0
                events.append({"kind": "ring_out", "player": r.id})
            elif r.out:
                r.out_t = getattr(r, "out_t", 0.0) + dt
                if r.out_t > 2.5:   # 本物（sim/arena.py）と同じく、落ちて 2.5 秒で土俵の自分の位置へ戻す
                    r.out = False
                    r.x, r.y, r.vx, r.vy = r.home_x, 0.0, 0.0, 0.0
        return events

    def state(self):
        return [{"id": pid, "mass": round(r.mass(), 1), "parts": r.parts()} for pid, r in self.robots.items()]
