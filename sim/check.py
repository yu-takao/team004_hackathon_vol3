"""物理（sim/arena.py の Arena）の動作確認。項目ごとに数値と合否を出す。

    uv run python -m sim.check
"""
from __future__ import annotations

import time

import mujoco
import numpy as np

from mock.arena_api import PARTS
from sim.arena import APPROACH, Arena

rows: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    rows.append((name, ok, detail))
    print(f"[{'OK' if ok else 'NG'}] {name}: {detail}", flush=True)


def arm(v: float) -> dict:
    """ブラウザのキーボード操作と同じ腕の角度（0 = 構え、1 = 突き出す）。web/input/input.js と同じ式。"""
    return {"shoulder_pitch": 0.3 + 1.27 * v, "shoulder_roll": 0, "elbow": 1.6 * (1 - v)}


def pose(pid: int, left: float = 0.0, right: float = 0.0, lean: float = 0.0) -> dict:
    return {"type": "pose", "player": pid, "arm_l": arm(left), "arm_r": arm(right), "lean": lean}


def dist(a: Arena) -> float:
    st = a.state()
    p = [np.array(r["parts"]["pelvis"]["pos"][:2]) for r in st]
    return float(np.linalg.norm(p[1] - p[0]))


def punches(a: Arena, seconds: float, pid: int = 1, every: float = 0.8, kick_every: float | None = None) -> list[dict]:
    """pid が左右交互にパンチを打つ（相手は構えたまま）。起きた出来事を返す。"""
    events, v = [], {"l": 0.0, "r": 0.0}
    for k in range(int(seconds * 30)):
        t = k / 30
        side = "r" if int(t / every) % 2 == 0 else "l"
        for s in "lr":
            v[s] += ((1.0 if side == s and t % every < 0.3 else 0.0) - v[s]) * 0.5
        a.apply_input(pid, pose(pid, v["l"], v["r"]))
        a.apply_input(3 - pid, pose(3 - pid))
        if kick_every and k % int(kick_every * 30) == 15:
            a.apply_input(pid, {"type": "action", "player": pid, "action": "kick"})
        events += a.step(1 / 30)
        if any(e["kind"] == "ring_out" for e in events):
            break
    return events


# 1. 関数の形と、1コマの形
a = Arena()
st = a.state()
names = set(PARTS["parts"])
ok = [r["id"] for r in st] == [1, 2] and all(names <= set(r["parts"]) for r in st) and a.radius > 0
check("関数の形（state の id・部位の名前）", ok,
      f"id {[r['id'] for r in st]}、部位 {len(st[0]['parts'])} 個（robot_parts.json の {len(names)} 個を含む）、重さ {[r['mass'] for r in st]} kg")

# 2. 立ったまま自動で間合いを詰める
for _ in range(90):
    a.apply_input(1, pose(1))
    a.apply_input(2, pose(2))
    a.step(1 / 30)
st = a.state()
z = [r["parts"]["head"]["pos"][2] for r in st]
check("立ったまま間合いを詰める", min(z) > 1.4 and abs(dist(a) - APPROACH) < 0.08 and not any(r["fallen"] for r in st),
      f"3 秒後の腰と腰の距離 {dist(a):.2f} m、頭の高さ {z[0]:.2f}・{z[1]:.2f} m")

# 3. パンチが当たり、出来事 hit が出る
a = Arena()
ev = punches(a, 6.0)
hits = [e for e in ev if e["kind"] == "hit" and e["attacker"] == 1]
ok = bool(hits) and all(e["part"] in PARTS["parts"] or e["part"] in ("foot_l", "foot_r") for e in hits)
check("パンチが当たる（hit）", ok, f"6 秒で {len(hits)} 回。部位 {sorted({e['part'] for e in hits})}、強さ {[e['power'] for e in hits[:4]]}")

# 4. キックとよけ
a = Arena()
for _ in range(60):
    a.step(1 / 30)
ev = []
for k in range(45):
    if k == 0:
        a.apply_input(1, {"type": "action", "player": 1, "action": "kick"})
    ev += a.step(1 / 30)
kicks = [e for e in ev if e["kind"] == "hit" and e["attacker"] == 1]
check("キックが当たる", bool(kicks) and not a.state()[0]["fallen"],
      f"{[(e['part'], e['power']) for e in kicks]}、蹴ったあと倒れていない")
a = Arena()   # 蹴られた 2P は倒れているので、よけは新しい試合で試す
for _ in range(60):
    a.step(1 / 30)
y0 = a.state()[1]["parts"]["pelvis"]["pos"][1]
a.apply_input(2, {"type": "action", "player": 2, "action": "dodge_l"})
for _ in range(15):
    a.step(1 / 30)
y1 = a.state()[1]["parts"]["pelvis"]["pos"][1]
# 2P は -x を向いているので、2P の左は -y
check("よける（dodge_l で左へ動く）", y1 - y0 < -0.1, f"2P の腰の y {y0:+.2f} → {y1:+.2f} m")

# 5. 押し出すと場外（ring_out）が1回だけ出る
a = Arena()
ev = punches(a, 30.0, kick_every=2.5)
outs = [e for e in ev if e["kind"] == "ring_out"]
t_out = a.sim.data.time
check("殴り続けると相手が場外に出る（ring_out）", len(outs) == 1 and outs[0]["player"] == 2,
      f"{t_out:.1f} 秒で {outs}")

# 6. 倒れても起き上がる
a = Arena()
for _ in range(30):
    a.step(1 / 30)
torso = a.sim.model.body("p1_torso").id
fell = False
for k in range(150):
    a.sim.external[torso, :3] = [700.0, 0, 0] if k < 12 else 0.0   # 後ろへ 0.4 秒強く押す
    a.step(1 / 30)
    fell |= a.state()[1]["fallen"]
st = a.state()[1]
check("倒れても起き上がる", fell and not st["fallen"] and st["parts"]["head"]["pos"][2] > 1.4,
      f"倒れた {fell}、5 秒後 倒れている {st['fallen']}、頭の高さ {st['parts']['head']['pos'][2]:.2f} m")

# 6b. まともに当たると吹き飛ぶ（腕で受ければ少し下がるだけ）
def knock(guard: bool) -> tuple[float, bool, bool]:
    """1P の右ストレート1発で、2P の腰が何 m 動いたか・倒れたか・4 秒後に立っているか。"""
    a = Arena()
    down = {"shoulder_pitch": 0.0, "shoulder_roll": 0.0, "elbow": 0.2}
    up = {"shoulder_pitch": 1.1, "shoulder_roll": 0.0, "elbow": 1.9}   # 受けの構え（顔と胸の前に腕を立てる）
    arms = up if guard else down
    a.apply_input(2, {"type": "pose", "player": 2, "arm_l": arms, "arm_r": arms})
    for _ in range(90):
        a.step(1 / 30)
    p0 = np.array(a.state()[1]["parts"]["pelvis"]["pos"][:2])
    a.apply_input(1, pose(1, right=1.0))
    moved, fell = 0.0, False
    for k in range(150):
        if k == 8:
            a.apply_input(1, pose(1))
        a.step(1 / 30)
        r = a.state()[1]
        moved = max(moved, float(np.linalg.norm(np.array(r["parts"]["pelvis"]["pos"][:2]) - p0)))
        fell |= r["fallen"]
    r = a.state()[1]
    return moved, fell, not r["fallen"] and r["parts"]["head"]["pos"][2] > 1.4


clean, guarded = knock(False), knock(True)
check("まともに当たると吹き飛び、起き上がる", clean[0] > 1.0 and clean[1] and clean[2] and guarded[0] < 0.5 and not guarded[1],
      f"腕を下ろした相手は {clean[0]:.2f} m 飛んで倒れ、5 秒後に立っている {clean[2]}。"
      f"腕で受けた相手は {guarded[0]:.2f} m 下がるだけ（倒れた {guarded[1]}）")

# 6b2. キーを一瞬押しただけで、離れた相手へ踏み込んでパンチが当たる
def tap_punch(gap: float) -> tuple[float | None, float]:
    """2P を gap m 後ろへずらし、1P がキーを 1/30 秒だけ押す。当たるまでの秒数と、そのときの腰と腰の距離（初め）。"""
    a = Arena()
    for _ in range(60):
        a.step(1 / 30)
    s = a.sim
    q = s.model.jnt_qposadr[s.model.body_jntadr[s.pelvis[1]]]
    s.data.qpos[q:q + 2] += s._ahead(0) * gap
    mujoco.mj_forward(s.model, s.data)
    d0 = dist(a)
    v = 0.0
    for k in range(30):
        v += ((1.0 if k < 1 else 0.0) - v) * 0.5   # キーボードと同じ動き（押している間 0.5 ずつ近づく）
        a.apply_input(1, pose(1, right=v))
        if any(e["kind"] == "hit" and e["attacker"] == 1 for e in a.step(1 / 30)):
            return (k + 1) / 30, d0
    return None, d0


taps = [tap_punch(g) for g in (0.0, 1.5)]
check("キーを一瞬押しただけでパンチが出て当たる（離れていれば踏み込む）", all(t is not None and t < 0.6 for t, _ in taps),
      "、".join(f"間合い {d0:.2f} m で {t if t is None else round(t, 2)} 秒後に当たった" for t, d0 in taps))

# 6c. 土俵から落ちても、少したつと土俵の上へ戻る
a = Arena()
for _ in range(30):
    a.step(1 / 30)
ev, fell_deep, back_at = [], False, None
for k in range(int(6 * 30)):
    a.sim.external[a.sim.bodies[1], :3] = np.outer(a.sim.mass_frac[1], [2500.0, 0, 0]) if k < 45 else 0.0
    ev += a.step(1 / 30)
    r = a.state()[1]
    fell_deep |= r["parts"]["pelvis"]["pos"][2] < -2
    if fell_deep and back_at is None and not r["out"]:
        back_at = k / 30
r = a.state()[1]
pz, ring_r = r["parts"]["pelvis"]["pos"], float(np.hypot(*r["parts"]["pelvis"]["pos"][:2]))
outs = [e for e in ev if e["kind"] == "ring_out"]
check("土俵から落ちても戻る", len(outs) == 1 and fell_deep and back_at is not None and ring_r < a.radius
      and not r["fallen"] and r["parts"]["head"]["pos"][2] > 1.4,
      f"谷へ落ちた {fell_deep}、{back_at} 秒で土俵の上へ戻った（真ん中から {ring_r:.2f} m、頭の高さ "
      f"{r['parts']['head']['pos'][2]:.2f} m）、ring_out {len(outs)} 回")

# 7. 筋肉量で重さと力が変わり、0 で部位が当たらなくなる
a = Arena()
m0 = a.state()[0]["mass"]
a.set_muscle(1, "arm_r", 2.0)
m2 = a.state()[0]["mass"]
a.set_muscle(1, "arm_l", 0.0)
m = a.sim.model
geoms = [g for g in range(m.ngeom) if m.geom_bodyid[g] == m.body("p0_l_forearm").id]
off = all(m.geom_contype[g] == 0 for g in geoms)
a.set_muscle(1, "arm_l", 0.5)
back = any(m.geom_contype[g] != 0 for g in geoms)
check("筋肉量で重さが変わり、0 で部位がとれる", m2 > m0 and off and back,
      f"右腕 1.0→2.0 で {m0}→{m2} kg、左腕 0 で当たり判定を外す {off}、0.5 に戻すと当たる {back}")


def push_power(muscle: float) -> float:
    a = Arena()
    a.set_muscle(1, "arm_r", muscle)
    a.set_muscle(1, "arm_l", muscle)
    ev = punches(a, 4.0)
    return max([e["power"] for e in ev if e["kind"] == "hit" and e["attacker"] == 1] or [0.0])


p_weak, p_strong = push_power(0.5), push_power(2.0)
check("腕の筋肉量で打撃が強くなる", p_strong > p_weak, f"いちばん強い当たり: 筋肉量 0.5 で {p_weak}、2.0 で {p_strong}")

# 8. 速さ
a = Arena()
t0 = time.perf_counter()
for _ in range(300):
    a.step(1 / 30)
el = time.perf_counter() - t0
check("実時間より速く計算できる", el < 10.0, f"10 秒ぶんを {el:.2f} 秒（実時間の {10 / el:.0f} 倍）")

# 9. ゲームの進行（server/game.py）とつないで、でたらめに殴り合っても止まらない
import random  # noqa: E402

from server.game import Game  # noqa: E402

g = Game(Arena())
g.start()
rng = random.Random(1)
part_names, error, results = set(), None, 0
try:
    for k in range(int(240 * 30)):
        if g.phase == "training" and g.time_left > 2:
            g.time_left = 2   # 筋トレは飛ばす
        for pid in (1, 2):
            if k % 9 == pid * 3:
                g.on_input(pose(pid, right=float(rng.random() < 0.6), left=float(rng.random() < 0.3),
                                lean=rng.uniform(-0.2, 0.2)))
            if k % 45 == pid * 10 and rng.random() < 0.5:
                g.on_input({"type": "action", "player": pid, "action": rng.choice(["kick", "dodge_l", "dodge_r"])})
        g.step(1 / 30)
        part_names |= {e["part"] for e in g.events if e.get("kind") == "hit"}
        g.events.clear()
        if g.phase == "result":
            results += 1
            g.start()
except Exception as e:  # noqa: BLE001
    error = f"{type(e).__name__}: {e}"
check("ゲームの進行とつないでも止まらない", error is None and part_names <= set(PARTS["parts"]),
      f"240 秒で試合 {results} 回、当たった部位 {sorted(part_names)}" + (f"、止まった: {error}" if error else ""))

print()
print(f"{sum(ok for _, ok, _ in rows)}/{len(rows)} 項目 OK")
raise SystemExit(0 if all(ok for _, ok, _ in rows) else 1)
