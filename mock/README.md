# mock/ — 3人のつなぎ目

変えたら main に push し、チームのチャットで一声かける。

| ファイル | 中身 |
|---|---|
| `robot_parts.json` | ロボットの部位の名前・大きさ・重さ、筋肉量のまとまり、筋トレの種目と鍛えるまとまり |
| `input.sample.json` | ブラウザ → サーバー（腕の角度・技・筋トレの回数・スタート） |
| `frame.sample.json` | サーバー → ブラウザの1コマ（1秒に30回） |
| `event.sample.json` | サーバー → ブラウザの出来事（当たった・部位がとれた・場外・1本・結果） |
| `arena_api.py` | ゲームの進行が物理を呼ぶ関数の形（`ArenaAPI`）と、仮の物理（`FakeArena`） |
| `server.py` | 仮の物理で動くサーバー：`uv run python -m mock.server` |
