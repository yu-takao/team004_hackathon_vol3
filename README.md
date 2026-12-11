# チーム4：筋トレで鍛えたロボットで殴り合う対戦ゲーム

DX部 ハッカソン vol.3（2026-12-11）。カメラの前で筋トレをすると、鍛えた部位の筋肉が増えます。対戦では、ロボットが自分の動きのとおりに動き、当たり方は物理（MuJoCo）で決まります。相手を土俵の外へ落としたら1本です。

- ゲームの中身：`docs/チーム4_ゲームデザイン_2026-12-11.pdf`
- 分担・つなぎ目・GitHub の使い方：`docs/開発の進め方.md`

> **画面が2つあります（12/11 14:20 時点）。** 矢島さんの React のひな形（`src/`、`npm run dev`）と、髙尾さんの素の three.js の画面（`web/`）です。どちらを使うかは3人で決めます。企画メモ（`docs/mock/business.md`）とゲームデザイン（`docs/チーム4_ゲームデザイン_2026-12-11.pdf`）の違い（PC の台数、CPU 戦、種目、勝ち負け）も合わせて決めます。

## 動かし方（Python の物理サーバーと、素の three.js の画面 `web/`）

```
uv sync
uv run python -m server.main          # 本物の物理（sim/arena.py が無ければ仮の物理）
uv run python -m mock.server          # 仮の物理
```

http://localhost:8090 を開きます。キーボードで操作でき、URL に `?cam` を付けるとカメラ（MediaPipe）で操作できます。

| 人 | 受け持ち | 置き場所 |
|---|---|---|
| 佐藤さん | 物理エンジンと 3D の空間 | `sim/`・`web/scene/`・`assets/arena/` |
| 矢島さん | キャラクターのモデルと UI | `assets/robot/`・`web/ui/`・`web/index.html`・`web/main.js` |
| 髙尾さん | MediaPipe の入力とゲームの設計 | `web/input/`・`server/` |

---

## 画面（React）のひな形：モックドリブン用（Amplify Gen 2 + React + Vite）

AWS の `amplify-vite-react-template` をもとに、モックドリブンで進めるための仕組みを足したもの。

- `npm run dev` … モック（バックエンドなし、右側にデータの動きパネル）
- `npm run dev:amplify` … Amplify のサンドボックスにつないだ画面
- 進め方は [`docs/mock/README.md`](docs/mock/README.md)、準備と当日の手順は [`docs/mock/SETUP.md`](docs/mock/SETUP.md)

## 構成

```
src/
  App.tsx               例の画面（Todo）。/mock-build で業務の画面に置き換える
  data/
    types.ts            画面が使う型（モックと実装で共通）
    repositories.ts     画面からデータへの入口。mock / amplify を切り替える
    useQuery.ts         読み込み中・エラー・成功を持つ取得フック（変更で自動再取得）
    mock/
      store.ts          ブラウザ内のデータストア（変更ログ・遅延・失敗の注入）
      fixtures.ts       仮データ（Faker、乱数固定）。seed.ts からも使う
      scenarios.ts      時系列シナリオ
      index.ts          Repository のモック実装
    amplify/
      index.ts          Repository の Amplify 実装（実装段階で使う）
  dev/DataPanel.tsx     データの動きパネル（モックのときだけ表示）
amplify/
  data/resource.ts      スキーマ（段階3でモックから起こす）
  seed/seed.ts          サンドボックスに仮データを入れる
docs/mock/              業務メモ・決定事項・仕様・手順
.env.amplify            dev:amplify / build:amplify で読み込む
amplify.yml             ホスティングは build:amplify でビルド（公開版をモックにしない）
```

React は 19 に上げている（shadcn/ui の現行版に合わせるため。Amplify UI も 19 に対応）。
