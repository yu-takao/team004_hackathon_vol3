# 試運転（12/10）と当日朝（12/11）の手順

## A. 試運転でやること（12/10）

### A-1. ひな形を動かす（モックだけ。AWS は不要）

```bash
npm install
npm run dev          # http://localhost:5173 。右側に「データの動き」パネルが出る
```

確認すること
- 追加・完了・削除で、パネルの「動き」に差分が出る
- 「次の操作を失敗させる」→ 何か操作 → 画面にエラーが出る
- 「空にする」→ 空の表示になる
- 「シナリオ」タブで「最初から」→「次のステップ」を4回 → 「動き」タブで時系列が見える

### A-2. shadcn/ui を入れる（ひな形に入れてコミットしておく）

作業環境の都合でひな形には未導入。Tailwind v4 と `@/` の別名は設定済み。

```bash
npx shadcn@latest init
# 質問には既定値で答える（Vite が検出される。色は Neutral で可）
npx shadcn@latest add button card input label textarea checkbox select table badge tabs dialog sonner
npm run build        # 通ることを確認
```

入れたらひな形のリポジトリにコミットしておく（当日は入れ直さない）。

### A-3. サンドボックスと Seed を一度通す

```bash
npx ampx sandbox --profile <使うプロファイル>
# 初回はアカウント・リージョンのブートストラップを求められるので案内に従う
# amplify_outputs.json ができたら、別ターミナルで:
npm run dev:amplify  # パネルなしの画面。データは空（まだ Seed していない）
```

Seed の権限（初回だけ）

```bash
npx ampx sandbox seed generate-policy > seed-policy.json
# 使っている認証情報に合わせてどちらか
aws iam put-role-policy --role-name <ロール名> --policy-name AmplifySandboxSeed --policy-document file://seed-policy.json
aws iam put-user-policy --user-name <ユーザー名> --policy-name AmplifySandboxSeed --policy-document file://seed-policy.json
# SSO の権限セットで自分では付けられない場合は、付けられる人に依頼するか、当日は Seed を使わない
```

```bash
npx ampx sandbox seed --profile <使うプロファイル>
npm run dev:amplify  # モックと同じ5件が見えれば成功
```

計っておくこと：サンドボックスの初回作成時間、2回目以降の反映時間、Seed の時間。

### A-4. 小さなお題で一周する

`docs/mock/README.md` の段階0〜5を、架空の小さな業務で1回通す。各段階の時間を記録する。

### A-5. 後片付け

```bash
npx ampx sandbox delete --profile <使うプロファイル>
```

## B. 当日朝（12/11）

1. ひな形から新しいリポジトリを作る（GitHub でテンプレートリポジトリにしておくとボタン1つ）
2. `npm ci`
3. **別ターミナルで `npx ampx sandbox --profile <…>` を起動して放っておく**
   モック段階ではサンドボックスを使わないので、待ち時間は作業を止めない
4. その間に `docs/mock/business.md` を埋め、`/mock-sketch` から始める
5. `npm run dev` でモックを確認しながら `/mock-build`

## 当日の時間配分の目安（1日 7〜8時間の場合）

| 段階 | 目安 |
|---|---|
| 0. 業務の軽い把握 | 30分 |
| 1. 使い捨てモック | 45分 |
| 2. 形になったモック | 1時間〜1時間半 |
| 3. 仕様を起こす | 30分 |
| 4. 実装計画 | 20分 |
| 5. 実装・照合 | 残り全部 |

試運転で計った時間に合わせて直す。
