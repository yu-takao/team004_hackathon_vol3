"""仮のサーバー：本物の物理を使わずに、画面に1コマと出来事を流す。

    uv run python -m mock.server     → http://localhost:8090

server/main.py を、仮の物理（FakeArena）で動かすのと同じ。画面（web/）を作るときに使う。
"""
import sys

from server.main import main

if __name__ == "__main__":
    sys.argv.append("--fake")
    main()
