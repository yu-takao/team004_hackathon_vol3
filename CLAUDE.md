# team004_hackathon_vol3 — Claude への指示

DX部 ハッカソン vol.3（2026-12-11）のチーム4のリポジトリ。メンバーは矢島さん・髙尾さん・佐藤さん。

- 作るもの：`docs/チーム4_ゲームデザイン_2026-12-11.pdf`。分担・つなぎ目・Git の手順：`docs/開発の進め方.md`。必ず先に読む。
- 置き場所の持ち主：佐藤さん `sim/`・`src/game/scene.ts`・`assets/arena/`／矢島さん `assets/robot/`・`src/` のうち下の2人の分以外（`App.tsx`・`src/game/GameView.tsx`・`src/game/Hud.tsx`・`src/components/` など）／髙尾さん `web/input/`・`src/game/input.ts`・`src/game/connection.ts`・`server/`。人の置き場所は直さない。
- 3人のつなぎ目は `mock/`。ブランチもプルリクエストも使わず、全員 main に直接 push する。`mock/` や人の置き場所を変えたら、チームのチャットで知らせる。
- 自分の置き場所の変更は `git add <自分のフォルダ>` → commit → `git pull --rebase` → push。`git add .` と `git push --force` は使わない。
- 動かし方：`uv sync && npm install` → `uv run python -m mock.server`（本物は `-m server.main`）と `npm run dev` → http://localhost:5173/game.html
- ゲームの中身はゲームデザイン（PDF）に合わせる。矢島さんの企画メモ（`docs/mock/business.md`）の CPU 戦（筋トレする CPU）・HP などは採らない（12/11 髙尾さん）。対戦だけの CPU は `server/cpu.py`（`--cpu`）で足した（12/11 髙尾さん）
- 会社の案件のコード・顧客のデータ・認証情報を入れない。リポジトリは公開。
- 学習の出力は `sim/out/`（Git に入れない）。
