"""本物の物理（sim/robot.xml）の部位の大きさ・位置・重さを、mock/robot_parts.json の形で出す。

    uv run python -m sim.export_parts            違いを表で見る
    uv run python -m sim.export_parts --write    mock/robot_parts.json の parts を書き換える（チームのチャットで知らせてから）

groups と exercises はそのまま残す。foot_l・foot_r は本物の体にあるので足す（筋肉量のまとまりは leg_l・leg_r）。
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from sim.arena import PART_BODY, ROOT, Arena

# 部位を箱で描くときの半分の大きさ（x 前・y 左・z 上、m）。sim/robot.xml の当たり判定を包む大きさ
SIZE = {
    "pelvis": (0.09, 0.18, 0.09), "torso": (0.115, 0.26, 0.23), "head": (0.105, 0.105, 0.105),
    "upper_arm_l": (0.055, 0.055, 0.17), "upper_arm_r": (0.055, 0.055, 0.17),
    "lower_arm_l": (0.047, 0.047, 0.195), "lower_arm_r": (0.047, 0.047, 0.195),
    "thigh_l": (0.07, 0.07, 0.25), "thigh_r": (0.07, 0.07, 0.25),
    "shin_l": (0.052, 0.052, 0.235), "shin_r": (0.052, 0.052, 0.235),
    "foot_l": (0.125, 0.05, 0.03), "foot_r": (0.125, 0.05, 0.03),
}
GROUP = {"pelvis": "torso", "torso": "torso", "head": "torso"}
HEAD_MASS = 1000 * 4 / 3 * np.pi * 0.105 ** 3   # 頭は胴の体に付いた球なので、球の重さで分ける


def real_parts() -> dict:
    a = Arena()
    a.sim.snap_pose(0, {j: 0.0 for j in a.sim.joint_names})   # 腕を下ろしてまっすぐ立った姿勢で測る
    m, d = a.sim.model, a.sim.data
    base = d.xpos[a.sim.pelvis[0]].copy()
    base[2] = 0.0   # 足元（台の上面）を原点にする
    out = {}
    for name, (body, _) in PART_BODY.items():
        st = a.state()[0]["parts"][name]
        rest = (np.array(st["pos"]) - base).round(3).tolist()
        mass = float(m.body_mass[m.body(f"p0_{body}").id])
        if name == "torso":
            mass -= HEAD_MASS
        elif name == "head":
            mass = HEAD_MASS
        group = GROUP.get(name) or ("arm_" if "arm" in name else "leg_") + name[-1]
        out[name] = {"group": group, "size": list(SIZE[name]), "rest": rest, "mass": round(mass, 2)}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    path = ROOT / "mock" / "robot_parts.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    real = real_parts()
    print(f"{'部位':12s} {'いまの mock（rest z / 重さ）':28s} 本物の物理（rest z / 重さ）")
    for name, r in real.items():
        old = doc["parts"].get(name)
        o = f"{old['rest'][2]:.2f} m / {old['mass']} kg" if old else "（なし）"
        print(f"{name:12s} {o:28s} {r['rest'][2]:.2f} m / {r['mass']} kg")
    print(f"合計の重さ: mock {sum(p['mass'] for p in doc['parts'].values())} kg、本物 {sum(p['mass'] for p in real.values()):.1f} kg")
    if args.write:
        doc["parts"] = real
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("書き換えた:", path)
