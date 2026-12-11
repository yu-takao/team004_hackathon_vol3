"""物理の本体：土俵の上の人型ロボット（棒人間）2体を、関節の目標角度で動かして戦わせる（佐藤さん）。

チームの関数の形（reset・set_muscle・apply_input・step・state）に合わせた入口は sim/arena.py の Arena。
ここはその中身で、0 始まりの番号（0 = 1P、1 = 2P）で扱う。

    sumo = Sumo()
    sumo.set_input(0, {"r_shoulder_pitch": 0.8, "r_elbow": 1.2}, move=0.5)
    sumo.step(1 / 60)

関節の角度だけでは戦いにならない部分を、ゲームとして補っている:
  - すり足: move（-1〜1）で相手へ近づく・離れる。side（-1〜1）で横へよける
  - 向き合う: 2体はいつも相手のほうを向く
  - 打撃の衝撃: こぶし（キック中は足）が当たると、速さと筋肉量に応じて相手を押す（腕で受けると弱まる）
  - 倒れにくくする補助: 腰に起き上がる向きのトルクを足す（強く押されれば倒れる）
  - 吹き飛び: まともに当たると、体ごと後ろへ浮かせて飛ばし、のけぞらせる（重いほど飛ばない）
  - 起き上がり（recover=True）: 倒れて（または傾いたまま動けなくなって）少したつと、腰を吊り上げるように立たせ直す。
    土俵から落ちたら、少したって土俵の上へ戻す
場外: 腰が八角形の土俵（sim/ring.py）の外へ出るか、台から落ちたら out。
"""
from __future__ import annotations

from pathlib import Path

import mujoco
import numpy as np

from . import ring

HERE = Path(__file__).resolve().parent
HUMANOID = HERE / "robot.xml"
ARENA = HERE / "field.xml"

COLORS = [(0.18, 0.49, 0.82, 1.0), (0.82, 0.27, 0.18, 1.0)]  # 1P 青、2P 赤（画面の UI と同じ）

# 土俵（寸法は sim/ring.py。見た目の assets/arena/make_canyon.py と同じ数値）
RING_RADIUS = ring.SAND_APOTHEM   # 真ん中から砂の面の辺までの距離（画面の目安に渡す）
OFF_STAGE_Z = -0.1     # 腰がこの高さより下 = 台から落ちた（砂の面が z=0）

# 関節の目標角度が変わる速さの上限（rad/秒）。キー操作や骨格検知のぶれで角度が急に変わっても、
# 反動で倒れないようにする
JOINT_RATE = 14.0

# すり足
MOVE_SPEED = 0.6       # m/秒（move=1 のとき）
MOVE_FORCE = 700.0     # N。脚の配点 25 点（倍率 1.0）のとき。体重 58 kg の相手が踏ん張る力（約 570 N）より少し強い
MOVE_FRICTION = 0.05   # 動いている間の足の摩擦。止まっているときは 1.0 で踏ん張る
FOOT_FRICTION = 1.0

# 向き合う
TURN_GAIN, TURN_DAMP, TURN_LIMIT = 300.0, 30.0, 80.0

# 試合の始めの間合い（腰と腰の距離）。構えた腕どうしが当たらない距離にする
START_DISTANCE = 1.2

# パンチの勢い
PUNCH_MIN_SPEED = 1.8  # m/秒。これより遅く当たったものはパンチとみなさない
PUNCH_IMPULSE = 30.0   # N·秒。腕の倍率 1.0、こぶしの速さ 3 m/秒で当たったときの押す強さ
PUNCH_TIME = 0.05      # 秒。この時間をかけて押す
PUNCH_COOLDOWN = 0.3   # 秒。同じこぶしが続けて当たったとみなさない時間
BLOCK_FACTOR = 0.3     # 腕やこぶしで受けられたときは、この割合に弱まる
GUARD_HAND = -0.25     # 受けの構え＝手首が、肩から「上腕の長さ × 0.25」下より高く、
GUARD_ELBOW = 0.9      # rad。肘をこれより曲げた腕（顔や胸の前に腕を立てる。カメラで脇を締めた構えも入る）
COAST_SPEED = 0.25     # m/秒。足を止めても体がこれより速く動いていたら、滑りながら止める（急に止まって前へ倒れないように）
# ダメージ: まともに受けたパンチ1発ごとに、倒れにくくする補助が弱まる（時間がたつと戻る）
DAMAGE_PER_HIT = 1.0
DAMAGE_EFFECT = 0.15   # ダメージ 1 あたり、補助を 15% 弱める
DAMAGE_FLOOR = 0.25    # 補助はここまでしか弱まらない
DAMAGE_RECOVERY = 0.2  # 1秒あたりに回復するダメージ
SIDE_SPEED = 1.2       # m/秒。よけるときの横の速さ
KICK_FACTOR = 1.5      # キックの衝撃はパンチの 1.5 倍（× 脚の筋肉量）
GET_UP_DELAY = 0.8     # 秒。倒れてからこれだけたつと起き上がり始める
GET_UP_TIME = 1.0      # 秒。起き上がるのにかける時間
STUCK_TIME = 1.2       # 秒。倒れてはいないが傾いたまま（25° 以上）この時間たったら、倒れたとみなして起こす
STEADY_TIME = 1.0      # 秒。起き上がったあと、倒れにくくする補助を強めておく時間（すぐまた倒れないように）
RESPAWN_DELAY = 2.5    # 秒。土俵から落ちてこれだけたつと、土俵の上へ戻す
RESPAWN_FROM_CENTER = 1.2  # m。戻す場所（真ん中から、相手と反対側へこれだけ離れたところ）

# 吹き飛び（派手にするための演出）。まともに当たると、体ごと後ろへ浮かせて飛ばす
LAUNCH_SPEED = 5.5     # m/秒。強さ 1.0 で当たったときの、水平に飛ぶ速さ（体重 58.5 kg のとき。重いほど飛ばない）。強さに比例
LAUNCH_UP = 3.0        # m/秒。強さ 1.0 以上で当たったときの、上へ浮く速さ（強さ 1.0 までは強さの平方根に比例。浮く時間がほぼ同じなので、飛ぶ距離は強さにほぼ比例する）
LAUNCH_SPIN = 4.0      # rad/秒。のけぞる向きの回転
LAUNCH_MAX = 0.80      # 強さはここで頭打ち（真ん中から一発で場外までは飛ばないように。筋肉量 1.0 のまともなパンチが約 0.7）
LAUNCH_KICK = 1.0      # キックの吹き飛びはこの割合（キックは大技なので、パンチと同じく頭打ちまで飛ばす）
LAUNCH_DOWNED = 0.5    # 倒れている相手への当たりは、この割合に弱める（倒れたまま何度も飛ばし続けないように）
STAGGER_TIME = 0.9     # 秒。吹き飛んだあと、倒れにくくする補助を止める時間（そのまま転がるように）
BASE_MASS = 58.5       # kg。LAUNCH_SPEED の基準の体重
# 踏み込み（パンチやキックの前に、相手へ一気に詰める）
DASH_FORCE = 6000.0    # N。踏み込みの速さに合わせる力の上限（体の各部へ重さに比例して配るので、前のめりにならない）
DASH_BRAKE = 0.25      # 秒。踏み込んだあと、止まるまで

# 育成の配点（持ち点100）で強くなる関節のまとまり
GROUPS = {
    "right_arm": ["r_shoulder_pitch", "r_shoulder_roll", "r_shoulder_yaw", "r_elbow"],
    "left_arm": ["l_shoulder_pitch", "l_shoulder_roll", "l_shoulder_yaw", "l_elbow"],
    "torso": ["torso_pitch", "torso_roll", "torso_yaw"],
    "legs": [f"{s}_{j}" for s in "rl" for j in ("hip_pitch", "hip_roll", "hip_yaw", "knee", "ankle_pitch", "ankle_roll")],
}
# 入力の別名。チームのデータ例にある "lean" は胴の前後の傾きとして扱う
ALIASES = {"lean": "torso_pitch"}
# 腕で受けたとみなす部位（体の名前の末尾）
ARM_BODIES = ("upper_arm", "forearm")


def outside_ring(x: float, y: float, margin: float = 0.0) -> bool:
    """腰の位置 (x, y) が、場外の線（八角形）より外か。"""
    return ring.edge_dist(x, y) > ring.OUT_LINE - margin


def add_ring_colliders(spec: mujoco.MjSpec) -> None:
    """八角形の台（角柱）と、縁のブロックを足す。当たり判定と、MuJoCo のビューアーで見る形を兼ねる。

    画面（src/game/scene.ts）は、同じ寸法で Blender が作った assets/arena/canyon.glb で描く。
    """
    outer = ring.octagon(ring.OUTER_APOTHEM)
    verts = [v for x, y in outer for v in (x, y, 0.0)] + [v for x, y in outer for v in (x, y, -ring.SLAB_DEPTH)]
    spec.add_mesh(name="ring_slab", uservert=verts)
    wb = spec.worldbody
    friction = [0.1, 0.005, 0.0001]   # 小さくしておき、足の側の摩擦で踏ん張るか滑るかを決める
    wb.add_geom(name="ring_slab", type=mujoco.mjtGeom.mjGEOM_MESH, meshname="ring_slab", material="sand",
                friction=friction)
    for i, blk in enumerate(ring.rim_blocks()):
        yaw = blk["yaw"]
        wb.add_geom(name=f"rim_{i}", type=mujoco.mjtGeom.mjGEOM_BOX,
                    pos=[blk["center"][0], blk["center"][1], ring.RIM_HEIGHT / 2],
                    quat=[np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)],
                    size=[blk["half_len"], blk["half_w"], ring.RIM_HEIGHT / 2],
                    material="rim_red" if blk["color"] == 0 else "rim_green", friction=friction)


def strength_factor(points: float) -> float:
    """配点 0〜100 を力の倍率にする。4部位に均等（25点）で 1.0 倍、0点で 0.5 倍、100点で 2.5 倍。"""
    return float(np.clip(0.5 + points / 50.0, 0.5, 2.5))


def build_model(n_players: int = 2, distance: float = START_DISTANCE) -> mujoco.MjModel:
    """土俵に人型ロボットを n_players 体、向かい合わせに置いたモデルを作る。"""
    spec = mujoco.MjSpec.from_file(str(ARENA))
    add_ring_colliders(spec)
    for p in range(n_players):
        child = mujoco.MjSpec.from_file(str(HUMANOID))
        x = -distance / 2 if p == 0 else distance / 2
        yaw = 0.0 if p == 0 else np.pi  # 2体が向かい合う
        frame = spec.worldbody.add_frame(pos=[x, 0, 0], quat=[np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)])
        spec.attach(child, prefix=f"p{p}_", frame=frame)
        spec.material(f"p{p}_body").rgba = COLORS[p % len(COLORS)]
        # 当たり判定の組み分け: 自分の体どうしは当たらず、床と相手には当たる
        own, others = 2 << p, sum(2 << q for q in range(n_players) if q != p)
        for body in spec.bodies:
            if not body.name.startswith(f"p{p}_"):
                continue
            for geom in body.geoms:
                if geom.contype or geom.conaffinity:
                    geom.contype, geom.conaffinity = own, 1 | others
    return spec.compile()


class Sumo:
    """物理の計算と、入力・状態のやり取りをまとめたもの。"""

    def __init__(self, n_players: int = 2, distance: float = START_DISTANCE, balance: float = 1.0,
                 recover: bool = False):
        self.model = build_model(n_players, distance)
        self.data = mujoco.MjData(self.model)
        self.n = n_players
        self.balance = balance  # 倒れにくくする補助の強さ（0 で補助なし）
        self.recover = recover  # 倒れたら起き上がらせるか
        m = self.model
        self.act = [{m.actuator(i).name[len(f"p{p}_"):]: i for i in range(m.nu) if m.actuator(i).name.startswith(f"p{p}_")}
                    for p in range(n_players)]
        self.joint_names = sorted(self.act[0])
        self.pelvis = [m.body(f"p{p}_pelvis").id for p in range(n_players)]
        self.head = [m.geom(f"p{p}_head_col").id for p in range(n_players)]
        self.root_dof = [m.jnt_dofadr[m.body_jntadr[b]] for b in self.pelvis]
        self.bodies = [np.array([b for b in range(m.nbody) if m.body_rootid[b] == pb]) for pb in self.pelvis]
        self.mass_frac = [m.body_mass[bs] / m.body_mass[bs].sum() for bs in self.bodies]
        self.feet = [[m.geom(f"p{p}_{s}_foot_col").id for s in "rl"] for p in range(n_players)]
        self.fists = {m.geom(f"p{p}_{s}_fist").id: (p, s) for p in range(n_players) for s in "rl"}
        self.kick_feet = {m.geom(f"p{p}_{s}_foot_col").id: (p, s) for p in range(n_players) for s in "rl"}
        self.mass_total = [float(m.body_mass[bs].sum()) for bs in self.bodies]
        player_of = {pb: p for p, pb in enumerate(self.pelvis)}
        self.owner = {g: player_of[m.body_rootid[m.geom_bodyid[g]]]   # 体の部品 → 何番目のロボットか
                      for g in range(m.ngeom) if m.body_rootid[m.geom_bodyid[g]] in player_of}
        self.base = {
            "kp": m.actuator_gainprm[:, 0].copy(),
            "kv": -m.actuator_biasprm[:, 2].copy(),
            "force": m.actuator_forcerange.copy(),
        }
        self.leg_factor = [1.0] * n_players
        self.arm_factor = [{"r": 1.0, "l": 1.0} for _ in range(n_players)]
        self.reset()

    # --- 入力 ---------------------------------------------------------------
    def reset(self) -> None:
        mujoco.mj_resetData(self.model, self.data)
        self.data.ctrl[:] = 0.0
        self.target = np.zeros(self.model.nu)   # 関節の目標角度（ctrl はここへ rate で近づく）
        self.rate = np.full(self.model.nu, JOINT_RATE)   # 関節ごとの、目標へ近づく速さの上限（rad/秒）。パンチ中の腕だけ速くする
        self.dash_vel = np.zeros((self.n, 2))   # 踏み込みの速さ（水平、m/秒）
        self.dash_until = [0.0] * self.n        # 踏み込みが終わる時刻
        self.brake_until = [0.0] * self.n       # 踏み込んだあと、止まり終える時刻
        self.move = [0.0] * self.n
        self.side = [0.0] * self.n               # 横へよける（-1 右 〜 1 左）
        self.kicking = [False] * self.n          # キック中は足も打撃になる
        # 手（足）の向き（rad、攻める側から見て左が正）。("fist" か "foot", "l" か "r") → 向き。無ければ、こぶしの動く向きで押す
        self.aim: list[dict] = [{} for _ in range(self.n)]
        self.crouch = [0.0] * self.n             # しゃがみの深さ 0〜1（しゃがんだ頭の低さを「動けない」とみなさないため）
        self.arm_power = [{"r": 1.0, "l": 1.0} for _ in range(self.n)]   # 打撃の衝撃の倍率（筋肉量）
        self.leg_power = [1.0] * self.n
        self._fallen_at = [None] * self.n
        self._getup_xy: list = [None] * self.n   # 起き上がり始めた場所
        self._tilted_at = [None] * self.n       # 傾いたままになった時刻
        self._out_at = [None] * self.n          # 土俵から落ちた時刻
        self._stagger_until = [0.0] * self.n    # 吹き飛んで、補助を止めている間
        self._steady_until = [0.0] * self.n     # 起き上がった直後で、補助を強めている間
        self.respawns = [0] * self.n            # 土俵へ戻した回数
        self.fallen = [False] * self.n
        self.out = [False] * self.n
        self.hits = [0] * self.n                # 当てたパンチの数（受けられたものは数えない）
        self.damage = [0.0] * self.n            # 受けたダメージ（時間がたつと減る）
        self.events: list[dict] = []            # パンチが当たった記録
        self.external = np.zeros((self.model.nbody, 6))  # 外から加える力とトルク（確認や演出用。xfrc_applied と同じ形）
        self._last_hit = {g: -1.0 for g in [*self.fists, *self.kick_feet]}
        self._pushes: list[tuple[int, np.ndarray, np.ndarray, float]] = []  # (体, 力, トルク, 終わる時刻)
        self.winner: int | None = None
        self._target_time = 0.0
        self.model.geom_friction[np.ravel(self.feet), 0] = FOOT_FRICTION
        mujoco.mj_forward(self.model, self.data)

    def snap_pose(self, player: int, joints: dict[str, float]) -> None:
        """関節をその角度へ一瞬で置く（試合の始めに構えた姿勢から始めるため）。"""
        m, d = self.model, self.data
        for name, value in joints.items():
            i = self.act[player].get(ALIASES.get(name, name))
            if i is None:
                continue
            lo, hi = m.actuator_ctrlrange[i]
            value = float(np.clip(value, lo, hi))
            d.qpos[m.jnt_qposadr[m.actuator_trnid[i, 0]]] = value
            d.ctrl[i] = self.target[i] = value
        mujoco.mj_forward(m, d)

    def set_input(self, player: int, joints: dict[str, float], lean: float | None = None,
                  move: float | None = None) -> list[str]:
        """関節の目標角度（ラジアン）と、すり足（move: -1 下がる 〜 1 前へ）を指令する。

        書かれていない関節は前の指令の角度を保つ。move を省くと前の値を保つ。
        知らない関節名は無視して返す。
        """
        if lean is not None:
            joints = {**joints, "lean": lean}
        if move is not None:
            self.move[player] = float(np.clip(move, -1.0, 1.0))
        unknown = []
        for name, value in joints.items():
            name = ALIASES.get(name, name)
            i = self.act[player].get(name)
            if i is None:
                unknown.append(name)
                continue
            lo, hi = self.model.actuator_ctrlrange[i]
            self.target[i] = float(np.clip(value, lo, hi))
        return unknown

    def set_strength(self, player: int, strength: dict[str, float]) -> None:
        """育成の結果（部位ごとの配点）を関節の力・すり足の強さ・パンチの勢いに反映する。"""
        m = self.model
        for group, points in strength.items():
            f = strength_factor(points)
            if group == "legs":
                self.leg_factor[player] = f
            elif group in ("right_arm", "left_arm"):
                self.arm_factor[player][group[0]] = f
            for name in GROUPS[group]:
                i = self.act[player][name]
                kp, kv = self.base["kp"][i] * f, self.base["kv"][i] * f
                m.actuator_gainprm[i, 0] = kp
                m.actuator_biasprm[i, 1] = -kp
                m.actuator_biasprm[i, 2] = -kv
                m.actuator_forcerange[i] = self.base["force"][i] * f

    # --- 物理を進める ---------------------------------------------------------
    def step(self, dt: float = 1 / 60) -> None:
        """物理を dt 秒ぶん進める（内部は 0.002 秒刻み。端数は次の呼び出しに持ち越す）。"""
        m, d = self.model, self.data
        self._target_time += dt
        h = m.opt.timestep
        while d.time < self._target_time - 1e-9:
            d.ctrl[:] += np.clip(self.target - d.ctrl, -self.rate * h, self.rate * h)
            self._apply_forces()
            mujoco.mj_step(m, d)
            self._detect_hits()
        self._judge()

    def _apply_forces(self) -> None:
        """補助、向き合う力、すり足、パンチの勢いを xfrc_applied にまとめてかける。"""
        m, d = self.model, self.data
        d.xfrc_applied[:] = self.external
        for p, b in enumerate(self.pelvis):
            staggering = d.time < self._stagger_until[p]
            # 吹き飛んでいる間はすり足をしない（自分で相手へ寄る力が、飛ぶのを空中で止めてしまうため）
            dashing = d.time < self.brake_until[p] and not self.fallen[p] and not staggering
            moving = ((abs(self.move[p]) > 0.05 or abs(self.side[p]) > 0.05) and not self.fallen[p] and not staggering) or dashing
            # 相手を追っていて急に足を止めたとき（相手が倒れたなど）は、すり足のまま滑って止まる
            v_root = d.qvel[self.root_dof[p]:self.root_dof[p] + 2]
            if not moving and not self.fallen[p] and not staggering and np.hypot(*v_root) > COAST_SPEED:
                moving = True
            m.geom_friction[self.feet[p], 0] = MOVE_FRICTION if moving else FOOT_FRICTION
            if self.fallen[p]:
                self._get_up(p)
                continue
            R = d.xmat[b].reshape(3, 3)
            up = R[:, 2]
            w = d.cvel[b, :3]
            # 起き上がる補助: 35° 以上傾いたらやめ、そのまま倒れるに任せる。ダメージが残っていると弱まる
            self.damage[p] = max(0.0, self.damage[p] - DAMAGE_RECOVERY * m.opt.timestep)
            bal = self.balance * max(DAMAGE_FLOOR, 1.0 - DAMAGE_EFFECT * self.damage[p])
            give_up = 35.0
            if self.winner == p or d.time < self._steady_until[p]:
                # 勝ったほう（相手に引っぱられて一緒に倒れるのを防ぐ）と、起き上がった直後は強く支える
                bal, give_up = self.balance * 3.0, 70.0
            if self.balance > 0 and not staggering and up[2] > np.cos(np.radians(give_up)):
                err = np.array([up[1], -up[0], 0.0])   # up × (0, 0, 1)
                tau = bal * (600.0 * err - 60.0 * np.array([w[0], w[1], 0.0]))
                limit = 150.0 * bal * min(self.leg_factor[p], 1.5)
                norm = np.linalg.norm(tau)
                if norm > limit:
                    tau *= limit / norm
                d.xfrc_applied[b, 3:6] += tau
            # 向き合う: 腰の前（x 軸）を相手の腰へ向ける
            ahead = self._ahead(p)
            heading = np.array([R[0, 0], R[1, 0]])
            if np.linalg.norm(heading) > 1e-6:
                heading /= np.linalg.norm(heading)
                yaw_err = np.arctan2(heading[0] * ahead[1] - heading[1] * ahead[0], heading @ ahead)
                d.xfrc_applied[b, 5] += np.clip(TURN_GAIN * yaw_err - TURN_DAMP * w[2], -TURN_LIMIT, TURN_LIMIT)
            # 踏み込み: 決まった速さで一気に滑り、終わったら止まる
            if dashing:
                v = d.qvel[self.root_dof[p]:self.root_dof[p] + 2]
                want = self.dash_vel[p] if d.time < self.dash_until[p] else np.zeros(2)
                f = (want - v) / 0.04 * self.mass_total[p]
                n = np.linalg.norm(f)
                if n > DASH_FORCE:
                    f *= DASH_FORCE / n
                d.xfrc_applied[self.bodies[p], :3] += np.outer(self.mass_frac[p], [f[0], f[1], 0.0])
            # すり足: 体の各部に重さに比例した力をかけて、前のめりにならずに滑らせる
            elif moving:
                v = d.qvel[self.root_dof[p]:self.root_dof[p] + 2]
                leftward = np.array([-ahead[1], ahead[0]])
                force = np.zeros(3)
                for direction, cmd, speed in ((ahead, self.move[p], MOVE_SPEED), (leftward, self.side[p], SIDE_SPEED)):
                    v_err = cmd * speed - v @ direction
                    total = float(np.clip(v_err / 0.15, -1.0, 1.0)) * MOVE_FORCE * self.leg_power[p]
                    force[:2] += direction * total
                d.xfrc_applied[self.bodies[p], :3] += np.outer(self.mass_frac[p], force)
        # パンチの勢い
        alive = []
        for body, force, torque, until in self._pushes:
            if d.time < until:
                d.xfrc_applied[body, :3] += force
                d.xfrc_applied[body, 3:6] += torque
                alive.append((body, force, torque, until))
        self._pushes = alive

    def _launch(self, p: int, direction: np.ndarray, k: float) -> None:
        """体ごと direction（水平の単位ベクトル）へ浮かせて飛ばし、のけぞらせる。k は当たりの強さ。

        自由関節（腰）の速さを変えると、つながった体全体が同じだけ速くなる。重いほど飛ばない。
        """
        d = self.data
        k *= BASE_MASS / self.mass_total[p]
        r = self.root_dof[p]
        up = LAUNCH_UP * np.sqrt(min(k, 1.0))
        d.qvel[r:r + 3] += np.array([direction[0] * LAUNCH_SPEED * k, direction[1] * LAUNCH_SPEED * k, up])
        axis = np.cross([0.0, 0.0, 1.0], direction)        # 上が飛ぶ向きへ倒れる回転の軸
        R = d.xmat[self.pelvis[p]].reshape(3, 3)
        d.qvel[r + 3:r + 6] += R.T @ (axis * LAUNCH_SPIN * k)   # 自由関節の回転の速さは腰の向きで表す
        if k > 0.25:
            self._stagger_until[p] = max(self._stagger_until[p], d.time + STAGGER_TIME * min(1.0, k))
            self.dash_until[p] = self.brake_until[p] = 0.0   # 踏み込みの途中でも、飛ばされたらやめる

    def dash(self, p: int, velocity: np.ndarray, duration: float) -> None:
        """velocity（水平、m/秒）で duration 秒だけ一気に滑り、そのあと止まる。パンチやキックの前に相手へ詰める。"""
        t = self.data.time
        self.dash_vel[p] = np.asarray(velocity, dtype=float)[:2]
        self.dash_until[p] = t + duration
        self.brake_until[p] = t + duration + DASH_BRAKE

    def respawn(self, p: int) -> None:
        """土俵から落ちたロボットを、土俵の上（相手と反対側）へ立たせて戻す。関節は今の指令の角度にする。"""
        m, d = self.model, self.data
        q = 1 - p if self.n == 2 else None
        other = d.xpos[self.pelvis[q]][:2] if q is not None and not self.out[q] else np.zeros(2)
        if np.linalg.norm(other) > 0.3:
            spot = -other / np.linalg.norm(other) * RESPAWN_FROM_CENTER
        else:
            spot = np.array([-RESPAWN_FROM_CENTER if p == 0 else RESPAWN_FROM_CENTER, 0.0])
        face = other - spot
        yaw = float(np.arctan2(face[1], face[0]))
        root = m.body_jntadr[self.pelvis[p]]
        a = m.jnt_qposadr[root]
        d.qpos[a:a + 3] = [spot[0], spot[1], 0.99]
        d.qpos[a + 3:a + 7] = [np.cos(yaw / 2), 0.0, 0.0, np.sin(yaw / 2)]
        bodies = set(self.bodies[p].tolist())
        for j in range(m.njnt):
            if m.jnt_bodyid[j] in bodies:
                dof = m.jnt_dofadr[j]
                n = 6 if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE else 1
                d.qvel[dof:dof + n] = 0.0
        for i in self.act[p].values():
            d.qpos[m.jnt_qposadr[m.actuator_trnid[i, 0]]] = d.ctrl[i] = self.target[i]
        self._pushes = [x for x in self._pushes if x[0] not in bodies]
        self.out[p] = self.fallen[p] = False
        self._out_at[p] = self._fallen_at[p] = self._tilted_at[p] = None
        self._stagger_until[p] = 0.0
        self._steady_until[p] = d.time + STEADY_TIME
        self.damage[p] = 0.0
        self.respawns[p] += 1
        mujoco.mj_forward(m, d)

    def _get_up(self, p: int) -> None:
        """倒れて GET_UP_DELAY 秒たったら、腰を吊り上げて立たせ直す（ゲームのための演出）。"""
        if not self.recover or self._fallen_at[p] is None or self.out[p]:
            return
        m, d = self.model, self.data
        t = d.time - self._fallen_at[p] - GET_UP_DELAY
        if t < 0:
            self._getup_xy[p] = None
            return
        b = self.pelvis[p]
        if self._getup_xy[p] is None:
            self._getup_xy[p] = d.xpos[b][:2].copy()   # 倒れたところで立つ
        w = min(1.0, t / GET_UP_TIME)
        R = d.xmat[b].reshape(3, 3)
        up = R[:, 2]
        vel = d.cvel[b]
        # 吊り上げる力: 体重を支え、立ったときの腰の高さ 0.97 m へ近づける
        z_err = 0.97 - d.xpos[b][2]
        lift = self.mass_total[p] * 9.81 * w + w * (2000.0 * z_err - 300.0 * vel[5])
        d.xfrc_applied[b, 2] += max(0.0, lift)
        # まっすぐ立つ向きへ回す
        err = np.array([up[1], -up[0], 0.0])   # up × (0, 0, 1)
        tau = w * (1500.0 * err - 150.0 * np.array([vel[0], vel[1], 0.0]))
        d.xfrc_applied[b, 3:5] += tau[:2]
        # 横の動きを止め、倒れたところに留める（体の各部へ重さに比例して配る。起き上がりながら滑っていかないように）
        r = self.root_dof[p]
        acc = 40.0 * (self._getup_xy[p] - d.xpos[b][:2]) - 12.0 * d.qvel[r:r + 2]
        f = w * self.mass_total[p] * acc
        d.xfrc_applied[self.bodies[p], :2] += np.outer(self.mass_frac[p], f)

    def guarding(self, p: int, part: str = "", geom: int = -1) -> bool:
        """p が、当たった側の腕で受けの構えをしているか（腕を前へ上げ、肘を曲げている）。
        構えていない腕（下ろした腕、突き出したパンチの腕）に当たったときは、受けたとみなさない。"""
        if geom in self.fists:
            sides = [self.fists[geom][1]]
        elif part[:2] in ("l_", "r_"):
            sides = [part[0]]
        else:
            sides = ["l", "r"]
        for side in sides:
            pitch = self.target[self.act[p][f"{side}_shoulder_pitch"]]
            elbow = self.target[self.act[p][f"{side}_elbow"]]
            hand = -np.cos(pitch) - 0.9 * np.cos(pitch + elbow)   # 肩から見た手首の高さ（上腕の長さを 1、前腕を 0.9 とする）
            if hand > GUARD_HAND and elbow > GUARD_ELBOW:
                return True
        return False

    def _ahead(self, p: int) -> np.ndarray:
        """p から見た「前」（相手の腰の方向。相手がいなければ腰の向き）。水平の単位ベクトル。"""
        d = self.data
        if self.n >= 2:
            q = 1 - p if self.n == 2 else min((i for i in range(self.n) if i != p),
                                              key=lambda i: np.linalg.norm(d.xpos[self.pelvis[i]] - d.xpos[self.pelvis[p]]))
            v = d.xpos[self.pelvis[q]][:2] - d.xpos[self.pelvis[p]][:2]
        else:
            v = d.xmat[self.pelvis[p]].reshape(3, 3)[:2, 0].copy()
        n = np.linalg.norm(v)
        return v / n if n > 1e-6 else np.array([1.0, 0.0])

    def _detect_hits(self) -> None:
        """こぶしが相手の体に当たったら、こぶしの速さに応じて相手を押す。"""
        m, d = self.model, self.data
        vel = np.zeros(6)
        for c in d.contact[: d.ncon]:
            for fist, other in ((c.geom1, c.geom2), (c.geom2, c.geom1)):
                if other not in self.owner:
                    continue
                if fist in self.fists:
                    attacker, side = self.fists[fist]
                    kind = "fist"
                elif fist in self.kick_feet and self.kicking[self.kick_feet[fist][0]]:
                    attacker, side = self.kick_feet[fist]
                    kind = "foot"
                else:
                    continue
                defender = self.owner[other]
                if defender == attacker or d.time - self._last_hit[fist] < PUNCH_COOLDOWN:
                    continue
                # 吹き飛んでいる・倒れている側の手足は打撃にしない（飛ばされた勢いで相手に当たっただけのため）
                if self.fallen[attacker] or d.time < self._stagger_until[attacker]:
                    continue
                mujoco.mj_objectVelocity(m, d, mujoco.mjtObj.mjOBJ_GEOM, fist, vel, 0)
                # 強さは、体に対するこぶし（足）の速さで決める（踏み込みの勢いで、筋肉量の差が消えないように）
                body_v = d.qvel[self.root_dof[attacker]:self.root_dof[attacker] + 3]
                speed = float(np.linalg.norm(vel[3:] - body_v))
                if speed < PUNCH_MIN_SPEED:
                    continue
                self._last_hit[fist] = d.time
                if d.time < self.dash_until[attacker]:   # 当たったら踏み込みをやめて止まる
                    self.dash_until[attacker] = d.time
                    self.brake_until[attacker] = d.time + DASH_BRAKE
                body = m.geom_bodyid[other]
                part = m.body(body).name[len(f"p{defender}_"):]
                blocked = (part.endswith(ARM_BODIES) or other in self.fists) and self.guarding(defender, part, other)
                aim = self.aim[attacker].get((kind, side))
                if aim is not None:
                    # 押す向き: 相手の方を、人の手（足）の向きだけ回した向き（左へ打てば、相手は左へ飛ぶ）
                    ahead = self._ahead(attacker)
                    ca, sa = np.cos(aim), np.sin(aim)
                    direction = np.array([ahead[0] * ca - ahead[1] * sa, ahead[0] * sa + ahead[1] * ca, 0.0])
                else:
                    # 押す向き: こぶしの動く向きと「攻める側から見た前」を半分ずつ（横へそれすぎないように）
                    fist_dir = np.array([vel[3], vel[4], 0.0])
                    n = np.linalg.norm(fist_dir)
                    fist_dir = fist_dir / n if n > 1e-6 else np.zeros(3)
                    direction = fist_dir + np.array([*self._ahead(attacker), 0.0])
                    direction /= max(np.linalg.norm(direction), 1e-6)
                muscle = self.arm_power[attacker][side] if kind == "fist" else KICK_FACTOR * self.leg_power[attacker]
                power = muscle * float(np.clip(speed / 3.0, 0.3, 1.5))
                impulse = PUNCH_IMPULSE * min(power, LAUNCH_MAX) * (BLOCK_FACTOR if blocked else 1.0)
                force = direction * impulse / PUNCH_TIME
                torque = np.cross(c.pos - d.xipos[body], force)
                self._pushes.append((body, force, torque, d.time + PUNCH_TIME))
                if not blocked:
                    self.hits[attacker] += 1
                    self.damage[defender] += DAMAGE_PER_HIT * power
                k = min(power, LAUNCH_MAX) * (BLOCK_FACTOR if blocked else 1.0)
                if kind == "foot":
                    k *= LAUNCH_KICK
                if self.fallen[defender]:
                    k *= LAUNCH_DOWNED
                self._launch(defender, direction, k)
                self.events.append({"time": round(float(d.time), 3), "attacker": attacker, "defender": defender,
                                    "fist": side, "kind": kind, "geom": int(other), "pos": c.pos.round(3).tolist(),
                                    "power": round(power, 3), "part": part, "blocked": blocked,
                                    "speed": round(speed, 2), "impulse": round(impulse, 1)})

    def _judge(self) -> None:
        d = self.data
        for p in range(self.n):
            b = self.pelvis[p]
            up = d.xmat[b].reshape(3, 3)[:, 2]
            if not self.fallen[p] and (d.geom_xpos[self.head[p]][2] < 0.9 or up[2] < np.cos(np.radians(60))):
                self.fallen[p] = True
                self._fallen_at[p] = d.time
            elif self.fallen[p] and self.recover and up[2] > np.cos(np.radians(8)) and d.xpos[b][2] > 0.9:
                self.fallen[p] = False   # 起き上がった
                self._fallen_at[p] = None
                self._steady_until[p] = d.time + STEADY_TIME
            # 倒れてはいないが、傾いたまま（何かにもたれる・片ひざをつく）動けなくなったら、倒れたとみなして起こす
            tilted = up[2] < np.cos(np.radians(25)) or d.geom_xpos[self.head[p]][2] < 1.3 - 0.5 * self.crouch[p]
            if self.fallen[p] or not tilted or d.time < self._stagger_until[p]:
                self._tilted_at[p] = None
            elif self._tilted_at[p] is None:
                self._tilted_at[p] = d.time
            elif self.recover and d.time - self._tilted_at[p] > STUCK_TIME:
                self.fallen[p] = True
                self._fallen_at[p] = d.time - GET_UP_DELAY   # すぐ起こし始める
                self._tilted_at[p] = None
            if not self.out[p] and (outside_ring(*d.xpos[b][:2]) or d.xpos[b][2] < OFF_STAGE_Z):
                self.out[p] = True
                self._out_at[p] = d.time
            elif self.out[p] and self.recover and self._out_at[p] is not None \
                    and d.time - self._out_at[p] > RESPAWN_DELAY:
                self.respawn(p)
        # 勝ち負け（起き上がりありのときは決めない。決めると勝った側だけ倒れにくくなるため）
        if self.winner is None and self.n == 2 and not self.recover:
            lost = [self.fallen[p] or self.out[p] for p in range(2)]
            if lost[0] != lost[1]:
                self.winner = 1 if lost[0] else 0

    # --- 状態 ---------------------------------------------------------------
    def state(self) -> dict:
        d = self.data
        robots = []
        for p in range(self.n):
            b = self.pelvis[p]
            robots.append({
                "x": round(float(d.xpos[b][0]), 3),
                "y": round(float(d.xpos[b][1]), 3),
                "fallen": self.fallen[p],
                "out": self.out[p],
                "hits": self.hits[p],
                "damage": round(self.damage[p], 2),
            })
        return {"time": round(float(d.time), 3), "robots": robots, "winner": self.winner}

    def joint_angles(self, player: int) -> dict[str, float]:
        """いまの関節角度（ラジアン）。"""
        m, d = self.model, self.data
        out = {}
        for name, i in self.act[player].items():
            j = m.actuator_trnid[i, 0]
            out[name] = float(d.qpos[m.jnt_qposadr[j]])
        return out

    def touching(self) -> bool:
        """2体の体が触れているか。"""
        m, d = self.model, self.data
        for c in d.contact[: d.ncon]:
            b1, b2 = m.body_rootid[m.geom_bodyid[c.geom1]], m.body_rootid[m.geom_bodyid[c.geom2]]
            if b1 != b2 and b1 in self.pelvis and b2 in self.pelvis:
                return True
        return False
