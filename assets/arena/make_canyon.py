"""対戦の舞台を Blender で作る：深い谷の真ん中にそびえる岩の柱と、その上の八角形の土俵（佐藤さん）。

できるもの（このフォルダー）:
  canyon.glb    画面（src/game/scene.ts）で読む全部の形。色は材質の色、面ごとに角ばった見た目（ローポリ）
  pillar.obj    MuJoCo で見た目に使う、岩の柱だけ

形:
  - 土俵: 八角形の砂の台（z=0 が立つ面）と、縁の赤と緑のブロック。寸法は sim/ring.py と同じ
  - 岩の柱: 台の下から谷の底（z=-42）まで。下へ行くほど少し太く、面ごとに角ばる
  - 谷の両側の崖: 段になった岩の塊。奥の段の上は草地
  - 遠くの山（青）と丘（緑）、雲

当たり判定は sim/sumo.py が sim/ring.py から作る。ここで作るのは見た目だけ。

実行（画面なし）:
  blender.exe --background --factory-startup --python make_canyon.py
"""
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "sim"))
import ring  # noqa: E402  sim/ring.py（土俵の寸法）

rng = random.Random(4)


# --- 色（sRGB の16進 → glTF の線形の色） ----------------------------------------
def lin(hex_color):
    c = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92 for v in c) + (1.0,)


PALETTE = {
    "sand": "#f5c88c", "rim_red": "#ec6a4e", "rim_green": "#6fae8f",
    "rock": "#e08458", "rock_dark": "#b8645a", "cliff": "#d9805c", "cliff_top": "#f0a068",
    "grass": "#72b84c", "grass_dark": "#4a9a5c", "hill": "#4f9e5e",
    "mountain": "#4f86c9", "mountain_far": "#76a5dc", "cloud": "#ffffff", "floor": "#28508f",
}
MATS = {}
for name, hx in PALETTE.items():
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = lin(hx)
    bsdf.inputs["Roughness"].default_value = 0.95
    bsdf.inputs["Metallic"].default_value = 0.0
    if name == "cloud":
        bsdf.inputs["Emission Color"].default_value = lin("#ffffff")
        bsdf.inputs["Emission Strength"].default_value = 0.6
    MATS[name] = m


# --- 形を作る道具 -------------------------------------------------------------
class Builder:
    """1つのメッシュに、材質ごとの面を足していく。"""

    def __init__(self, name):
        self.name = name
        self.bm = bmesh.new()
        self.mats = []

    def mat(self, key):
        if key not in self.mats:
            self.mats.append(key)
        return self.mats.index(key)

    def face(self, pts, key):
        vs = [self.bm.verts.new(p) for p in pts]
        f = self.bm.faces.new(vs)
        f.material_index = self.mat(key)
        return f

    def column(self, rings, key, top_key=None, bottom=True, band_keys=None):
        """高さごとの多角形（rings: [(z, [(x, y), ...]), ...]、上から下へ）をつないだ柱。上面はふさぐ。"""
        n = len(rings[0][1])
        layers = [[self.bm.verts.new((x, y, z)) for x, y in pts] for z, pts in rings]
        for li, (a, b) in enumerate(zip(layers, layers[1:])):
            k = band_keys[li % len(band_keys)] if band_keys else key
            for i in range(n):
                j = (i + 1) % n
                f = self.bm.faces.new((a[i], b[i], b[j], a[j]))
                f.material_index = self.mat(k)
        f = self.bm.faces.new(layers[0])
        f.material_index = self.mat(top_key or key)
        if bottom:
            f = self.bm.faces.new(list(reversed(layers[-1])))
            f.material_index = self.mat(key)

    def done(self):
        bm = self.bm
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(self.name)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = False   # 面ごとに角ばった見た目
        for key in self.mats:
            me.materials.append(MATS[key])
        ob = bpy.data.objects.new(self.name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def jitter_poly(cx, cy, rx, ry, n, jit, rot=0.0):
    pts = []
    for i in range(n):
        a = rot + 2 * math.pi * i / n + rng.uniform(-0.25, 0.25) * 2 * math.pi / n
        s = 1 + rng.uniform(-jit, jit)
        pts.append((cx + rx * s * math.cos(a), cy + ry * s * math.sin(a)))
    return pts


def scale_poly(pts, cx, cy, s, jit=0.0):
    return [(cx + (x - cx) * s * (1 + rng.uniform(-jit, jit)), cy + (y - cy) * s * (1 + rng.uniform(-jit, jit)))
            for x, y in pts]


# --- 土俵 -------------------------------------------------------------------
def build_ring():
    b = Builder("ring")
    sand = ring.octagon(ring.SAND_APOTHEM)
    outer = ring.octagon(ring.OUTER_APOTHEM)
    z0 = -ring.SLAB_DEPTH
    # 砂の面
    b.face([(x, y, 0.0) for x, y in sand], "sand")
    # 縁のブロック（台形の箱）
    for blk in ring.rim_blocks():
        key = "rim_red" if blk["color"] == 0 else "rim_green"
        q = blk["quad"]
        top = [(x, y, ring.RIM_HEIGHT) for x, y in q]
        bot = [(x, y, z0) for x, y in q]
        b.face(top, key)
        for i in range(4):
            j = (i + 1) % 4
            b.face([top[j], top[i], bot[i], bot[j]], key)
    # 砂の下の厚み（縁の内側の壁は縁のブロックがふさぐ）
    b.face([(x, y, z0) for x, y in reversed(outer)], "rock")
    return b.done()


def build_pillar():
    """台の下から谷の底までの岩の柱。上は八角形にそろえ、下へ行くほど太く、ゆがませる。"""
    b = Builder("pillar")
    top = ring.octagon(ring.OUTER_APOTHEM + 0.02)
    heights = [-ring.SLAB_DEPTH, -1.4, -3.2, -6.0, -10.0, -15.0, -22.0, -31.0, ring.CANYON_FLOOR - 1]
    grow = [1.0, 1.05, 1.0, 1.1, 1.18, 1.25, 1.36, 1.5, 1.7]
    rings = []
    for z, s in zip(heights, grow):
        if z == heights[0]:
            pts = top
        else:
            pts = [(x * s * (1 + rng.uniform(-0.09, 0.09)), y * s * (1 + rng.uniform(-0.09, 0.09))) for x, y in top]
        rings.append((z, pts))
    b.column(rings, "rock", band_keys=["rock", "rock", "rock_dark"])
    return b.done()


# --- 谷の崖 -------------------------------------------------------------------
def mesa(b, cx, cy, rx, ry, top_z, grass, n=7):
    """平らな上面の岩の塊。高さごとに少しずつゆがませ、谷の底まで伸ばす。"""
    base = jitter_poly(cx, cy, rx, ry, n, 0.18, rot=rng.uniform(0, math.pi))
    heights = [top_z, top_z - 2.5, top_z - 6, top_z - 11, top_z - 18, top_z - 27, ring.CANYON_FLOOR - 1]
    rings = [(z, scale_poly(base, cx, cy, 1 + 0.04 * i, 0.05)) for i, z in enumerate(heights)]
    b.column(rings, "cliff", top_key="cliff_top", bottom=False, band_keys=["cliff", "cliff", "rock_dark"])
    if grass:
        cap = scale_poly(base, cx, cy, 0.97)
        b.column([(top_z + 0.35, cap), (top_z - 0.05, cap)], "grass_dark", top_key="grass")


def build_cliffs():
    b = Builder("cliffs")
    for side in (-1, 1):
        y = -30.0
        while y < 95:
            depth = max(0.0, y) * 0.04
            # 谷に近い段（土俵より低い、上は岩）
            mesa(b, side * (22.0 + depth + rng.uniform(0, 2.5)), y, rng.uniform(3.5, 5.0), rng.uniform(4.5, 7.0),
                 rng.uniform(-6.0, -2.0), grass=False)
            # 奥の段（土俵より少し高い、上は草地）
            mesa(b, side * (31.0 + depth + rng.uniform(0, 3.0)), y + rng.uniform(-3, 3), rng.uniform(5.0, 7.5),
                 rng.uniform(6.0, 9.0), rng.uniform(0.0, 2.5), grass=True)
            y += rng.uniform(8.0, 11.0)
    # 崖の外の草原（谷の両側）
    for side in (-1, 1):
        x0, x1 = side * 36.0, side * 420.0
        lo, hi = min(x0, x1), max(x0, x1)
        top = [(lo, -60, 1.5), (hi, -60, 1.5), (hi, 420, 1.5), (lo, 420, 1.5)]
        b.face(top, "grass")
    # 谷の底
    b.face([(-60, -60, ring.CANYON_FLOOR), (60, -60, ring.CANYON_FLOOR), (60, 420, ring.CANYON_FLOOR),
            (-60, 420, ring.CANYON_FLOOR)], "floor")
    return b.done()


# --- 遠くの景色 --------------------------------------------------------------
def peak(b, cx, cy, r, h, key, n=6):
    base = jitter_poly(cx, cy, r, r * rng.uniform(0.7, 1.0), n, 0.2, rot=rng.uniform(0, math.pi))
    tip = (cx + rng.uniform(-0.2, 0.2) * r, cy + rng.uniform(-0.2, 0.2) * r, h)
    for i in range(n):
        j = (i + 1) % n
        b.face([(*base[i], 0.0), (*base[j], 0.0), tip], key)


def build_far():
    b = Builder("far")
    # 青い山並み（谷の奥と左右の遠く）
    for i in range(46):
        a = math.radians(rng.uniform(15, 165))
        d = rng.uniform(170, 260)
        far = d > 215
        peak(b, d * math.cos(a), d * math.sin(a) + 20, rng.uniform(30, 55), rng.uniform(10, 22),
             "mountain_far" if far else "mountain")
    # 緑の丘（草原の上）
    for i in range(26):
        side = rng.choice((-1, 1))
        x = side * rng.uniform(40, 140)
        y = rng.uniform(30, 160)
        peak(b, x, y, rng.uniform(14, 28), 2.5 + rng.uniform(5, 12), "hill", n=7)
    return b.done()


def build_clouds():
    b = Builder("clouds")
    for i in range(9):
        cx, cy, cz = rng.uniform(-150, 150), rng.uniform(160, 230), rng.uniform(17, 23)
        for k in range(rng.randint(4, 6)):
            r = rng.uniform(5, 10) * (1.3 if k == 0 else 1.0)
            c = Vector((cx + rng.uniform(-14, 14), cy + rng.uniform(-4, 4), cz + rng.uniform(0, 4)))
            res = bmesh.ops.create_icosphere(b.bm, subdivisions=2, radius=r)
            for v in res["verts"]:
                v.co.z *= 0.55
                v.co += c
            for f in {f for v in res["verts"] for f in v.link_faces}:
                f.material_index = b.mat("cloud")
    return b.done()


# --- 作って書き出す -------------------------------------------------------------
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob)
objs = [build_ring(), build_pillar(), build_cliffs(), build_far(), build_clouds()]
bpy.ops.export_scene.gltf(filepath=str(HERE / "canyon.glb"), export_format="GLB", export_yup=True,
                          export_apply=True, export_materials="EXPORT")
for ob in bpy.data.objects:
    ob.select_set(ob.name == "pillar")
bpy.context.view_layer.objects.active = bpy.data.objects["pillar"]
bpy.ops.wm.obj_export(filepath=str(HERE / "pillar.obj"), export_selected_objects=True, forward_axis="Y", up_axis="Z",
                      export_materials=False, export_triangulated_mesh=True)
print("EXPORTED", {o.name: len(o.data.polygons) for o in objs})
