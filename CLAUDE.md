# team004_hackathon_vol3 — Claude への指示

DX部 ハッカソン vol.3（2026-12-11）のチーム4のリポジトリ。メンバーは矢島さん・髙尾さん・佐藤さん。

- 作るもの：`docs/チーム4_ゲームデザイン_2026-12-11.pdf`。分担・つなぎ目・Git の手順：`docs/開発の進め方.md`。必ず先に読む。
- 置き場所の持ち主：佐藤さん `sim/`・`web/scene/`・`assets/arena/`／矢島さん `assets/robot/`・`web/ui/`・`web/index.html`・`web/main.js`／髙尾さん `web/input/`・`server/`。人の置き場所は直さない。
- 3人のつなぎ目は `mock/`。ブランチもプルリクエストも使わず、全員 main に直接 push する。`mock/` や人の置き場所を変えたら、チームのチャットで知らせる。
- 自分の置き場所の変更は `git add <自分のフォルダ>` → commit → `git pull --rebase` → push。`git add .` と `git push --force` は使わない。
- Python は `uv sync` → `uv run python -m server.main`（仮の物理は `uv run python -m mock.server`）。http://localhost:8090
- 会社の案件のコード・顧客のデータ・認証情報を入れない。リポジトリは公開。
- 学習の出力は `sim/out/`（Git に入れない）。
