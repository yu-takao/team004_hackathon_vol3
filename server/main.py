"""対戦のサーバー：物理とゲームの進行を回し、ブラウザに1秒に30回、1コマを送る。

使い方（リポジトリの直下で）:
    uv run python -m server.main           本物の物理（sim/arena.py が無ければ仮の物理）
    uv run python -m server.main --fake    仮の物理（mock/arena_api.py の FakeArena）
    uv run python -m server.main --cpu     2P を CPU にする（対戦だけ。筋トレはしない）。--cpu 1 で 1P を CPU に
    uv run python -m server.main --cpu --rl   CPU を、強化学習で戦い方を学んだもの（server/rl_cpu.py）にする
    uv run python -m server.main --demo    通しの見本：2P は CPU、1P は筋トレだけ人（カメラ）で、対戦は CPU が代わりに戦う
    対戦の画面は別に npm run dev を起動し、http://localhost:5173/game.html を開く（Vite が /ws をここへ中継する）。
    筋トレの試験台は http://localhost:8090/input/dev.html
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
import webbrowser
from pathlib import Path

from aiohttp import WSMsgType, web

from mock.arena_api import FakeArena
from server.cpu import Cpu
from server.game import Game

ROOT = Path(__file__).resolve().parent.parent
HZ = 30


def make_arena(fake: bool):
    if not fake:
        try:
            from sim.arena import Arena  # 佐藤さんの本物の物理
            print("物理: sim/arena.py")
            return Arena()
        except ImportError as e:
            print(f"物理: 仮（sim/arena.py を読めない: {e}）")
    else:
        print("物理: 仮（--fake）")
    return FakeArena()


def make_cpu(cpu: int | None, rl: bool, arena):
    if not cpu:
        return None
    if rl:
        from server.rl_cpu import RlCpu
        print(f"CPU: {cpu}P（対戦だけ・強化学習で学んだ戦い方）")
        return RlCpu(cpu, radius=arena.radius)
    print(f"CPU: {cpu}P（対戦だけ・決まりごと）")
    return Cpu(cpu)


def build_app(fake: bool, cpu: int | None = None, rl: bool = False, demo: bool = False) -> web.Application:
    arena = make_arena(fake)
    if demo:
        cpu = cpu or 2
        print(f"通しの見本：{3 - cpu}P は筋トレだけ人。対戦は CPU が代わりに戦う")
    auto = Cpu(3 - cpu) if demo else None
    game = Game(arena, make_cpu(cpu, rl, arena), auto)
    clients: set[web.WebSocketResponse] = set()
    # 2人で遊ぶ：それぞれの画面が {"type": "join", "player": 1 か 2} を送ってくる（2P の画面は URL に ?player=2）。
    # ある人の画面がつながっているあいだは、その人の操作はその画面からだけ受け付ける
    # （もう一方の画面のキーボードが、相手のロボットを動かさないように）。誰もつながっていない番号は、どの画面からでも動かせる（1台で試すとき）。
    joined: dict[web.WebSocketResponse, int] = {}

    def owners(pid: int) -> list:
        return [w for w, p in joined.items() if p == pid]

    async def ws_handler(request):
        ws = web.WebSocketResponse(heartbeat=10)
        await ws.prepare(request)
        clients.add(ws)
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        m = json.loads(msg.data)
                        if m.get("type") == "join":
                            joined[ws] = 2 if int(m.get("player", 1)) == 2 else 1
                            print(f"{joined[ws]}P の画面がつながった（{request.remote}）")
                            continue
                        pid = m.get("player")
                        if pid in (1, 2) and owners(pid) and joined.get(ws) != pid:
                            continue  # 相手の画面からの、その人の操作は受け付けない
                        game.on_input(m)
                    except Exception as e:  # 入力の誤りでサーバーを止めない
                        print("入力を読めない:", e, msg.data[:200])
        finally:
            clients.discard(ws)
            if ws in joined:
                print(f"{joined.pop(ws)}P の画面が切れた")
        return ws

    async def loop(app):
        dt = 1.0 / HZ
        nxt = time.perf_counter()
        while True:
            game.step(dt)
            f = game.frame()
            f["clients"] = {"1": bool(owners(1)), "2": bool(owners(2))}  # 1P・2P の画面がつながっているか
            out = [json.dumps(e) for e in game.events] + [json.dumps(f)]
            game.events.clear()
            for ws in list(clients):
                try:
                    for s in out:
                        await ws.send_str(s)
                except Exception:
                    clients.discard(ws)
            nxt += dt
            await asyncio.sleep(max(0.0, nxt - time.perf_counter()))

    async def on_start(app):
        app["loop"] = asyncio.create_task(loop(app))

    # 筋トレの試験台（/input/dev.html）の録画。web/input/out/ に置く（Git に入れない）
    rec_dir = ROOT / "web" / "input" / "out"

    async def rec_save(request):
        rec = await request.json()
        label = "".join(ch for ch in str(rec.get("label", "rec")) if ch.isalnum() or ch == "_")[:20] or "rec"
        rec_dir.mkdir(parents=True, exist_ok=True)
        name = f"rec-{time.strftime('%H%M%S')}-{label}.json"
        (rec_dir / name).write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        print("録画を保存:", rec_dir / name, len(rec.get("frames", [])), "コマ")
        return web.json_response({"file": name})

    async def rec_list(request):
        files = sorted(rec_dir.glob("rec-*.json"), reverse=True) if rec_dir.exists() else []
        return web.json_response([f.name for f in files])

    app = web.Application(client_max_size=64 * 1024 * 1024)
    app.router.add_get("/ws", ws_handler)
    app.router.add_post("/dev/rec", rec_save)
    app.router.add_get("/dev/recs", rec_list)
    app.router.add_static("/mock/", ROOT / "mock")
    app.router.add_static("/assets/", ROOT / "assets")
    app.router.add_static("/", ROOT / "web")
    app.on_startup.append(on_start)
    return app


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", action="store_true", help="仮の物理で動かす")
    ap.add_argument("--cpu", type=int, nargs="?", const=2, choices=(1, 2), help="CPU にする側（省くと 2P）")
    ap.add_argument("--rl", action="store_true", help="CPU を強化学習で学んだものにする（--cpu と一緒に）")
    ap.add_argument("--demo", action="store_true", help="通しの見本：人は筋トレだけ。対戦は両方とも CPU")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--open", action="store_true", help="ブラウザも開く")
    a = ap.parse_args()
    if a.open:
        webbrowser.open(f"http://localhost:{a.port}/input/dev.html")
    web.run_app(build_app(a.fake, a.cpu, a.rl, a.demo), port=a.port, print=lambda *_: print(f"http://localhost:{a.port}/ で待っています"))


if __name__ == "__main__":
    main()
