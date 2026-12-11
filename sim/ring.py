"""土俵の形：谷の真ん中にそびえる岩の柱の上の、八角形の台（佐藤さん）。

物理（sim/sumo.py の当たり判定と場外の判定）と、見た目（assets/arena/make_canyon.py、Blender）が同じ数値を使う。
bpy も mujoco も使わないので、Blender の中からも読み込める。

座標: メートル、z が上。砂の面が z=0。1P は x<0、2P は x>0 に立つ。
八角形は、辺が x・y の軸に向く置き方（辺の外向きの向きが 0°, 45°, 90°, …）。
"""
from __future__ import annotations

import math

SIDES = 8
SAND_APOTHEM = 9.00        # 砂の面の、真ん中から辺までの距離（差し渡し 18 m。吹き飛んでも収まり、走り回れる広さ）
RIM_WIDTH = 0.30           # 縁（赤と緑のブロック）の幅
RIM_HEIGHT = 0.06          # 縁が砂の面から出ている高さ（足が引っかかる俵の代わり）
SLAB_DEPTH = 0.30          # 台の厚さ。この下は岩の柱
BLOCKS_PER_SIDE = 2        # 1辺あたりのブロックの数（赤と緑が交互）
OUTER_APOTHEM = SAND_APOTHEM + RIM_WIDTH
OUT_LINE = SAND_APOTHEM + RIM_WIDTH / 2   # 腰がこの八角形の外へ出たら場外
CANYON_FLOOR = -42.0       # 谷の底（落ちたロボットが止まる面）


def edge_normals() -> list[tuple[float, float]]:
    return [(math.cos(2 * math.pi * k / SIDES), math.sin(2 * math.pi * k / SIDES)) for k in range(SIDES)]


def corner(apothem: float, k: int) -> tuple[float, float]:
    """辺 k と辺 k+1 の間の角。"""
    a = 2 * math.pi * (k + 0.5) / SIDES
    r = apothem / math.cos(math.pi / SIDES)
    return (r * math.cos(a), r * math.sin(a))


def octagon(apothem: float) -> list[tuple[float, float]]:
    return [corner(apothem, k) for k in range(SIDES)]


def edge_dist(x: float, y: float) -> float:
    """真ん中からの「八角形の距離」。辺までの距離 apothem と比べて、内か外かを決める。"""
    return max(x * nx + y * ny for nx, ny in edge_normals())


def _lerp(p, q, t):
    return (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)


def rim_blocks() -> list[dict]:
    """縁のブロック。quad は (内側の始め, 内側の終わり, 外側の終わり, 外側の始め)。color は 0 = 赤、1 = 緑。"""
    out = []
    for k in range(SIDES):
        ia, ib = corner(SAND_APOTHEM, k - 1), corner(SAND_APOTHEM, k)
        oa, ob = corner(OUTER_APOTHEM, k - 1), corner(OUTER_APOTHEM, k)
        for j in range(BLOCKS_PER_SIDE):
            t0, t1 = j / BLOCKS_PER_SIDE, (j + 1) / BLOCKS_PER_SIDE
            quad = [_lerp(ia, ib, t0), _lerp(ia, ib, t1), _lerp(oa, ob, t1), _lerp(oa, ob, t0)]
            cx = sum(p[0] for p in quad) / 4
            cy = sum(p[1] for p in quad) / 4
            length = (math.dist(quad[0], quad[1]) + math.dist(quad[2], quad[3])) / 2
            out.append({"quad": quad, "center": (cx, cy), "yaw": 2 * math.pi * k / SIDES + math.pi / 2,
                        "half_len": length / 2, "half_w": RIM_WIDTH / 2,
                        "color": (k * BLOCKS_PER_SIDE + j) % 2})
    return out
