"""仮のサーバー：本物の物理を使わずに、画面に1コマと出来事を流す。

    uv run python -m mock.server     （画面は npm run dev → http://localhost:5173/game.html）

server/main.py を、仮の物理（FakeArena）で動かすのと同じ。画面（src/）を作るときに使う。
"""
import sys

from server.main import main

if __name__ == "__main__":
    sys.argv.append("--fake")
    main()
