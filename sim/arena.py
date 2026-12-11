"""本物の物理（佐藤さん）。mock/arena_api.py の ArenaAPI と同じ関数を持つ Arena。

server/main.py がこれを読み込んで使う。物理の中身は sim/sumo.py（MuJoCo の人型ロボット2体と土俵）。
番号は 1P = 1、2P = 2（チームの決まり）。中身の Sumo は 0 始まりなので、ここで 1 を引く。

ブラウザから届く入力（mock/input.sample.json）:
  pose:   arm_l / arm_r の shoulder_pitch・shoulder_roll・elbow（rad）と lean（体を左に倒すと正）をそのまま関節へ。
          shoulder_yaw や、関節の名前で書いた "joints" も受け取る（sim/README.md の関節の表）。
          leg_l / leg_r の hip_pitch・hip_roll・knee（カメラで脚が映っているときだけ）は、脚へはそのまま渡さず、
          キック（片足を素早く上げる）としゃがみ（両ひざを曲げる）の読み取りに使う（脚をそのまま動かすと倒れるため）。
  action: kick（右足で蹴る）、dodge_l / dodge_r（横へよける。速さは脚の筋肉量で変わる）。決まった動きを 0.4〜0.6 秒出す。
ゲームとして補っていること（ブラウザの入力に前後の動きが無いため）:
  - 2体は自動で相手へ近づき、腰と腰の間を APPROACH m まで詰める（下がりはしない）。押し返されると、また詰める
  - 腕を伸ばし始めたら、パンチを1発まるごと出す（キーを一瞬押しただけでも、伸ばしきって戻す）。
    パンチとキックは、人の手（足）の向く方へ打ち、当たった相手はその向きへ飛ぶ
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
PUNCH_ON = 0.2          # 入力の腕の伸び具合がここを超え、
PUNCH_RISE = 0.15       # 直前 PUNCH_WINDOW 秒の いちばん低いところからこれだけ伸ばしたら（＝素早く突き出したら）パンチを始める
PUNCH_WINDOW = 0.3      # 秒
PUNCH_FULL = 0.5        # ゆっくりでも、ここまで伸ばしたらパンチを始める
PUNCH_OFF = 0.08        # ここまで戻したら、次のパンチを受け付ける
# （カメラの腕の角度は少し揺れるので、構えた腕や、ゆっくり動かした腕でパンチが出ないよう、素早さも見る）
PUNCH_OUT = 0.12        # 秒。腕を突き出すのにかける時間
PUNCH_HOLD = 0.15       # 秒。突き出したまま保つ時間
PUNCH_RATE = 40.0       # rad/秒。パンチ中の腕の関節が目標へ近づく速さの上限（ふだんは 14）
PUNCH_POSE = {"shoulder_pitch": 1.62, "shoulder_roll": 0.0, "elbow": 0.0}   # 突き出した腕（肩の高さで、まっすぐ前）
# 打つ向き（人の手や足の向く方。攻める側から見て左が正）
AIM_MAX = 1.2           # rad。相手を飛ばす向きを、相手の方からここまで曲げる（約 70°）
PUNCH_AIM_GAIN = 0.5    # ロボットの腕は、人の手の向きのこの割合だけ横へ向ける（向けすぎると相手に当たらないため）
PUNCH_ROLL = (-0.5, 0.6)  # パンチ中の shoulder_roll（横へ開くと正）の範囲
# キック（カメラの脚：片足の太ももを素早く上げたら、その足で蹴る）
KICK_ON = 0.5           # 太ももの上がり具合（0〜1）がここを超え、
KICK_RISE = 0.3         # 直前 KICK_WINDOW 秒の いちばん低いところからこれだけ上げたら蹴る
KICK_WINDOW = 0.4       # 秒
KICK_FULL = 0.95        # ゆっくりでも、ここまで上げたら蹴る
KICK_OFF = 0.2          # ここまで下ろしたら、次のキックを受け付ける
KICK_OTHER = 0.35       # もう片方の足の上がり具合がこれより上なら、蹴らない（しゃがんだだけ）
KICK_ROLL_GAIN = 0.0    # ロボットの足は前へ蹴る（横へ開くと相手に当たらないため）。飛ばす向きは人の足の向きのまま
KICK_ROLL = (-0.3, 0.7)
KICK_REPEAT = 1.0       # 秒。脚で蹴ったあとこの間に届いた kick の知らせ（足首がひざより上）は、同じキックとみなす
# しゃがみ（カメラの脚：両ひざを曲げたら、その分だけしゃがむ）
CROUCH_KNEE = (0.3, 1.7)     # rad。人のひざの曲がりがこの間で、しゃがみの深さ 0〜1（深くしゃがむほど深く）
CROUCH_POSE = {"hip_pitch": 1.6, "knee": 2.3, "ankle_pitch": 0.6}   # いちばん深くしゃがんだ姿勢（頭が 1.62 → 約 1.0 m）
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


def limb_aim(pitch: float, roll: float, side: str) -> float:
    """上の骨（上腕・太もも）の水平の向き（rad、自分から見て左が正）。pitch は前へ上げる角度、roll は横へ開く角度。

    骨の向き = (sin pitch · cos roll, ±sin roll, -cos pitch · cos roll)（前・左・上。左の手足は + が左）。
    """
    sign = 1.0 if side == "l" else -1.0
    return float(np.clip(np.arctan2(sign * np.sin(roll), np.sin(pitch) * np.cos(roll)), -AIM_MAX, AIM_MAX))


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
        self.cue_hist = {pid: {"l": [], "r": []} for pid in (1, 2)}   # 直近の (時刻, 腕の伸び具合)
        self.punch_best = {pid: {"l": 0.0, "r": 0.0} for pid in (1, 2)}   # パンチ中にいちばん伸ばした入力（向きはそこで決める）
        self.kick_side = {1: "r", 2: "r"}
        self.kick_roll = {1: 0.0, 2: 0.0}
        self.kick_best = {1: 0.0, 2: 0.0}
        self.kick_hist = {pid: {"l": [], "r": []} for pid in (1, 2)}   # 直近の (時刻, 太ももの上がり具合)
        self.kick_armed = {pid: {"l": True, "r": True} for pid in (1, 2)}
        self.lift = {pid: {"l": 0.0, "r": 0.0} for pid in (1, 2)}
        self.last_leg_kick = {1: -9.0, 2: -9.0}
        self.crouch = {1: 0.0, 2: 0.0}       # しゃがみの深さ 0〜1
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
                now = self.sim.data.time
                hist = self.cue_hist[player][side]
                while hist and hist[0][0] < now - PUNCH_WINDOW:
                    hist.pop(0)
                low = min((c for _, c in hist), default=cue)   # 最初の1回は「伸ばした」とみなさない
                hist.append((now, cue))
                quick = cue - low >= PUNCH_RISE or cue >= PUNCH_FULL
                roll = self.extra[player].get(f"{side}_shoulder_roll", 0.0)
                aim = limb_aim(pitch, roll, side)
                if self.punch[player][side] is not None and cue >= self.punch_best[player][side] - 0.05:
                    self.punch_best[player][side] = max(cue, self.punch_best[player][side])
                    s.aim[p][("fist", side)] = aim    # 打つ向きは、いちばん伸ばしたときの手の向き
                if cue >= PUNCH_ON and quick and self.armed[player][side]:
                    self.armed[player][side] = False
                    self._start_punch(player, side)
                    self.punch_best[player][side] = cue
                    s.aim[p][("fist", side)] = aim
                elif cue < PUNCH_OFF:
                    self.armed[player][side] = True
            self.ext_in[player] = ext
            self.reach[player] = max(ext)
            self._read_legs(player, msg)
            out = dict(joints)
            # 腕を伸ばした側の肩を前へ出し、少し前へ乗り出す（右が前に出るのが torso_yaw の正）
            out.setdefault("torso_yaw", 0.35 * (ext[1] - ext[0]))
            out.setdefault("torso_pitch", 0.15 * max(ext))
            s.set_input(p, out)
        elif kind == "action":
            act = msg.get("action")
            now = s.data.time
            if act == "kick" and now - self.last_leg_kick[player] > KICK_REPEAT:
                self._start_kick(player, "r", aim=None, roll=0.0)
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

    def _read_legs(self, pid: int, msg: dict) -> None:
        """カメラの脚の角度から、キック（片足を素早く上げる）としゃがみ（両ひざを曲げる）を読む。脚が無ければ何もしない。"""
        s, p = self.sim, pid - 1
        now = s.data.time
        legs = {k: msg.get(f"leg_{k}") for k in ("l", "r")}
        knees = []
        for k, leg in legs.items():
            if not leg:
                self.kick_hist[pid][k].clear()
                self.lift[pid][k] = 0.0
                continue
            hp, hr = float(leg.get("hip_pitch") or 0.0), float(leg.get("hip_roll") or 0.0)
            knees.append(float(leg.get("knee") or 0.0))
            angle = float(np.arccos(np.clip(np.cos(hp) * np.cos(hr), -1.0, 1.0)))   # 太ももが真下からどれだけ上がったか
            self.lift[pid][k] = float(np.clip((angle - 0.35) / 0.55, 0.0, 1.0))
        # しゃがみ: 両ひざを曲げた分だけ（片足しか映っていないときは、しゃがまない）
        lo, hi = CROUCH_KNEE
        self.crouch[pid] = float(np.clip((min(knees) - lo) / (hi - lo), 0.0, 1.0)) if len(knees) == 2 else 0.0
        s.crouch[p] = self.crouch[pid]
        for k, leg in legs.items():
            if not leg:
                continue
            other = "r" if k == "l" else "l"
            cue = self.lift[pid][k]
            hist = self.kick_hist[pid][k]
            while hist and hist[0][0] < now - KICK_WINDOW:
                hist.pop(0)
            low = min((c for _, c in hist), default=cue)
            hist.append((now, cue))
            hp, hr = float(leg.get("hip_pitch") or 0.0), float(leg.get("hip_roll") or 0.0)
            aim = limb_aim(hp, hr, k)
            if self.kick_t[pid] is not None and self.kick_side[pid] == k and cue >= self.kick_best[pid]:
                self.kick_best[pid] = cue
                s.aim[p][("foot", k)] = aim     # 蹴る向きは、いちばん上げたときの足の向き
                self.kick_roll[pid] = float(np.clip(KICK_ROLL_GAIN * hr, *KICK_ROLL))
            quick = cue - low >= KICK_RISE or cue >= KICK_FULL
            if (cue >= KICK_ON and quick and self.kick_armed[pid][k] and self.lift[pid][other] < KICK_OTHER
                    and self.crouch[pid] < 0.5):
                self.kick_armed[pid][k] = False
                if self._start_kick(pid, k, aim=aim, roll=hr):
                    self.last_leg_kick[pid] = now
                    self.kick_best[pid] = cue
            elif cue < KICK_OFF:
                self.kick_armed[pid][k] = True

    def _start_kick(self, pid: int, side: str, aim: float | None, roll: float) -> bool:
        """side の足で蹴る。相手が遠ければ踏み込み、着く少し前に蹴り始める。aim は蹴る向き（None なら足の動く向きで押す）。"""
        s, p = self.sim, pid - 1
        if self.kick_t[pid] is not None or not self._can_attack(pid):
            return False
        now = s.data.time
        lead = self._dash_in(pid, KICK_REACH)
        self.kick_t[pid] = now + max(0.0, lead - 0.15)
        self.kick_side[pid] = side
        self.kick_roll[pid] = float(np.clip(KICK_ROLL_GAIN * roll, *KICK_ROLL))
        s.aim[p].pop(("foot", "l"), None)
        s.aim[p].pop(("foot", "r"), None)
        if aim is not None:
            s.aim[p][("foot", side)] = aim
        return True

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
                s.aim[p].pop(("fist", side), None)
                s.rate[arm] = JOINT_RATE
                for k in PUNCH_POSE:
                    j = f"{side}_{k}"
                    out[j] = self.extra[pid].get(j, REST.get(j, 0.0))
                continue
            if now >= span[0]:
                s.rate[arm] = PUNCH_RATE
                pose = dict(PUNCH_POSE)
                aim = s.aim[p].get(("fist", side))
                if aim is not None:   # 人の手の向く方へ、腕を少し横へ向ける（左腕は左が外、右腕は右が外）
                    outward = aim if side == "l" else -aim
                    pose["shoulder_roll"] = float(np.clip(PUNCH_AIM_GAIN * outward, *PUNCH_ROLL))
                out.update({f"{side}_{k}": v for k, v in pose.items()})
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
            # キック（kick_side の足）。足を上げて伸ばし、戻す。横蹴りは足を横へ開く
            s.kicking[p] = False
            kicking_now = False
            if self.kick_t[pid] is not None and now >= self.kick_t[pid]:
                t = now - self.kick_t[pid]
                k = self.kick_side[pid]
                if t > KICK_TIME:
                    self.kick_t[pid] = None
                    s.aim[p].pop(("foot", k), None)
                else:
                    kicking_now = True
                    u = t / KICK_TIME
                    lift = np.sin(np.pi * u)
                    extend = np.clip((u - 0.2) / 0.25, 0, 1)
                    s.kicking[p] = 0.2 < u < 0.8
                    s.move[p] = 0.0
                    s.set_input(p, {f"{k}_hip_pitch": 1.3 * lift, f"{k}_hip_roll": self.kick_roll[pid] * lift,
                                    f"{k}_knee": 1.3 * lift * (1 - 0.85 * extend), f"{k}_ankle_pitch": 0.3 * lift})
            # しゃがみ（キックしていない脚）。両脚を同じだけ曲げ、少し前へかがむ
            c = self.crouch[pid]
            legs = {}
            for k in ("l", "r"):
                if kicking_now and k == self.kick_side[pid]:
                    continue
                legs.update({f"{k}_hip_pitch": CROUCH_POSE["hip_pitch"] * c, f"{k}_hip_roll": 0.0,
                             f"{k}_knee": CROUCH_POSE["knee"] * c, f"{k}_ankle_pitch": CROUCH_POSE["ankle_pitch"] * c})
            s.set_input(p, legs)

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
