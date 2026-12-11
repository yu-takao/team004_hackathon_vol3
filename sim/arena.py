"""本物の物理（佐藤さん）。mock/arena_api.py の ArenaAPI と同じ関数を持つ Arena。

server/main.py がこれを読み込んで使う。物理の中身は sim/sumo.py（MuJoCo の人型ロボット2体と土俵）。
番号は 1P = 1、2P = 2（チームの決まり）。中身の Sumo は 0 始まりなので、ここで 1 を引く。

ブラウザから届く入力（mock/input.sample.json）:
  pose:   arm_l / arm_r の shoulder_pitch・shoulder_roll・elbow（rad）と lean（体を左に倒すと正）をそのまま関節へ。
          shoulder_yaw や、関節の名前で書いた "joints" も受け取る（sim/README.md の関節の表）。
  action: kick（右足で蹴る）、dodge_l / dodge_r（横へよける。速さは脚の筋肉量で変わる）。決まった動きを 0.4〜0.6 秒出す。
ゲームとして補っていること（ブラウザの入力に前後の動きが無いため）:
  - 2体は自動で相手へ近づき、腰と腰の間を APPROACH m まで詰める（下がりはしない）。押し返されると、また詰める
  - 腕を伸ばし始めたら、パンチを1発まるごと出す（キーを一瞬押しただけでも、伸ばしきって戻す）。
    相手が離れていれば一気に踏み込み、着いたところで腕を突き出す。キックも同じく踏み込んでから蹴る
  - 相手が遠いときは、速く詰める
  - 腕を前へ伸ばすと、その分だけ腰をひねって前へ乗り出し、半歩踏み込む（パンチが届くように）
  - まともに当たると、体ごと後ろへ吹き飛ぶ（sim/sumo.py の LAUNCH_*。重いほど飛ばない）
  - 倒れても 0.8 秒で起き上がる。土俵から落ちても 2.5 秒で土俵の上へ戻る（勝ち負けは場外の知らせで決まるため）
"""
from __future__ import annotations

import json
from pathlib import Path

import mujoco
import numpy as np

from .sumo import BLOCK_FACTOR, JOINT_RATE, RING_RADIUS, Sumo, outside_ring

ROOT = Path(__file__).resolve().parent.parent
PARTS = json.loads((ROOT / "mock" / "robot_parts.json").read_text(encoding="utf-8"))

APPROACH = 1.05         # m。自動で詰める間合い（腰と腰）。構えたこぶしどうしが触れない距離（触れていると、パンチの出だしで当たってしまう）
LUNGE = 0.2             # m。腕を伸ばしきったときに詰める分
KICK_TIME = 0.6         # 秒
DODGE_TIME = 0.4        # 秒
DODGE_SLIDE = 0.25      # 秒。この間だけ横へ滑る
CHASE = 1.5             # 相手が遠いときに足す、詰める速さ（すり足の速さの倍率。1.0 で 0.6 m/秒）
# パンチ（入力の腕の伸び始めで、1発まるごと出す）
PUNCH_ON = 0.2          # 入力の腕の伸び具合がここを超えたらパンチを始める
PUNCH_OFF = 0.08        # ここまで戻したら、次のパンチを受け付ける
PUNCH_OUT = 0.12        # 秒。腕を突き出すのにかける時間
PUNCH_HOLD = 0.15       # 秒。突き出したまま保つ時間
PUNCH_RATE = 40.0       # rad/秒。パンチ中の腕の関節が目標へ近づく速さの上限（ふだんは 14）
PUNCH_POSE = {"shoulder_pitch": 1.62, "shoulder_roll": 0.0, "elbow": 0.0}   # 突き出した腕（肩の高さで、まっすぐ前）
# 踏み込み
DASH_SPEED = 5.0        # m/秒
DASH_MAX = 2.4          # m。一度に踏み込む距離の上限
PUNCH_REACH = 0.72      # m。腕を伸ばしきったこぶしが相手の胸に届く、腰と腰の距離
KICK_REACH = 0.85       # m。キックの足が相手に届く、腰と腰の距離

# 構え（入力が来るまでの姿勢。ブラウザのキーボード操作で腕を下ろした姿勢と同じ）
REST = {"r_shoulder_pitch": 0.3, "r_elbow": 1.6, "l_shoulder_pitch": 0.3, "l_elbow": 1.6}

# チームの部位の名前 → (MuJoCo の体の名前, 体の中での部位の中心)。部位の向きは体の向きと同じ
PART_BODY = {
    "pelvis": ("pelvis", (0.0, 0.0, -0.01)),
    "torso": ("torso", (0.005, 0.0, 0.19)),
    "head": ("torso", (0.01, 0.0, 0.57)),
    "upper_arm_l": ("l_upper_arm", (0.0, 0.0, -0.115)),
    "lower_arm_l": ("l_forearm", (0.0, 0.0, -0.155)),
    "upper_arm_r": ("r_upper_arm", (0.0, 0.0, -0.115)),
    "lower_arm_r": ("r_forearm", (0.0, 0.0, -0.155)),
    "thigh_l": ("l_thigh", (0.0, 0.0, -0.19)),
    "shin_l": ("l_shin", (0.0, 0.0, -0.183)),
    "foot_l": ("l_foot", (0.06, 0.0, -0.06)),
    "thigh_r": ("r_thigh", (0.0, 0.0, -0.19)),
    "shin_r": ("r_shin", (0.0, 0.0, -0.183)),
    "foot_r": ("r_foot", (0.06, 0.0, -0.06)),
}
# 筋肉量のまとまり → (体, 関節)
GROUP_BODIES = {
    "arm_l": (["l_upper_arm", "l_forearm"], ["l_shoulder_pitch", "l_shoulder_roll", "l_shoulder_yaw", "l_elbow"]),
    "arm_r": (["r_upper_arm", "r_forearm"], ["r_shoulder_pitch", "r_shoulder_roll", "r_shoulder_yaw", "r_elbow"]),
    "leg_l": (["l_thigh", "l_shin", "l_foot"], [f"l_{j}" for j in ("hip_pitch", "hip_roll", "hip_yaw", "knee", "ankle_pitch", "ankle_roll")]),
    "leg_r": (["r_thigh", "r_shin", "r_foot"], [f"r_{j}" for j in ("hip_pitch", "hip_roll", "hip_yaw", "knee", "ankle_pitch", "ankle_roll")]),
    "torso": (["pelvis", "torso"], ["torso_pitch", "torso_roll", "torso_yaw"]),
}
BODY_TO_PART = {"pelvis": "pelvis", "torso": "torso", "upper_arm": "upper_arm", "forearm": "lower_arm",
                "thigh": "thigh", "shin": "shin", "foot": "foot"}


def motor_scale(group: str, muscle: float) -> float:
    """筋肉量からモーターの強さの倍率。脚と胴は、弱っても立っていられるよう下限を付ける。"""
    if group.startswith("leg"):
        return 0.6 + 0.4 * muscle
    if group == "torso":
        return 0.5 + 0.5 * muscle
    return max(0.2, muscle)


def _quat_mul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return np.array([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2])


EDGE_MARGIN = 0.08   # 自分から前へ出るのは、場外の線よりこれだけ内側まで


class Arena:
    radius = RING_RADIUS

    def __init__(self):
        self.sim = Sumo(n_players=2, recover=True)
        m = self.sim.model
        self.base_mass = m.body_mass.copy()
        self.base_inertia = m.body_inertia.copy()
        self.base_contype = m.geom_contype.copy()
        self.base_conaff = m.geom_conaffinity.copy()
        self.base_gain = {k: v.copy() for k, v in self.sim.base.items()}
        self.muscle = {pid: {g: 1.0 for g in GROUP_BODIES} for pid in (1, 2)}
        self.part_body = {pid: {name: m.body(f"p{pid - 1}_{body}").id for name, (body, _) in PART_BODY.items()}
                          for pid in (1, 2)}
        self.head_geom = {pid: m.geom(f"p{pid - 1}_head_col").id for pid in (1, 2)}
        self.reset()

    # ---- ArenaAPI ----
    def reset(self) -> None:
        s = self.sim
        s.reset()
        for p in range(2):
            s.snap_pose(p, {j: REST.get(j, 0.0) for j in s.joint_names})
        self.kick_t = {1: None, 2: None}
        self.dodge = {1: None, 2: None}      # (始まった時刻, 向き)
        self.reach = {1: 0.0, 2: 0.0}        # 腕の伸び具合 0〜1
        self.extra = {1: {}, 2: {}}          # 入力の関節の角度（前へ乗り出す分を足す前）
        self.ext_in = {1: [0.0, 0.0], 2: [0.0, 0.0]}               # 入力の腕の伸び具合（左, 右）
        self.punch = {1: {"l": None, "r": None}, 2: {"l": None, "r": None}}   # パンチの (突き出し始める時刻, 終わる時刻)
        self.armed = {1: {"l": True, "r": True}, 2: {"l": True, "r": True}}   # 次のパンチを受け付けるか
        self._seen_events = 0
        self._out_sent = {1: False, 2: False}

    def set_muscle(self, player: int, group: str, value: float) -> None:
        if group not in GROUP_BODIES:
            return
        value = max(0.0, float(value))
        self.muscle[player][group] = value
        s, m = self.sim, self.sim.model
        p = player - 1
        bodies, joints = GROUP_BODIES[group]
        off = value <= 0 and group != "torso"
        for b in bodies:
            i = m.body(f"p{p}_{b}").id
            scale = 0.02 if off else max(value, 0.05)
            m.body_mass[i] = self.base_mass[i] * scale
            m.body_inertia[i] = self.base_inertia[i] * scale
            for g in range(m.ngeom):   # 部位がとれたら、当たらないようにする（見た目は画面のほうで消す）
                if m.geom_bodyid[g] == i:
                    m.geom_contype[g] = 0 if off else self.base_contype[g]
                    m.geom_conaffinity[g] = 0 if off else self.base_conaff[g]
        f = 0.0 if off else motor_scale(group, value)
        for j in joints:
            a = s.act[p][j]
            kp, kv = self.base_gain["kp"][a] * f, self.base_gain["kv"][a] * f
            m.actuator_gainprm[a, 0] = kp
            m.actuator_biasprm[a, 1] = -kp
            m.actuator_biasprm[a, 2] = -kv
            m.actuator_forcerange[a] = self.base_gain["force"][a] * max(f, 1e-6)
        if group.startswith("arm"):
            s.arm_power[p][group[-1]] = value
        elif group.startswith("leg"):
            legs = (self.muscle[player]["leg_l"] + self.muscle[player]["leg_r"]) / 2
            s.leg_power[p] = max(0.3, legs)
            s.leg_factor[p] = motor_scale("leg_l", legs)
        # 重さが変わったので、すり足の力の配り方を作り直す
        bs = s.bodies[p]
        s.mass_frac[p] = m.body_mass[bs] / m.body_mass[bs].sum()
        s.mass_total[p] = float(m.body_mass[bs].sum())

    def apply_input(self, player: int, msg: dict) -> None:
        s, p = self.sim, player - 1
        kind = msg.get("type")
        if kind == "pose" or "joints" in msg:
            joints = dict(msg.get("joints") or {})
            for side in ("l", "r"):
                arm = msg.get(f"arm_{side}") or {}
                for key in ("shoulder_pitch", "shoulder_roll", "shoulder_yaw", "elbow"):
                    if key in arm and arm[key] is not None:
                        joints[f"{side}_{key}"] = float(arm[key])
            if msg.get("lean") is not None:
                joints["torso_roll"] = float(msg["lean"])
            self.extra[player].update(joints)
            ext = []
            for side in ("l", "r"):
                pitch = self.extra[player].get(f"{side}_shoulder_pitch", REST[f"{side}_shoulder_pitch"])
                elbow = self.extra[player].get(f"{side}_elbow", REST[f"{side}_elbow"])
                ext.append(float(np.clip((pitch - 0.6) / 0.9, 0, 1) * np.clip(1 - elbow / 1.5, 0, 1)))
                # パンチの出かけ: 腕を上げ始め、肘を伸ばし始めたら1発出す（構えの肘を曲げた腕では出ない）
                cue = float(np.clip((pitch - 0.5) / 0.9, 0, 1) * np.clip(1 - elbow / 1.6, 0, 1))
                if cue >= PUNCH_ON and self.armed[player][side]:
                    self.armed[player][side] = False
                    self._start_punch(player, side)
                elif cue < PUNCH_OFF:
                    self.armed[player][side] = True
            self.ext_in[player] = ext
            self.reach[player] = max(ext)
            out = dict(joints)
            # 腕を伸ばした側の肩を前へ出し、少し前へ乗り出す（右が前に出るのが torso_yaw の正）
            out.setdefault("torso_yaw", 0.35 * (ext[1] - ext[0]))
            out.setdefault("torso_pitch", 0.15 * max(ext))
            s.set_input(p, out)
        elif kind == "action":
            act = msg.get("action")
            now = s.data.time
            if act == "kick" and self.kick_t[player] is None:
                lead = self._dash_in(player, KICK_REACH)
                self.kick_t[player] = now + max(0.0, lead - 0.15)   # 踏み込んで着く少し前に蹴り始める
            elif act in ("dodge_l", "dodge_r") and self.dodge[player] is None:
                self.dodge[player] = (now, 1.0 if act == "dodge_l" else -1.0)

    def step(self, dt: float) -> list[dict]:
        s = self.sim
        left = dt
        while left > 1e-9:
            h = min(left, 1 / 60)
            self._drive()
            s.step(h)
            left -= h
        events = []
        for e in s.events[self._seen_events:]:
            power = e["power"] * (BLOCK_FACTOR if e["blocked"] else 1.0)
            events.append({"kind": "hit", "attacker": e["attacker"] + 1, "target": e["defender"] + 1,
                           "part": self._part_of(e["defender"] + 1, e["geom"]), "power": round(power, 3),
                           "pos": e["pos"]})
        self._seen_events = len(s.events)
        for pid in (1, 2):
            if s.out[pid - 1] and not self._out_sent[pid]:
                self._out_sent[pid] = True
                events.append({"kind": "ring_out", "player": pid})
            elif not s.out[pid - 1]:
                self._out_sent[pid] = False   # 土俵へ戻った
        return events

    def state(self) -> list[dict]:
        s = self.sim
        d = s.data
        out = []
        for pid in (1, 2):
            parts = {}
            for name, (_, center) in PART_BODY.items():
                b = self.part_body[pid][name]
                R = d.xmat[b].reshape(3, 3)
                pos = d.xpos[b] + R @ np.array(center)
                parts[name] = {"pos": [round(float(v), 4) for v in pos],
                               "quat": [round(float(v), 4) for v in d.xquat[b]]}
            out.append({"id": pid, "mass": round(s.mass_total[pid - 1], 1), "parts": parts,
                        "fallen": bool(s.fallen[pid - 1]), "out": bool(s.out[pid - 1])})
        return out

    # ---- 中身 ----
    def _can_attack(self, pid: int) -> bool:
        s = self.sim
        p = pid - 1
        return not (s.fallen[p] or s.out[p] or s.data.time < s._stagger_until[p])

    def _dash_in(self, pid: int, reach: float) -> float:
        """相手が reach より離れていれば、相手へ一気に踏み込む。着くまでの秒数を返す（踏み込まないときは 0）。"""
        s = self.sim
        p = pid - 1
        if not self._can_attack(pid) or s.fallen[1 - p] or s.out[1 - p]:
            return 0.0
        d = s.data
        v = d.xpos[s.pelvis[1 - p]][:2] - d.xpos[s.pelvis[p]][:2]
        dist = float(np.linalg.norm(v))
        gap = min(dist - reach, DASH_MAX)
        if gap < 0.08:
            return 0.0
        ahead = v / max(dist, 1e-6)
        # 自分から場外へ出ないよう、踏み込む先が場外の線を越えるなら、その手前で止める
        for _ in range(8):
            if not outside_ring(*(d.xpos[s.pelvis[p]][:2] + ahead * (gap + 0.25)), margin=EDGE_MARGIN):
                break
            gap *= 0.7
        if gap < 0.08:
            return 0.0
        t = gap / DASH_SPEED
        s.dash(p, ahead * DASH_SPEED, t)
        return t

    def _start_punch(self, pid: int, side: str) -> None:
        """パンチを1発出す。相手が遠ければ踏み込み、着く直前に腕を突き出し始める。"""
        if not self._can_attack(pid):
            return
        now = self.sim.data.time
        lead = self._dash_in(pid, PUNCH_REACH)
        t0 = now + max(0.0, lead - PUNCH_OUT * 0.7)
        self.punch[pid][side] = (t0, t0 + PUNCH_OUT + PUNCH_HOLD)

    def _drive_punches(self, pid: int, now: float) -> None:
        """パンチ中の腕を突き出す。終わったら入力の腕の角度へ戻す。"""
        s, p = self.sim, pid - 1
        ext = list(self.ext_in[pid])
        out = {}
        for i, side in enumerate(("l", "r")):
            span = self.punch[pid][side]
            if span is None:
                continue
            arm = [s.act[p][f"{side}_{k}"] for k in PUNCH_POSE]
            if now >= span[1] or not self._can_attack(pid):
                self.punch[pid][side] = None
                s.rate[arm] = JOINT_RATE
                for k in PUNCH_POSE:
                    j = f"{side}_{k}"
                    out[j] = self.extra[pid].get(j, REST.get(j, 0.0))
                continue
            if now >= span[0]:
                s.rate[arm] = PUNCH_RATE
                out.update({f"{side}_{k}": v for k, v in PUNCH_POSE.items()})
                ext[i] = 1.0
        if out:
            out["torso_yaw"] = 0.35 * (ext[1] - ext[0])
            out["torso_pitch"] = 0.15 * max(ext)
            s.set_input(p, out)
        self.reach[pid] = max(ext)

    def _drive(self) -> None:
        """自動で詰める・キック・よけを、関節の目標とすり足に直す。1/60 秒ごとに呼ぶ。"""
        s = self.sim
        d = s.data
        now = d.time
        xy = [d.xpos[s.pelvis[p]][:2] for p in range(2)]
        dist = float(np.linalg.norm(xy[1] - xy[0]))
        over = any(s.out)
        for pid in (1, 2):
            p = pid - 1
            self._drive_punches(pid, now)
            if s.fallen[p] or s.out[p] or over:
                s.move[p], s.side[p], s.kicking[p] = 0.0, 0.0, False
                continue
            target = APPROACH - LUNGE * self.reach[pid]
            err = dist - target
            # 前へ詰めるだけで、自分から下がりはしない（下がると、殴られた側が勝手に場外へ向かうため）。遠いほど速く詰める
            s.move[p] = (float(np.clip(err / 0.12, 0.0, 1.0)) + CHASE * float(np.clip((err - 0.4) / 1.0, 0.0, 1.0))
                         if err > 0.03 else 0.0)
            # 自分から場外へ出ないよう、土俵の縁の手前では前へ詰めない
            ahead = (xy[1 - p] - xy[p]) / max(dist, 1e-6)
            if s.move[p] > 0 and outside_ring(*(xy[p] + ahead * 0.25), margin=EDGE_MARGIN):
                s.move[p] = 0.0
            if s.fallen[1 - p]:   # 倒れた相手には詰め寄らない（起き上がる場所を空けておく）
                s.move[p] = 0.0
            # よけ
            s.side[p] = 0.0
            if self.dodge[pid] is not None:
                t0, direction = self.dodge[pid]
                t = now - t0
                if t > DODGE_TIME:
                    self.dodge[pid] = None
                    s.set_input(p, {"torso_roll": self.extra[pid].get("torso_roll", 0.0)})
                else:
                    if t < DODGE_SLIDE:   # よけの速さは脚の筋肉量で決める（12/11 チームの決まり）
                        legs = (self.muscle[pid]["leg_l"] + self.muscle[pid]["leg_r"]) / 2
                        s.side[p] = direction * float(np.clip(legs, 0.5, 1.5))
                    s.set_input(p, {"torso_roll": 0.4 * direction * np.sin(np.pi * t / DODGE_TIME)})
            # キック（右足）。足を上げて伸ばし、戻す
            s.kicking[p] = False
            if self.kick_t[pid] is not None and now >= self.kick_t[pid]:
                t = now - self.kick_t[pid]
                if t > KICK_TIME:
                    self.kick_t[pid] = None
                    s.set_input(p, {"r_hip_pitch": 0.0, "r_knee": 0.0, "r_ankle_pitch": 0.0})
                else:
                    u = t / KICK_TIME
                    lift = np.sin(np.pi * u)
                    extend = np.clip((u - 0.2) / 0.25, 0, 1)
                    s.kicking[p] = 0.2 < u < 0.8
                    s.move[p] = 0.0
                    s.set_input(p, {"r_hip_pitch": 1.3 * lift, "r_knee": 1.3 * lift * (1 - 0.85 * extend),
                                    "r_ankle_pitch": 0.3 * lift})

    def _part_of(self, pid: int, geom: int) -> str:
        """当たった部位の名前。出来事（hit）には mock/robot_parts.json にある 11 部位の名前だけを使う。
        足は robot_parts.json に無いので、すね（shin_l・shin_r）として返す（server/game.py が部位からまとまりを引くため）。"""
        m = self.sim.model
        if geom == self.head_geom[pid]:
            return "head"
        name = m.body(m.geom_bodyid[geom]).name[len(f"p{pid - 1}_"):]
        side = ""
        if name[:2] in ("l_", "r_"):
            side, name = name[0], name[2:]
        base = BODY_TO_PART.get(name, "torso")
        if base == "foot":
            base = "shin"
        return f"{base}_{side}" if side else base
