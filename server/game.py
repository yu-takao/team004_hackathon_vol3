"""ゲームの進行（髙尾さん）：待ち → 筋トレ → 対戦 → 1本 → 筋トレ → … → 結果。筋肉量と損傷もここで持つ。

物理は arena（mock/arena_api.py の ArenaAPI の形）に任せる。
"""
from __future__ import annotations

from mock.arena_api import PARTS
from server import rules as R


class Game:
    def __init__(self, arena, cpu=None):
        self.arena = arena
        self.cpu = cpu   # server/cpu.py の Cpu。None なら2人とも人
        self.t = 0.0
        self.events: list[dict] = []   # 次の送信で配る出来事
        self.to_lobby()

    # ---- 場面 ----
    def to_lobby(self):
        self.phase, self.round, self.score = "lobby", 0, [0, 0]
        self.time_left = 0.0
        self.muscle = {pid: {g: R.MUSCLE_START for g in PARTS["groups"]} for pid in (1, 2)}
        self.reps = {pid: {e: 0 for e in PARTS["exercises"]} for pid in (1, 2)}
        self.off = {1: [], 2: []}
        self._push_muscle()
        self.arena.reset()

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
            if self.cpu:
                self.cpu.reset()
        self.emit(kind="phase", phase=phase, duration=duration, round=self.round)

    def emit(self, **ev):
        self.events.append({"type": "event", **ev})

    # ---- 入力 ----
    def on_input(self, msg: dict):
        kind = msg.get("type")
        if self.cpu and kind in ("pose", "action", "rep"):
            if int(msg["player"]) == self.cpu.player:
                return   # CPU の側は人の入力を受けない（ブラウザはキーボードの 2P の姿勢も送ってくるため）。筋トレもしない
            if self.phase == "fight":
                self.cpu.observe(msg)
        if kind == "start":
            self.start()
        elif kind == "rep" and self.phase == "training":
            pid = int(msg["player"])
            ex = msg["exercise"]
            n = int(msg.get("count", 1))
            self.reps[pid][ex] += n
            for g in PARTS["exercises"][ex]:
                self._set(pid, g, self.muscle[pid][g] + R.REP_GAIN * n)
        elif kind in ("pose", "action") and self.phase in ("fight", "training", "lobby"):
            self.arena.apply_input(int(msg["player"]), msg)

    # ---- 進める ----
    def step(self, dt: float):
        self.t += dt
        if self.phase == "lobby" or self.phase == "result":
            self.arena.step(dt)
            return
        self.time_left -= dt
        if self.cpu and self.phase == "fight":
            for msg in self.cpu.step(dt, self.arena.state()):
                self.arena.apply_input(self.cpu.player, msg)
        evs = self.arena.step(dt)
        if self.phase == "fight":
            for ev in evs:
                if ev["kind"] == "hit":
                    self.emit(**ev)
                    g = PARTS["parts"][ev["part"]]["group"]
                    if g:  # 腰・胴・頭は筋肉量を持たない：吹っ飛ぶだけで、筋肉量は減らない
                        self._set(ev["target"], g, self.muscle[ev["target"]][g] - R.HIT_LOSS * ev["power"])
                elif ev["kind"] == "ring_out":
                    self.emit(**ev)
                    self._round_end(winner=3 - ev["player"], reason="ring_out")
                    return
            if self.time_left <= 0:
                m1, m2 = (sum(self.muscle[p].values()) for p in (1, 2))
                self._round_end(winner=1 if m1 >= m2 else 2, reason="time_up")
        elif self.time_left <= 0:
            if self.phase == "training":
                self._enter("fight", R.FIGHT)
            elif self.phase == "round_end":
                if max(self.score) >= R.WIN:
                    self.phase = "result"
                    self.emit(kind="result", winner=1 if self.score[0] > self.score[1] else 2, score=self.score)
                else:
                    self._enter("training", R.TRAIN_BETWEEN)

    def _round_end(self, winner, reason):
        self.score[winner - 1] += 1
        self.emit(kind="round_end", round=self.round, winner=winner, reason=reason, score=list(self.score))
        self.phase, self.time_left = "round_end", R.ROUND_END

    def _set(self, pid, group, value):
        value = min(R.MUSCLE_MAX, max(0.0, value))
        self.muscle[pid][group] = value
        self.arena.set_muscle(pid, group, value)
        self.emit(kind="muscle", player=pid, group=group, value=round(value, 3))
        if value <= 0:
            for name, p in PARTS["parts"].items():
                if p["group"] == group and name not in self.off[pid] and group != "torso":
                    self.off[pid].append(name)
                    self.emit(kind="part_off", player=pid, part=name)

    def _push_muscle(self):
        for pid in (1, 2):
            for g, v in self.muscle[pid].items():
                self.arena.set_muscle(pid, g, v)

    # ---- 送る1コマ ----
    def frame(self) -> dict:
        players = []
        for st in self.arena.state():
            pid = st["id"]
            players.append({"id": pid, "muscle": {g: round(v, 3) for g, v in self.muscle[pid].items()},
                            "mass": st["mass"], "reps": self.reps[pid], "off": self.off[pid], "parts": st["parts"]})
        return {"type": "frame", "t": round(self.t, 3), "phase": self.phase, "round": self.round,
                "time_left": round(max(0.0, self.time_left), 2), "score": self.score,
                "arena": {"radius": self.arena.radius}, "players": players}
