"""ランダムな動物（4本足）の体を、数値の設計図から MuJoCo の MJCF に組み立てる。

骨組みは固定（胴1つ＋足4本、各足は付け根の横振りとひざの2関節）。
ガチャで変えるのは、胴の大きさ・足の長さ・太さ・重さだけ。
"""
import numpy as np

# 設計図の値の幅（ガチャはこの中から選ぶ）
RANGES = {
    "torso_r": (0.18, 0.34),   # 胴の半径 m
    "torso_len": (1.0, 1.8),   # 胴の前後の伸び（半径に対する比）
    "thigh": (0.18, 0.40),     # 太もも m
    "shin": (0.30, 0.75),      # すね m
    "leg_r": (0.05, 0.10),     # 足の太さ m
    "density": (3.0, 8.0),     # 密度（重さ）
}
KEYS = list(RANGES)


def random_spec(rng):
    return {k: float(rng.uniform(*v)) for k, v in RANGES.items()}


def spec_vector(spec):
    """設計図を -1〜1 に並べ直した値（方策に体型を教えるため）。"""
    out = []
    for k in KEYS:
        lo, hi = RANGES[k]
        out.append(2 * (spec[k] - lo) / (hi - lo) - 1)
    return np.array(out, dtype=np.float32)


def body_xml(spec, name, pos, rgba="0.9 0.5 0.2 1"):
    r, ln = spec["torso_r"], spec["torso_len"]
    th, sh, lr, dens = spec["thigh"], spec["shin"], spec["leg_r"], spec["density"]
    z = sh * 0.8 + r
    legs = []
    for i, ang in enumerate([45, 135, 225, 315]):
        a = np.radians(ang)
        ax, ay = np.cos(a) * r * ln * 0.9, np.sin(a) * r * 0.9
        dx, dy = np.cos(a), np.sin(a)
        legs.append(f"""
      <body name="{name}_hip{i}" pos="{ax:.3f} {ay:.3f} 0">
        <joint name="{name}_hipj{i}" type="hinge" axis="0 0 1" range="-35 35"/>
        <geom type="capsule" fromto="0 0 0 {dx*th:.3f} {dy*th:.3f} 0" size="{lr:.3f}" rgba="{rgba}"/>
        <body pos="{dx*th:.3f} {dy*th:.3f} 0">
          <joint name="{name}_knee{i}" type="hinge" axis="{-dy:.3f} {dx:.3f} 0" range="-45 45"/>
          <geom type="capsule" fromto="0 0 0 {dx*sh*0.5:.3f} {dy*sh*0.5:.3f} {-sh*0.85:.3f}" size="{lr*0.85:.3f}" rgba="{rgba}"/>
        </body>
      </body>""")
    return f"""
    <body name="{name}" pos="{pos[0]} {pos[1]} {z:.3f}">
      <freejoint name="{name}_root"/>
      <geom name="{name}_torso" type="ellipsoid" size="{r*ln:.3f} {r:.3f} {r*0.8:.3f}" density="{dens:.2f}" rgba="{rgba}"/>
      {''.join(legs)}
    </body>""", [f"{name}_hipj{i}" for i in range(4)] + [f"{name}_knee{i}" for i in range(4)]


def model_xml(specs, positions, ring=None):
    """specs の動物を positions に置いた世界。ring を与えると土俵の縁を描く。"""
    bodies, acts = [], []
    for k, (s, p) in enumerate(zip(specs, positions)):
        b, joints = body_xml(s, f"a{k}", p, rgba=["0.95 0.55 0.2 1", "0.3 0.6 0.95 1"][k % 2])
        bodies.append(b)
        gear = 25 * (s["torso_r"] / 0.25) ** 2  # 大きい体ほど力も強い
        acts += [f'<motor joint="{j}" gear="{gear:.1f}" ctrlrange="-1 1"/>' for j in joints]
    return f"""
<mujoco>
  <option timestep="0.01"/>
  <default>
    <joint armature="0.5" damping="1" limited="true"/>
    <geom condim="3" density="5" friction="1 0.5 0.5" margin="0.01"/>
  </default>
  <worldbody>
    <light pos="0 0 6" dir="0 0 -1"/>
    <geom name="floor" type="plane" size="30 30 0.1" rgba="0.75 0.7 0.6 1"/>
    {''.join(bodies)}
  </worldbody>
  <actuator>{''.join(acts)}</actuator>
</mujoco>"""
