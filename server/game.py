"""ゲームの進行（髙尾さん）：待ち → 筋トレ → 対戦 → 1本 → 筋トレ → … → 結果。筋肉量・損傷・得点もここで持つ。

物理は arena（mock/arena_api.py の ArenaAPI の形）に任せる。

得点（12/11 髙尾さん）：
- 吹っ飛ばし点：当てた瞬間の相手の腰の位置から、相手が止まるまでに動いた水平の距離 × POINTS_PER_M を、当てた側に足す。
  飛んでいる間に同じ人がもう一発当てたら、最初の位置からの距離として数える（追い打ちで伸びる）。
- 場外：土俵から落ちた側から RING_OUT_PENALTY を引く。1本は終わらない（物理が少しあとで土俵へ戻す）。
- 1本は FIGHT 秒。ROUNDS 本を終えて、合計点の多いほうが勝ち。
筋肉量は物理の側で重さ（基準の重さ×筋肉量）とパワー（パンチの衝撃・関節の力）に効く。鍛えた側は相手を遠くへ飛ばし、自分は飛ばされにくい。
"""
from __future__ import annotations

import math

from mock.arena_api import PARTS
from server import rules as R


def _pelvis_xy(st: dict) -> tuple[float, float]:
    p = st["parts"]["pelvis"]["pos"]
    return float(p[0]), float(p[1])


class Game:
    def __init__(self, arena, cpu=None, auto=None):
        self.arena = arena
        self.cpu = cpu   # server/cpu.py の Cpu。None なら2人とも人
        # 対戦だけおまかせ（--demo。12/12 髙尾さん）：人は筋トレだけをして、対戦はこの CPU が代わりに戦う。
        # 筋トレで鍛えた筋肉量は、そのまま対戦に効く
        self.auto = auto
        self.t = 0.0
        self.events: list[dict] = []   # 次の送信で配る出来事
        self.to_lobby()

    # ---- 場面 ----
    def to_lobby(self):
        self.phase, self.round = "lobby", 0
        self.points = [0, 0]           # 合計点（frame の score として送る）
        self.round_points = [0, 0]     # この1本の点
        self.time_left = 0.0
        self.muscle = {pid: {g: R.MUSCLE_START for g in PARTS["groups"]} for pid in (1, 2)}
        self.reps = {pid: {e: 0 for e in PARTS["exercises"]} for pid in (1, 2)}
        self.inputs: dict[int, dict] = {}                 # 最後に受けた腕の角度（人でも CPU でも）
        self.actions: dict[int, tuple[str, float]] = {}   # 最後に出した技と、その時刻
        self.off = {1: [], 2: []}
        self.ring_outs = [0, 0]
        self.best_fly = [0.0, 0.0]     # いちばん遠くへ飛ばした距離（m）
        self.flights: dict[int, dict] = {}   # 飛ばされている人 → {attacker, start, t0, d, last, speed}
        self._state = None
        self._push_muscle()
        self.arena.reset()

    def reset(self):
        """いつでも最初から：どの場面からでも待ちの画面に戻す（12/11 髙尾さん）。もう一度スタートで筋トレから始まる。"""
        self.to_lobby()
        for c in self._cpus():
            c.reset()
        self.emit(kind="phase", phase="lobby", duration=0, round=0)

    def start(self):
        if self.phase in ("lobby", "result"):
            self.to_lobby()
            self._enter("training", R.TRAIN_FIRST)

    def _enter(self, phase, duration):
        self.phase, self.time_left = phase, duration
        if phase == "training":
            self.round += 1
        if phase == "fight":
            self.arena.reset()
            for c in self._cpus():
                c.reset()
            self._push_muscle()   # 物理の reset でパンチの強さの倍率が 1.0 に戻るため、筋肉量を入れ直す
            self.round_points = [0, 0]
            self.flights.clear()
        self.emit(kind="phase", phase=phase, duration=duration, round=self.round)

    def _cpus(self) -> list:
        return [c for c in (self.cpu, self.auto) if c]

    def emit(self, **ev):
        self.events.append({"type": "event", **ev})

    # ---- 入力 ----
    def on_input(self, msg: dict):
        kind = msg.get("type")
        if self.auto and kind in ("pose", "action") and int(msg["player"]) == self.auto.player and self.phase == "fight":
            return   # 対戦はおまかせの CPU が戦う。人の腕の動き（筋トレの動画など）は対戦に写さない
        if self.cpu and kind in ("pose", "action", "rep"):
            if int(msg["player"]) == self.cpu.player:
                return   # CPU の側は人の入力を受けない（ブラウザはキーボードの 2P の姿勢も送ってくるため）。筋トレもしない
            if self.phase == "fight":
                self.cpu.observe(msg)
        if kind == "start":
            self.start()
        elif kind == "reset":
            self.reset()
        elif kind == "rep" and self.phase == "training":
            pid = int(msg["player"])
            ex = msg["exercise"]
            n = int(msg.get("count", 1))
            self.reps[pid][ex] = self.reps[pid].get(ex, 0) + n
            groups = [g for g in (msg.get("groups") or PARTS["exercises"].get(ex, [])) if g in self.muscle[pid]]
            for g in groups:
                self._set(pid, g, self.muscle[pid][g] + R.REP_GAIN * n)
        elif kind in ("pose", "action") and self.phase in ("fight", "training", "lobby"):
            self._apply(int(msg["player"]), msg)

    def _apply(self, pid: int, msg: dict):
        """入力を物理に渡し、最後の腕の角度と技を覚えておく（1コマの input。画面の骨格の表示に使う）。"""
        self.arena.apply_input(pid, msg)
        if msg.get("type") == "pose":
            self.inputs[pid] = {k: msg[k] for k in ("arm_l", "arm_r", "lean") if k in msg}
        elif msg.get("type") == "action":
            self.actions[pid] = (msg.get("action"), self.t)

    # ---- 進める ----
    def step(self, dt: float):
        self.t += dt
        if self.phase == "lobby" or self.phase == "result":
            self.arena.step(dt)
            self._state = None
            return
        self.time_left -= dt
        if self.phase == "fight":
            states = self.arena.state()
            for c in self._cpus():
                for msg in c.step(dt, states):
                    self._apply(c.player, msg)
                    for other in self._cpus():   # CPU どうしも、相手のパンチの出かかりを見てよける
                        if other is not c:
                            other.observe(msg)
        evs = self.arena.step(dt)
        self._state = {st["id"]: st for st in self.arena.state()}
        if self.phase == "fight":
            for ev in evs:
                if ev["kind"] == "hit":
                    self.emit(**ev)
                    g = PARTS["parts"].get(ev["part"], {}).get("group")
                    if g:  # 腰・胴・頭は筋肉量を持たない：吹っ飛ぶだけで、筋肉量は減らない
                        self._set(ev["target"], g, self.muscle[ev["target"]][g] - R.HIT_LOSS * min(ev["power"], R.HIT_POWER_CAP))
                    self._start_flight(ev["attacker"], ev["target"])
                elif ev["kind"] == "ring_out":
                    self._ring_out(ev["player"])
            self._track_flights(dt)
            if self.time_left <= 0:
                for target in list(self.flights):
                    self._end_flight(target)
                self._round_end()
        elif self.time_left <= 0:
            if self.phase == "training":
                self._enter("fight", R.FIGHT)
            elif self.phase == "round_end":
                if self.round >= R.ROUNDS:
                    self.phase = "result"
                    self.emit(kind="result", winner=self._leader(self.points), score=list(self.points),
                              ring_outs=list(self.ring_outs), best_fly=[round(d, 2) for d in self.best_fly])
                else:
                    self._enter("training", R.TRAIN_BETWEEN)

    # ---- 得点 ----
    def _start_flight(self, attacker: int, target: int):
        f = self.flights.get(target)
        if f and f["attacker"] == attacker:
            f["t0"] = self.t          # 追い打ち：最初の位置から数え続ける。時間は当てた時から数え直す
            return
        if f:
            self._end_flight(target)  # 別の人の打撃：前の吹っ飛ばしをここで締める
        pos = _pelvis_xy(self._state[target])
        self.flights[target] = {"attacker": attacker, "start": pos, "last": pos, "t0": self.t, "d": 0.0}

    def _track_flights(self, dt: float):
        for target, f in list(self.flights.items()):
            pos = _pelvis_xy(self._state[target])
            speed = math.dist(pos, f["last"]) / max(dt, 1e-6)
            f["last"] = pos
            f["d"] = max(f["d"], min(R.FLY_CAP, math.dist(pos, f["start"])))
            age = self.t - f["t0"]
            if (age > R.FLY_MIN_TIME and speed < R.FLY_SETTLE) or age > R.FLY_MAX_TIME:
                self._end_flight(target)

    def _end_flight(self, target: int):
        f = self.flights.pop(target, None)
        if not f or f["d"] < R.MIN_FLY:
            return
        a = f["attacker"]
        pts = round(f["d"] * R.POINTS_PER_M)
        self._add_points(a, pts)
        self.best_fly[a - 1] = max(self.best_fly[a - 1], f["d"])
        self.emit(kind="knockback", attacker=a, target=target, distance=round(f["d"], 2), points=pts,
                  score=list(self.points))

    def _ring_out(self, player: int):
        self._end_flight(player)      # 落ちるまでの吹っ飛ばしは、当てた側の点にする
        self.ring_outs[player - 1] += 1
        self._add_points(player, -R.RING_OUT_PENALTY)
        self.emit(kind="ring_out", player=player, points=-R.RING_OUT_PENALTY, score=list(self.points))

    def _add_points(self, pid: int, pts: int):
        self.points[pid - 1] += pts
        self.round_points[pid - 1] += pts

    def _leader(self, pts) -> int:
        """点の多いほう。同点なら場外の少ないほう、それも同じなら筋肉量の多いほう。"""
        if pts[0] != pts[1]:
            return 1 if pts[0] > pts[1] else 2
        if self.ring_outs[0] != self.ring_outs[1]:
            return 1 if self.ring_outs[0] < self.ring_outs[1] else 2
        m1, m2 = (sum(self.muscle[p].values()) for p in (1, 2))
        return 1 if m1 >= m2 else 2

    def _round_end(self):
        self.emit(kind="round_end", round=self.round, winner=self._leader(self.round_points), reason="time_up",
                  round_points=list(self.round_points), score=list(self.points))
        self.phase, self.time_left = "round_end", R.ROUND_END

    # ---- 筋肉量 ----
    def _set(self, pid, group, value):
        value = min(R.MUSCLE_MAX, max(0.0, value))
        self.muscle[pid][group] = value
        self.arena.set_muscle(pid, group, value)
        self.emit(kind="muscle", player=pid, group=group, value=round(value, 3))
        if value <= 0:
            for name, p in PARTS["parts"].items():
                if p["group"] == group and name not in self.off[pid]:
                    self.off[pid].append(name)
                    self.emit(kind="part_off", player=pid, part=name)

    def _push_muscle(self):
        for pid in (1, 2):
            for g, v in self.muscle[pid].items():
                self.arena.set_muscle(pid, g, v)

    # ---- 送る1コマ ----
    def frame(self) -> dict:
        states = list(self._state.values()) if self._state else self.arena.state()
        players = []
        for st in states:
            pid = st["id"]
            p = {"id": pid, "muscle": {g: round(v, 3) for g, v in self.muscle[pid].items()},
                 "mass": st["mass"], "reps": self.reps[pid], "off": self.off[pid], "parts": st["parts"],
                 "points": self.points[pid - 1], "round_points": self.round_points[pid - 1],
                 "ring_outs": self.ring_outs[pid - 1]}
            if pid in self.inputs:   # 最後の腕の角度と技（画面の骨格の表示用）。action_age は技を出してからの秒数
                p["input"] = dict(self.inputs[pid])
                if pid in self.actions:
                    name, t = self.actions[pid]
                    p["input"].update(action=name, action_age=round(self.t - t, 2))
            players.append(p)
        return {"type": "frame", "t": round(self.t, 3), "phase": self.phase, "round": self.round, "rounds": R.ROUNDS,
                "time_left": round(max(0.0, self.time_left), 2), "score": list(self.points),
                "arena": {"radius": self.arena.radius}, "players": players, "demo": bool(self.auto)}
