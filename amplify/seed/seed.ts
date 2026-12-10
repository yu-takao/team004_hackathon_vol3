/**
 * サンドボックスに初期データを入れる（Sandbox Seed）。
 * モックと同じ仮データ（src/data/mock/fixtures.ts）を使うので、
 * モックで追ったデータの流れを実装段階でもそのまま確認できる。
 *
 * 実行の前に:
 *   1. 別ターミナルで `npx ampx sandbox` が起動していて amplify_outputs.json があること
 *   2. 権限の付与（初回だけ。docs/mock/SETUP.md の手順）
 * 実行:
 *   npx ampx sandbox seed
 *
 * 2回実行しても重複しないよう、データが既にあれば何もしない。
 * 入れ直したいときは --force を付けずに、先にサンドボックスのデータを消す
 * （Amplify コンソールの Data manager か、ここに削除処理を足す）。
 */
import { readFile } from "node:fs/promises";
import { Amplify } from "aws-amplify";
import { generateClient } from "aws-amplify/data";
import type { Schema } from "../data/resource.js";
import { createFixtures } from "../../src/data/mock/fixtures.js";

const url = new URL("../../amplify_outputs.json", import.meta.url);
const outputs = JSON.parse(await readFile(url, { encoding: "utf8" }));
Amplify.configure(outputs);

// ひな形の Todo は API キー認可。userPool 認可のモデルを入れるときは、
// @aws-amplify/seed の createAndSignUpUser / signInUser でユーザーを作ってから
// authMode: "userPool" で投入する（公式ドキュメントの Sandbox Seed を参照）。
const client = generateClient<Schema>({ authMode: "apiKey" });

const fixtures = createFixtures();

const existing = await client.models.Todo.list({ limit: 1 });
if (existing.data.length > 0) {
  console.log("Todo には既にデータがあるので投入しません。");
} else {
  for (const todo of fixtures.Todo) {
    const res = await client.models.Todo.create(todo);
    if (res.errors?.length) {
      throw new Error(res.errors.map((e) => e.message).join("\n"));
    }
  }
  console.log(`Todo を ${fixtures.Todo.length} 件投入しました。`);
}
