# assets/robot/ — アバターのモデル（矢島）

12/11 にロボットをやめ、アヒルとニワトリの 2 体のアバターにした。フォルダの名前と `mock/robot_parts.json` の名前は、人のコードが参照しているので変えていない。

| ファイル | 中身 |
|---|---|
| `duck.glb` | アヒル（青いタンクトップ） |
| `chicken.glb` | ニワトリ（赤いタンクトップ） |
| `muscle_look.json` | 筋肉量 → 見た目の 3 段階（貧弱・そこそこ・特化）の表 |
| `build_avatars.py` | 2 体を Blender で組み立てて glb に書き出すスクリプト |

## glb の中身

- 部品は `mock/robot_parts.json` の 11 部品と同じ名前のノード（`pelvis`・`torso`・`head`・`upper_arm_l`…）。
- 各ノードの原点は、その部位の中心（`rest`）。回転なし。1 コマの各部位の位置と向きを、そのままノードに入れればよい。
- glb は three.js と同じ y が上（Blender の書き出しで z 上 → y 上に変わる）。物理（z 上）との写し方は `src/game/scene.ts` と同じ。
- 腕・脚の 8 部品は morph target `muscle` を持つ（0 = 貧弱、1 = 一点特化）。胴・腰・頭は持たない。
- 頭は絵に合わせて物理の箱より大きく見せている（物理は変えない）。

## 筋肉量を見た目にする

`muscle_look.json` の `steps` を上から見て、筋肉量（1.0 が基準）が `below` 未満の段の `weight` を使う。

```js
const look = await (await fetch("/assets/robot/muscle_look.json")).json();
function muscleWeight(v) {
  return look.steps.find(s => s.below === null || v < s.below).weight;
}
// mesh.morphTargetInfluences[mesh.morphTargetDictionary[look.morph]] = muscleWeight(frame.muscle[group]);
```

ふっとびの計算に合わせて `below`（段の境目）と `weight`（太さ）を書き換えてよい。モデルは作り直さなくてよい。

## 作り直すとき

Blender で `build_avatars.py` を実行する（Blender MCP なら、このファイルを読んで exec し、`main()` を呼ぶ）。形・色・頭の大きさはスクリプトの中の数字で変える。
