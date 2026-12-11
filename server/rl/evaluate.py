"""学んだ CPU の強さを確かめる（髙尾さん）。本物の物理で、決まりごとの CPU（1P）と1本ずつ戦わせ、勝率を出す。

    uv run python -m server.rl.evaluate                         学んだ CPU（server/skills/cpu_rl.npz）
    uv run python -m server.rl.evaluate --npz server/rl/out/x.npz
    uv run python -m server.rl.evaluate --rule                  比べる相手：決まりごとの CPU どうし
    uv run python -m server.rl.evaluate --export server/rl/out/ckpt/cpu_300000_steps.zip   途中のモデルを重みにする（--extra rl が要る）

筋肉量は本番の CPU と同じ 1.0 どうし。試合はプロセスを並べて回す。
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from server.cpu import Cpu
from server.rl.brain import FIGHT

DT = 1 / 30


def one(args):
    seed, npz, rule = args
    from sim.arena import Arena
    from server.rl_cpu import RlCpu
    arena = Arena()
    me = Cpu(2, seed=seed + 7) if rule else RlCpu(2, radius=arena.radius, path=Path(npz))
    foe = Cpu(1, seed=seed)
    me.reset(); foe.reset()
    t, hits, picks = 0.0, {1: 0, 2: 0}, {}
    states = arena.state()
    while t < FIGHT:
        for msg in foe.step(DT, states):
            arena.apply_input(1, msg)
            if msg["type"] == "pose":
                me.observe(msg)
        for msg in me.step(DT, states):
            arena.apply_input(2, msg)
            if msg["type"] == "pose":
                foe.observe(msg)
        if not rule:
            picks[me.last] = picks.get(me.last, 0) + 1
        for ev in arena.step(DT):
            if ev["kind"] == "hit":
                hits[ev["attacker"]] += 1
            elif ev["kind"] == "ring_out":
                return (1 if ev["player"] == 1 else -1), t, hits, picks
        states = arena.state()
        t += DT
    m = {s["id"]: s["mass"] for s in states}
    return (0.5 if m[2] >= m[1] else -0.5), t, hits, picks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--npz", default=str(Path(__file__).resolve().parent.parent / "skills" / "cpu_rl.npz"))
    ap.add_argument("--rule", action="store_true")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--export", default=None)
    a = ap.parse_args()
    if a.export:
        from stable_baselines3 import PPO
        from server.rl.train import export_npz
        out = Path(a.export).with_suffix(".npz")
        export_npz(PPO.load(a.export), out)
        a.npz = str(out)
    with ProcessPoolExecutor(a.workers) as ex:
        rs = list(ex.map(one, [(1000 + i, a.npz, a.rule) for i in range(a.n)]))
    wins = sum(1 for r, *_ in rs if r > 0)
    outs = sum(1 for r, *_ in rs if r == 1)
    lost_out = sum(1 for r, *_ in rs if r == -1)
    avg_t = sum(t for _, t, *_ in rs) / len(rs)
    h2 = sum(h[2] for *_, h, _ in rs) / len(rs); h1 = sum(h[1] for *_, h, _ in rs) / len(rs)
    who = "決まりごとの CPU どうし" if a.rule else f"学んだ CPU（{Path(a.npz).name}）"
    print(f"{who} vs 決まりごとの CPU：{len(rs)} 試合で勝率 {wins / len(rs):.0%}"
          f"（場外で勝ち {outs}・場外で負け {lost_out}・時間切れ {len(rs) - outs - lost_out}）、"
          f"平均 {avg_t:.1f} 秒、1試合に当てた回数 {h2:.1f}・当てられた回数 {h1:.1f}")
    if not a.rule:
        picks = {}
        for *_, p in rs:
            for k, v in p.items():
                picks[k] = picks.get(k, 0) + v
        tot = sum(picks.values()) or 1
        print("選んだ技の割合（コマ数）:", {k: f"{v / tot:.0%}" for k, v in sorted(picks.items(), key=lambda x: -x[1])})


if __name__ == "__main__":
    main()
