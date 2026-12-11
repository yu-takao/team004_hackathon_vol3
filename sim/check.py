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
    for _ in range(60):   # キーボードは、押していない間も下ろした腕を 30 回/秒で送り続ける
        a.apply_input(1, pose(1, right=0.0))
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

# 6b2. カメラ（MediaPipe）の角度は揺れる。構えたままではパンチが出ず、素早く突き出すと毎回出る。追って止まっても倒れない
def cam_punches(seq, secs: float, noise: float = 0.08) -> tuple[int, bool]:
    """右腕の角度 seq(t) -> (shoulder_pitch, elbow) に揺れを足して 60 回/秒で送る。始まったパンチの数と、1P が倒れたか。"""
    rng = np.random.default_rng(0)
    a = Arena()
    for _ in range(30):
        a.step(1 / 30)
    started, prev, fell = 0, None, False
    for k in range(int(secs * 60)):
        pr, er = seq(k / 60)
        a.apply_input(1, {"type": "pose", "player": 1,
                          "arm_l": {"shoulder_pitch": 0.5 + rng.normal(0, noise), "shoulder_roll": 0.0, "elbow": 2.2 + rng.normal(0, noise)},
                          "arm_r": {"shoulder_pitch": pr + rng.normal(0, noise), "shoulder_roll": 0.0,
                                    "elbow": max(0.0, er + rng.normal(0, noise))},
                          "lean": float(rng.normal(0, 0.03))})
        a.step(1 / 60)
        cur = a.punch[1]["r"]
        started += cur is not None and cur != prev
        prev = cur
        fell |= a.sim.fallen[0]
    return started, fell


def thrusts(every: float, out: float):
    """脇を締めた構え（0.5, 2.2）から out 秒で突き出し、0.2 秒止めて戻す。every 秒ごと。"""
    def seq(t: float) -> tuple[float, float]:
        ph = t % every
        u = ph / out if ph < out else 1.0 if ph < out + 0.2 else max(0.0, 1 - (ph - out - 0.2) / 0.2)
        return 0.5 + 1.05 * u, 2.2 * (1 - u)
    return seq


cam_guard = cam_punches(lambda t: (0.5, 2.2), 3.0)
cam_fast = cam_punches(thrusts(1.0, 0.15), 4.0)
cam_slow = cam_punches(thrusts(1.5, 0.4), 4.5)
check("カメラの揺れた角度でも、構えではパンチが出ず、突き出すと毎回出る（追って止まっても倒れない）",
      cam_guard[0] == 0 and cam_fast[0] == 4 and cam_slow[0] == 3 and not (cam_guard[1] or cam_fast[1] or cam_slow[1]),
      f"構えたまま 3 秒 {cam_guard[0]} 発、素早く 4 回突き出して {cam_fast[0]} 発、0.4 秒かけて 3 回突き出して {cam_slow[0]} 発、"
      f"1P が倒れた {cam_guard[1] or cam_fast[1] or cam_slow[1]}")

# 6b2. カメラの手足の向き：打つ向きへ相手が飛ぶ・脚を素早く上げたらその足で蹴る・両ひざを曲げたらしゃがむ
CAM_GUARD = {"shoulder_pitch": 0.5, "shoulder_roll": 0.0, "elbow": 2.2}
CAM_STAND = {"hip_pitch": 0.05, "hip_roll": 0.0, "knee": 0.1}


def cam_body(script, secs: float, noise: float = 0.0) -> dict:
    """script(t) -> (arm_l, arm_r, leg_l, leg_r) を 1P に 60 回/秒で送る。2P の飛んだ向き（1P から見て左が正）と、1P の様子。"""
    rng = np.random.default_rng(5)
    a = Arena()
    for _ in range(40):
        a.apply_input(1, {"type": "pose", "player": 1, "arm_l": CAM_GUARD, "arm_r": CAM_GUARD,
                          "leg_l": CAM_STAND, "leg_r": CAM_STAND, "lean": 0.0})
        a.step(1 / 30)
    s = a.sim
    p1, p2 = s.data.xpos[s.pelvis[0]][:2].copy(), s.data.xpos[s.pelvis[1]][:2].copy()
    line = (p2 - p1) / np.linalg.norm(p2 - p1)
    left = np.array([-line[1], line[0]])
    hits, kicks, fell, head = [], [], False, 9.0
    jit = lambda d: None if d is None else {k: v + float(rng.normal(0, noise)) for k, v in d.items()}
    for k in range(int(secs * 60)):
        al, ar, ll, lr = script(k / 60)
        a.apply_input(1, {"type": "pose", "player": 1, "arm_l": jit(al), "arm_r": jit(ar), "leg_l": jit(ll),
                          "leg_r": jit(lr), "lean": 0.0})
        hits += [e for e in a.step(1 / 60) if e["kind"] == "hit" and e["attacker"] == 1]
        if a.kick_t[1] is not None and (not kicks or kicks[-1][1] != a.kick_t[1]):
            kicks.append((a.kick_side[1], a.kick_t[1]))
        fell |= s.fallen[0]
        head = min(head, float(s.data.geom_xpos[s.head[0]][2]))
    d2 = s.data.xpos[s.pelvis[1]][:2] - p2
    return {"hits": len(hits), "moved": float(np.linalg.norm(d2)), "angle": float(np.degrees(np.arctan2(d2 @ left, d2 @ line))),
            "kicks": [k for k, _ in kicks], "fell": fell, "head": head, "end_head": float(s.data.geom_xpos[s.head[0]][2])}


def cam_thrust(roll: float):
    def arm_r(t):
        ph = t - 0.5
        u = 0 if ph < 0 else ph / 0.15 if ph < 0.15 else 1 if ph < 0.4 else max(0.0, 1 - (ph - 0.4) / 0.2)
        return {"shoulder_pitch": 0.5 + 1.0 * u, "shoulder_roll": roll * u, "elbow": 2.2 * (1 - u)}
    return lambda t: (CAM_GUARD, arm_r(t), CAM_STAND, CAM_STAND)


def cam_leg(side: str, pitch: float, roll: float = 0.0):
    def leg(t):
        ph = t - 0.5
        u = 0 if ph < 0 else ph / 0.2 if ph < 0.2 else 1 if ph < 0.5 else max(0.0, 1 - (ph - 0.5) / 0.3)
        return {"hip_pitch": 0.05 + pitch * u, "hip_roll": roll * u, "knee": 0.1 + 1.0 * u}
    return lambda t: (CAM_GUARD, CAM_GUARD, leg(t) if side == "l" else CAM_STAND, leg(t) if side == "r" else CAM_STAND)


def cam_squat(t):
    u = min(1.0, max(0.0, (t - 0.5) / 0.5)) if t < 3.0 else max(0.0, 1 - (t - 3.0) / 0.5)
    leg = {"hip_pitch": 0.05 + 1.2 * u, "hip_roll": 0.0, "knee": 0.1 + 1.6 * u}
    return CAM_GUARD, CAM_GUARD, leg, leg


aim_mid, aim_left, aim_right = (cam_body(cam_thrust(r), 2.5) for r in (0.0, -0.7, 0.7))
check("手の向きへ打つと、相手はその向きへ飛ぶ（右腕を内へ向けると左、外へ向けると右）",
      all(r["hits"] for r in (aim_mid, aim_left, aim_right)) and abs(aim_mid["angle"]) < 15
      and aim_left["angle"] > 20 and aim_right["angle"] < -20,
      f"まっすぐ {aim_mid['angle']:+.0f}°（{aim_mid['moved']:.1f} m）、左へ {aim_left['angle']:+.0f}°（{aim_left['moved']:.1f} m）、"
      f"右へ {aim_right['angle']:+.0f}°（{aim_right['moved']:.1f} m）")
kick_r, kick_l, kick_side = cam_body(cam_leg("r", 1.3), 2.5), cam_body(cam_leg("l", 1.3), 2.5), cam_body(cam_leg("r", 0.4, 0.9), 2.5)
stand_noisy = cam_body(lambda t: (CAM_GUARD, CAM_GUARD, CAM_STAND, CAM_STAND), 3.0, noise=0.08)
squat = cam_body(cam_squat, 4.5)
check("脚を素早く上げるとその足で蹴る（横へ上げると横へ飛ぶ）。立っているだけ・しゃがむだけでは蹴らない",
      kick_r["kicks"] == ["r"] and kick_l["kicks"] == ["l"] and kick_r["hits"] and kick_l["hits"]
      and kick_side["kicks"] == ["r"] and kick_side["angle"] < -30 and not stand_noisy["kicks"] and not squat["kicks"]
      and not any(r["fell"] for r in (kick_r, kick_l, kick_side, stand_noisy)),
      f"右 {kick_r['kicks']}（{kick_r['moved']:.1f} m）、左 {kick_l['kicks']}（{kick_l['moved']:.1f} m）、"
      f"右足を横へ {kick_side['kicks']} {kick_side['angle']:+.0f}°、揺れる脚で立つ {stand_noisy['kicks']}、しゃがむ {squat['kicks']}")
check("両ひざを曲げるとしゃがみ（倒れない）、伸ばすと立つ",
      squat["head"] < 1.15 and not squat["fell"] and squat["end_head"] > 1.55,
      f"頭の高さ 1.62 → いちばん低くて {squat['head']:.2f} m、立ち直って {squat['end_head']:.2f} m、倒れた {squat['fell']}")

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
