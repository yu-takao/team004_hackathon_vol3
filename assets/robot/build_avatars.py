"""アヒルとニワトリのアバターを Blender で組み立て、glb に書き出す。

Blender の中で実行する（MCP なら exec(open(<このファイル>).read())）。
- 部品の名前は mock/robot_parts.json の 11 部品と、物理の足（foot_l・foot_r）。物体の原点は物理の部位の中心
  （sim/arena.py の PART_BODY。1コマの pos と同じ点）。形は物理の体の寸法（身長 約1.7 m）に合わせて伸ばす
- 腕と脚の部品には形のキー（シェイプキー）"muscle" を持たせる：0 = 貧弱、1 = 一点特化
  段階（貧弱・そこそこ・特化）と筋肉量の対応は assets/robot/muscle_look.json で決める
- 書き出し：assets/robot/duck.glb・assets/robot/chicken.glb
"""
import json
import math
import os

import bmesh
import bpy

REPO = os.environ.get("TEAM004_REPO", r"C:\Users\sj_yajima\mockdriven-template")
PARTS = json.load(open(os.path.join(REPO, "mock", "robot_parts.json"), encoding="utf-8"))["parts"]
OUT = os.path.join(REPO, "assets", "robot")

SEG = 32  # 周りの分割
MUSCLE_GAIN = 1.9  # 鍛えきったとき（muscle=1）の太り方の強さ。大きいほど極端
HEAD_SCALE = 1.6  # 絵に合わせて頭を大きく見せる（首の付け根を中心に拡大。物理の箱は変えない）
HEAD_PIVOT = (0.0, 0.0, 1.07)
TAU = 2 * math.pi

COLORS = {
    "skin": (0.80, 0.48, 0.30, 1),
    "shorts": (0.03, 0.03, 0.035, 1),
    "white": (0.95, 0.95, 0.93, 1),
    "black": (0.01, 0.01, 0.01, 1),
    "orange": (1.0, 0.38, 0.05, 1),
    "yellow": (1.0, 0.72, 0.08, 1),
    "red": (0.80, 0.03, 0.03, 1),
    "shirt_duck": (0.03, 0.10, 0.75, 1),
    "shirt_chicken": (0.50, 0.03, 0.05, 1),
}


def material(key):
    name = f"avatar_{key}"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = COLORS[key]
    bsdf.inputs["Roughness"].default_value = 0.35 if key in ("black", "white", "orange", "yellow", "red") else 0.6
    mat.diffuse_color = COLORS[key]
    return mat


# ---------------------------------------------------------------- 形の部品
class Builder:
    """頂点の並びを固定したまま、筋肉量 m（0〜1）ごとに位置だけ変えて作る。"""

    def __init__(self):
        self.verts, self.faces, self.mats = [], [], []

    def _grid(self, base, rings, seg, mat_of):
        ring = lambda i, j: base + 1 + (i - 1) * seg + (j % seg)
        last = base + 1 + (rings - 1) * seg
        for j in range(seg):
            self.faces.append((base, ring(1, j), ring(1, j + 1)))
            self.mats.append(mat_of(0.0))
        for i in range(1, rings - 1):
            for j in range(seg):
                self.faces.append((ring(i, j), ring(i + 1, j), ring(i + 1, j + 1), ring(i, j + 1)))
                self.mats.append(mat_of((i + 0.5) / rings))
        for j in range(seg):
            self.faces.append((ring(rings - 1, j + 1), ring(rings - 1, j), last))
            self.mats.append(mat_of(1.0))

    def tube(self, m, z_top, z_bot, center, radius, mat_of, rings=40, cap_top=0.03, cap_bot=0.03):
        """上から下への筒。radius(t, th, m) -> (前後の半径, 左右の半径)、center(t) -> (x, y)。
        両端は cap_* [m] の長さで丸く閉じる（関節が玉のようにつながって、くびれない）。
        輪は端ほど細かく並べる。"""
        base = len(self.verts)
        L = z_top - z_bot
        self.verts.append((*center(0.0), z_top))
        for i in range(1, rings):
            t = 0.5 - 0.5 * math.cos(math.pi * i / rings)
            z = z_top - L * t
            d_top, d_bot = L * t, L * (1 - t)
            e = 1.0
            if cap_top > 0 and d_top < cap_top:
                e = math.sqrt(max(0.0, 1 - (1 - d_top / cap_top) ** 2))
            if cap_bot > 0 and d_bot < cap_bot:
                e = min(e, math.sqrt(max(0.0, 1 - (1 - d_bot / cap_bot) ** 2)))
            cx, cy = center(t)
            for j in range(SEG):
                th = TAU * j / SEG
                rx, ry = radius(t, th, m)
                self.verts.append((cx + rx * e * math.cos(th), cy + ry * e * math.sin(th), z))
        self.verts.append((*center(1.0), z_bot))
        if m == 0:  # 面は最初の1回だけ作る
            self._grid(base, rings, SEG, mat_of)

    def blob(self, m, c, r, mat, rings=16, seg=None, rot_y=0.0, shape=None):
        """だ円体。c・r は筋肉量 m の関数でもよい。shape(x, y, z, rx, ry, rz) -> (x, y, z) で形を曲げる。
        rot_y は前後の傾き（ラジアン、正で前が下がる）。"""
        seg = seg or SEG
        cx, cy, cz = c(m) if callable(c) else c
        rx, ry, rz = r(m) if callable(r) else r
        base = len(self.verts)
        cr, sr = math.cos(rot_y), math.sin(rot_y)

        def put(x, y, z):
            if shape:
                x, y, z = shape(x, y, z, rx, ry, rz)
            x, z = x * cr + z * sr, -x * sr + z * cr
            self.verts.append((cx + x, cy + y, cz + z))

        put(0, 0, rz)
        for i in range(1, rings):
            phi = math.pi * i / rings
            for j in range(seg):
                th = TAU * j / seg
                put(rx * math.sin(phi) * math.cos(th), ry * math.sin(phi) * math.sin(th), rz * math.cos(phi))
        put(0, 0, -rz)
        if m == 0:
            self._grid(base, rings, seg, lambda t: mat)


def g(t, c, w):
    return math.exp(-(((t - c) / w) ** 2))


def facing(th, phi, k=2.0):
    """向き phi の側ほど 1。th=0 が前（+x）、pi/2 が左（+y）。"""
    return ((1 + math.cos(th - phi)) / 2) ** k


# ---------------------------------------------------------------- 部位ごとの形
def upper_arm(b, m, side):
    """side = +1（左）/ -1（右）。上は肩（三角筋）、前に力こぶ、後ろに三頭筋。"""
    out = side * math.pi / 2  # 体の外側の向き

    def radius(t, th, m):
        r = 0.033 + 0.010 * g(t, 0.12, 0.15) - 0.004 * t
        r += m * MUSCLE_GAIN * (0.030 * g(t, 0.15, 0.2) * (0.6 + 0.4 * facing(th, out, 1))  # 三角筋
                  + 0.022 * g(t, 0.55, 0.3) * facing(th, 0.0, 1)               # 力こぶ
                  + 0.018 * g(t, 0.45, 0.35) * facing(th, math.pi, 1)          # 三頭筋
                  + 0.034 * (1 - 0.35 * t))
        return r, r

    def center(t):
        return 0.0, side * (0.212 - 0.02 * (1 - t) ** 2 + 0.075 * m * g(t, 0.35, 0.6))

    b.tube(m, 1.05, 0.72, center, radius, lambda t: "skin", cap_top=0.045 + 0.07 * m, cap_bot=0.03 + 0.04 * m)


def lower_arm(b, m, side):
    out = side * math.pi / 2

    def radius(t, th, m):
        r = 0.030 * (1 - 0.3 * t) + 0.006 * g(t, 0.2, 0.2)
        r += m * MUSCLE_GAIN * (0.020 * g(t, 0.25, 0.3) * (0.6 + 0.4 * facing(th, out, 1)) + 0.030 * (1 - 0.45 * t))
        return r * 1.08, r

    def center(t):
        return 0.0, side * (0.22 + 0.07 * m * g(t, 0.2, 0.9))

    b.tube(m, 0.78, 0.49, center, radius, lambda t: "skin", cap_top=0.03 + 0.05 * m, cap_bot=0.025 + 0.02 * m)
    # こぶし（指の付け根を少し平らに）
    b.blob(m, lambda m: (0.015 * m, side * (0.22 + 0.05 * m), 0.465 - 0.02 * m),
           lambda m: (0.032 + 0.032 * m, 0.026 + 0.026 * m, 0.042 + 0.03 * m), "skin", rings=12, seg=24,
           shape=lambda x, y, z, rx, ry, rz: (x * (0.85 if x > 0 else 1.0), y, z))


def thigh(b, m, side):
    inner = -side * math.pi / 2

    def radius(t, th, m):
        r = 0.052 - 0.016 * t + 0.004 * g(t, 0.88, 0.1)
        bump = m * MUSCLE_GAIN * (0.025 * g(t, 0.4, 0.35) * facing(th, 0.0, 1)                      # 大腿四頭筋
                    + 0.015 * g(t, 0.75, 0.18) * facing(th, inner + side * 0.6, 1.5)  # 内側広筋（ひざの上）
                    + 0.012 * g(t, 0.4, 0.35) * facing(th, -inner, 1.5)                # 外側広筋
                    + 0.042 * (1 - 0.4 * t))
        return r + bump, r + bump * 0.85

    def center(t):
        return 0.0, side * (0.09 + 0.03 * m * g(t, 0.4, 0.6))

    b.tube(m, 0.58, 0.26, center, radius, lambda t: "shorts" if t < 0.22 else "skin",
           cap_top=0.05 + 0.03 * m, cap_bot=0.035 + 0.06 * m)


def shin(b, m, side):
    def radius(t, th, m):
        r = 0.034 - 0.014 * t + 0.010 * g(t, 0.3, 0.18) * facing(th, math.pi, 1.5)  # ふくらはぎ（細くても少し）
        r += m * MUSCLE_GAIN * (0.025 * g(t, 0.3, 0.25) * facing(th, math.pi, 1) + 0.026 * (1 - 0.6 * t))
        return r, r * 0.95

    b.tube(m, 0.30, 0.02, lambda t: (0.0, side * 0.09), radius, lambda t: "skin", cap_top=0.033 + 0.05 * m, cap_bot=0.022 + 0.015 * m)


def foot(b, m, side):
    """足（物理では別の体 foot_l・foot_r。足首で曲がる）。底を平らに、つま先を広く"""
    def shape(x, y, z, rx, ry, rz):
        u = (x / rx + 1) / 2
        return x, y * (0.8 + 0.35 * u), (z * 0.45 if z < 0 else z) - 0.004 * u

    b.blob(m, (0.045, side * 0.09, 0.024), lambda m: (0.08 + 0.015 * m, 0.036 + 0.012 * m, 0.026 + 0.004 * m),
           "skin", rings=12, seg=24, shape=shape)


def pelvis(b, m):
    def radius(t, th, m):
        rx = 0.085 + 0.012 * g(t, 0.7, 0.3) + 0.01 * g(t, 0.6, 0.3) * facing(th, math.pi, 2)
        ry = 0.13 + 0.02 * g(t, 0.75, 0.3)
        return rx, ry

    b.tube(m, 0.71, 0.52, lambda t: (0.0, 0.0), radius, lambda t: "shorts", cap_top=0.02, cap_bot=0.05)


def torso(b, m, shirt):
    def radius(t, th, m):
        # t=0 が肩（首の付け根）、t=1 が腰。肩幅が広く腰が細い逆三角形
        ry = 0.118 + 0.050 * g(t, 0.25, 0.24) + 0.012 * g(t, 1.0, 0.15)
        rx = (0.072 + 0.030 * g(t, 0.3, 0.16) * facing(th, 0.0, 2)      # 胸
              + 0.012 * g(t, 0.62, 0.22) * facing(th, 0.0, 2)           # 腹
              + 0.016 * g(t, 0.3, 0.25) * facing(th, math.pi, 2))       # 背中
        return rx, ry

    b.tube(m, 1.07, 0.66, lambda t: (0.0, 0.0), radius, lambda t: shirt, cap_top=0.07, cap_bot=0.04)
    # 首
    b.tube(m, 1.13, 1.02, lambda t: (0.0, 0.0), lambda t, th, m: (0.04, 0.04), lambda t: "skin",
           rings=8, cap_top=0.0, cap_bot=0.0)


def eyes(b, m, x, y, z):
    for s in (1, -1):
        b.blob(m, (x, s * y, z), (0.018, 0.014, 0.024), "black", rings=10, seg=16)
        b.blob(m, (x + 0.012, s * (y + 0.008), z + 0.01), (0.005, 0.004, 0.006), "white", rings=6, seg=8)


def duck_head(b, m):
    # 頭（白・まるい）
    b.blob(m, (-0.005, 0.0, 1.195), (0.098, 0.094, 0.108), "white", rings=28)

    # くちばし（平たく前へ長い。先ほど広く、少し反る）
    def bill(x, y, z, rx, ry, rz):
        u = (x / rx + 1) / 2
        return x, y * (0.75 + 0.45 * u), z + 0.014 * u * u

    b.blob(m, (0.125, 0.0, 1.14), (0.12, 0.072, 0.03), "orange", rings=16, rot_y=0.1, shape=bill)
    eyes(b, m, 0.055, 0.072, 1.225)


def chicken_head(b, m):
    b.blob(m, (-0.005, 0.0, 1.195), (0.10, 0.097, 0.108), "white", rings=28)
    # とさか（赤い玉を4つ）
    for x, z, r in ((0.05, 1.300, 0.028), (0.018, 1.322, 0.034), (-0.018, 1.322, 0.034), (-0.052, 1.300, 0.028)):
        b.blob(m, (x, 0.0, z), (r, 0.016, r * 1.15), "red", rings=12, seg=16)

    # くちばし（黄・とがる）
    def beak(x, y, z, rx, ry, rz):
        k = max(0.0, 1 - (x / rx + 1) / 2) ** 0.7 + 0.08
        return x, y * k, z * k

    b.blob(m, (0.11, 0.0, 1.17), (0.055, 0.04, 0.032), "yellow", rings=12, seg=16, rot_y=0.15, shape=beak)
    # 肉垂（赤・2つ）
    for s in (1, -1):
        b.blob(m, (0.085, s * 0.012, 1.11), (0.018, 0.014, 0.035), "red", rings=10, seg=16)
    eyes(b, m, 0.055, 0.074, 1.225)


SHAPES = {
    "pelvis": lambda b, m, kind: pelvis(b, m),
    "torso": lambda b, m, kind: torso(b, m, f"shirt_{kind}"),
    "head": lambda b, m, kind: (duck_head if kind == "duck" else chicken_head)(b, m),
    "upper_arm_l": lambda b, m, kind: upper_arm(b, m, 1),
    "upper_arm_r": lambda b, m, kind: upper_arm(b, m, -1),
    "lower_arm_l": lambda b, m, kind: lower_arm(b, m, 1),
    "lower_arm_r": lambda b, m, kind: lower_arm(b, m, -1),
    "thigh_l": lambda b, m, kind: thigh(b, m, 1),
    "thigh_r": lambda b, m, kind: thigh(b, m, -1),
    "shin_l": lambda b, m, kind: shin(b, m, 1),
    "shin_r": lambda b, m, kind: shin(b, m, -1),
    "foot_l": lambda b, m, kind: foot(b, m, 1),
    "foot_r": lambda b, m, kind: foot(b, m, -1),
}

# 物理の体（sim/robot.xml・sim/arena.py の PART_BODY）に合わせる。形は mock の寸法（身長 約1.2 m）で作り、部位ごとに
# 物理の体（身長 約1.7 m）へ伸ばす。(形の上の基準点, 物理の部位の中心, 縦の倍率, 横の倍率)。
# 物理の部位の中心 = 立ったときの、その部位の位置（1コマの pos と同じ点）。glb のノードの原点をここに置く
SIM = {
    "pelvis":      ((0.0, 0.0, 0.62),   (0.0, 0.0, 0.96),     1.2,  1.0),
    "torso":       ((0.0, 0.0, 0.86),   (0.005, 0.0, 1.24),   1.13, 1.0),
    "head":        ((0.0, 0.0, 1.19),   (0.01, 0.0, 1.62),    1.0,  1.0),
    "upper_arm_l": ((0.0, 0.22, 0.88),  (0.0, 0.21, 1.295),   1.08, 1.0),
    "lower_arm_l": ((0.0, 0.22, 0.62),  (0.0, 0.21, 0.975),   1.05, 1.0),
    "upper_arm_r": ((0.0, -0.22, 0.88), (0.0, -0.21, 1.295),  1.08, 1.0),
    "lower_arm_r": ((0.0, -0.22, 0.62), (0.0, -0.21, 0.975),  1.05, 1.0),
    "thigh_l":     ((0.0, 0.09, 0.42),  (0.0, 0.09, 0.73),    1.5,  1.12),
    "shin_l":      ((0.0, 0.09, 0.183), (0.0, 0.09, 0.317),   1.73, 1.12),
    "foot_l":      ((0.045, 0.09, 0.024), (0.06, 0.09, 0.02), 1.7,  1.3),
    "thigh_r":     ((0.0, -0.09, 0.42), (0.0, -0.09, 0.73),   1.5,  1.12),
    "shin_r":      ((0.0, -0.09, 0.183), (0.0, -0.09, 0.317), 1.73, 1.12),
    "foot_r":      ((0.045, -0.09, 0.024), (0.06, -0.09, 0.02), 1.7, 1.3),
}
GROUP = {n: PARTS[n]["group"] if n in PARTS else ("leg_l" if n.endswith("_l") else "leg_r") for n in SIM}


def to_local(name, verts):
    """形の座標 → 物理の部位の中心から見た座標"""
    (ax, ay, az), _, kz, kxy = SIM[name]
    return [((x - ax) * kxy, (y - ay) * kxy, (z - az) * kz) for x, y, z in verts]


# ---------------------------------------------------------------- 組み立て
def make_part(name, kind, coll):
    rest = SIM[name][1]
    has_muscle = GROUP[name] is not None
    b0 = Builder()
    SHAPES[name](b0, 0.0, kind)
    if name == "head":
        px, py, pz = HEAD_PIVOT
        b0.verts = [(px + (x - px) * HEAD_SCALE, py + (y - py) * HEAD_SCALE, pz + (z - pz) * HEAD_SCALE)
                    for x, y, z in b0.verts]
    verts0 = to_local(name, b0.verts)

    mesh = bpy.data.meshes.new(f"{kind}.{name}")
    mesh.from_pydata(verts0, [], b0.faces)
    keys = sorted(set(b0.mats))
    for k in keys:
        mesh.materials.append(material(k))
    for poly, mk in zip(mesh.polygons, b0.mats):
        poly.material_index = keys.index(mk)
        poly.use_smooth = True
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = rest
    coll.objects.link(obj)
    obj["part"] = name
    obj["group"] = GROUP[name] or ""

    if has_muscle:
        b1 = Builder()
        SHAPES[name](b1, 1.0, kind)
        assert len(b1.verts) == len(verts0)
        obj.shape_key_add(name="Basis", from_mix=False)
        key = obj.shape_key_add(name="muscle", from_mix=False)
        for i, co in enumerate(to_local(name, b1.verts)):
            key.data[i].co = co
        key.slider_min, key.slider_max = 0.0, 1.0
    return obj


def clear_avatar(kind):
    coll = bpy.data.collections.get(kind)
    if coll:
        for o in list(coll.objects):
            me = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
    else:
        coll = bpy.data.collections.new(kind)
        bpy.context.scene.collection.children.link(coll)
    return coll


def build(kind):
    coll = clear_avatar(kind)
    for name in SIM:
        make_part(name, kind, coll)
    return coll


def export(kind, coll):
    """部品の名前のまま glb に書き出す（Blender では名前が重なれないので、1体ずつ）。"""
    bpy.ops.object.select_all(action="DESELECT")
    for o in coll.objects:
        o.select_set(True)
    path = os.path.join(OUT, f"{kind}.glb")
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_morph=True, export_apply=False,
                              export_extras=True)
    return path


def rename_for_view(kind, coll, offset_y):
    """書き出しの後、2体を並べて見られるように名前に前置きを付けてずらす。"""
    for o in coll.objects:
        o.name = f"{kind}.{o['part']}"
        o.location.y += offset_y


def set_muscle(kind, groups):
    """見た目の確認用：groups = {"arm_l": 0〜1, ...}"""
    for o in bpy.data.collections[kind].objects:
        sk = o.data.shape_keys
        if sk and "muscle" in sk.key_blocks:
            sk.key_blocks["muscle"].value = groups.get(o["group"], 0.0)


def main():
    for o in list(bpy.data.objects):  # 最初の Cube は消す
        if o.name == "Cube":
            bpy.data.objects.remove(o, do_unlink=True)
    paths = []
    for kind, dy in (("duck", 0.45), ("chicken", -0.45)):
        coll = build(kind)
        paths.append(export(kind, coll))
        rename_for_view(kind, coll, dy)
    print("exported:", paths)


if __name__ == "__main__":
    main()
