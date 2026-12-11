"""対戦のサーバー：物理とゲームの進行を回し、ブラウザに1秒に30回、1コマを送る。

使い方（リポジトリの直下で）:
    uv run python -m server.main           本物の物理（sim/arena.py が無ければ仮の物理）
    uv run python -m server.main --fake    仮の物理（mock/arena_api.py の FakeArena）
    → http://localhost:8090 を開く。キーボードでも操作できる（画面の左下に操作の説明）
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


def build_app(fake: bool) -> web.Application:
    game = Game(make_arena(fake))
    clients: set[web.WebSocketResponse] = set()

    async def ws_handler(request):
        ws = web.WebSocketResponse(heartbeat=10)
        await ws.prepare(request)
        clients.add(ws)
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        game.on_input(json.loads(msg.data))
                    except Exception as e:  # 入力の誤りでサーバーを止めない
                        print("入力を読めない:", e, msg.data[:200])
        finally:
            clients.discard(ws)
        return ws

    async def loop(app):
        dt = 1.0 / HZ
        nxt = time.perf_counter()
        while True:
            game.step(dt)
            out = [json.dumps(e) for e in game.events] + [json.dumps(game.frame())]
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

    async def index(request):
        return web.FileResponse(ROOT / "web" / "index.html")

    app = web.Application()
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/", index)
    app.router.add_static("/mock/", ROOT / "mock")
    app.router.add_static("/assets/", ROOT / "assets")
    app.router.add_static("/", ROOT / "web")
    app.on_startup.append(on_start)
    return app


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", action="store_true", help="仮の物理で動かす")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--open", action="store_true", help="ブラウザも開く")
    a = ap.parse_args()
    if a.open:
        webbrowser.open(f"http://localhost:{a.port}/")
    web.run_app(build_app(a.fake), port=a.port, print=lambda *_: print(f"http://localhost:{a.port}/ で待っています"))


if __name__ == "__main__":
    main()
