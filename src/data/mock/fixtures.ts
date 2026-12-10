/**
 * 仮データ。モックの初期データと、実装段階のサンドボックス投入（amplify/seed/seed.ts）の両方で使う。
 *
 * 注意: seed.ts から Node で読み込まれるので、このファイルでは
 *   - "@/..." の別名や import.meta.env を使わない
 *   - ブラウザ専用の API を使わない
 * 型の import は相対パスで、type だけにする。
 */
import { fakerJA as faker } from "@faker-js/faker";
import type { NewTodo } from "../types";

/** 毎回同じデータになるよう乱数の種を固定（差分や画面の見比べがしやすい） */
const SEED = 20261211;

const TODO_SAMPLES = [
  "見積書を作成する",
  "注文書の内容を確認する",
  "在庫表を更新する",
  "出荷予定を連絡する",
  "請求書を発行する",
  "打合せの議事メモを共有する",
  "マスタの重複を整理する",
  "来週のシフトを確定する",
];

export function createFixtures(): { Todo: NewTodo[] } {
  faker.seed(SEED);
  const people = Array.from({ length: 3 }, () => faker.person.lastName());

  const Todo: NewTodo[] = TODO_SAMPLES.slice(0, 5).map((content, i) => ({
    content,
    isDone: i === 0, // 1件だけ完了済みにして、両方の表示を確認できるようにする
    assignee: i === 4 ? null : faker.helpers.arrayElement(people), // 担当者なしも1件
    dueDate: faker.date
      .soon({ days: 14, refDate: "2026-12-11T00:00:00+09:00" })
      .toISOString()
      .slice(0, 10),
  }));

  return { Todo };
}
