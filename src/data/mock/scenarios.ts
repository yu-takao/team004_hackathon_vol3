/**
 * 時系列シナリオ。架空の利用者の操作を1ステップずつ進め、データがどう増えるか・変わるかを
 * データパネルの「動き」タブで確認する。
 *
 * - run のないステップは「何も起きない」ことの確認用（例: 翌日また開いても何も増えない）
 * - ステップは Repository 経由で操作するので、実装段階でも同じ考え方で確認できる
 *
 * /mock-build で業務に合わせて書き換える。
 */
import type { Repositories } from "../repositories";

export type ScenarioStep = {
  label: string;
  run?: (r: Repositories) => Promise<void>;
};

export type Scenario = {
  name: string;
  description?: string;
  steps: ScenarioStep[];
};

export const scenarios: Scenario[] = [
  {
    name: "担当者の1日（例）",
    description: "朝に一覧を見て、1件追加し、1件完了にする。翌日は何も増えないことを確認する。",
    steps: [
      { label: "朝：一覧を開く（データは何も変わらない）" },
      {
        label: "新しいタスクを1件追加する",
        run: async (r) => {
          await r.todos.create({
            content: "シナリオで追加したタスク",
            isDone: false,
            assignee: "矢島",
            dueDate: "2026-12-12",
          });
        },
      },
      {
        label: "未完了の先頭を完了にする",
        run: async (r) => {
          const target = (await r.todos.list()).find((t) => !t.isDone);
          if (target) await r.todos.update(target.id, { isDone: true });
        },
      },
      { label: "翌日：もう一度開く（何も増えない）" },
    ],
  },
];
