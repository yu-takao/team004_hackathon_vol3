"""土台の学習：ランダムな体型の動物が、目標の点へ歩いていく。

対戦では目標の点を「相手の位置」に置き換える。
"""
import gymnasium as gym
import mujoco
import numpy as np

from creature import model_xml, random_spec, spec_vector

FRAME_SKIP = 5          # 1手 = 0.05秒
EP_STEPS = 400          # 20秒
OBS_DIM = 1 + 3 + 3 + 3 + 8 + 8 + 2 + 6


def quat_rot(q):
    m = np.zeros(9)
    mujoco.mju_quat2Mat(m, q)
    return m.reshape(3, 3)


class WalkEnv(gym.Env):
    def __init__(self, seed=0, fixed_spec=None):
        self.rng = np.random.default_rng(seed)
        self.fixed_spec = fixed_spec
        self.observation_space = gym.spaces.Box(-np.inf, np.inf, (OBS_DIM,), np.float32)
        self.action_space = gym.spaces.Box(-1, 1, (8,), np.float32)

    def _new_target(self):
        p = self.d.qpos[:2]
        a = self.rng.uniform(0, 2 * np.pi)
        self.target = p + self.rng.uniform(2.0, 4.0) * np.array([np.cos(a), np.sin(a)])

    def reset(self, seed=None, options=None):
        self.spec = self.fixed_spec or random_spec(self.rng)
        self.m = mujoco.MjModel.from_xml_string(model_xml([self.spec], [(0, 0)]))
        self.d = mujoco.MjData(self.m)
        mujoco.mj_forward(self.m, self.d)
        self.svec = spec_vector(self.spec)
        self.t = 0
        self._new_target()
        self.dist = np.linalg.norm(self.target - self.d.qpos[:2])
        return self._obs(), {}

    def _obs(self):
        d = self.d
        R = quat_rot(d.qpos[3:7])
        to = self.target - d.qpos[:2]
        local = R.T @ np.array([to[0], to[1], 0.0])
        return np.concatenate([
            [d.qpos[2]], R[2],                    # 高さ・上向きの軸（傾き）
            R.T @ d.qvel[:3], d.qvel[3:6] * 0.2,  # 体の向きで見た速度・回転
            d.qpos[7:15], d.qvel[6:14] * 0.1,     # 関節の角度・速さ
            local[:2] / max(np.linalg.norm(to), 1e-3),  # 目標の方向
            self.svec,
        ]).astype(np.float32)

    def step(self, a):
        self.d.ctrl[:] = np.clip(a, -1, 1)
        for _ in range(FRAME_SKIP):
            mujoco.mj_step(self.m, self.d)
        self.t += 1
        dist = np.linalg.norm(self.target - self.d.qpos[:2])
        r = (self.dist - dist) / (FRAME_SKIP * 0.01)  # 目標へ近づく速さ m/s
        self.dist = dist
        r -= 0.02 * float(np.square(a).sum())
        if dist < 0.5:
            r += 5.0
            self._new_target()
            self.dist = np.linalg.norm(self.target - self.d.qpos[:2])
        up = quat_rot(self.d.qpos[3:7])[2, 2]
        flipped = up < 0.0
        if flipped:
            r -= 10.0
        return self._obs(), float(r), bool(flipped), self.t >= EP_STEPS, {}
