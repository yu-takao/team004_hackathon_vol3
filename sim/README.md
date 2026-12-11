# sim/ — 物理（佐藤さん）

MuJoCo の土俵とロボットの体。`sim/arena.py` に `Arena` クラスを作ると、`server/main.py` が自動でそれを使う（無いあいだは `mock/arena_api.py` の仮の物理）。

- 関数の形は `mock/arena_api.py` の `ArenaAPI`（`reset`・`set_muscle`・`apply_input`・`step`・`state`）
- 部位の名前・大きさ・重さは `mock/robot_parts.json`
- 学習や試しの出力は `sim/out/`（Git に入れない）
