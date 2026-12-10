# モックドリブン用ひな形（Amplify Gen 2 + React + Vite）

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
