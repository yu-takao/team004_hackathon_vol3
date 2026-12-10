/**
 * 画面が使うデータの型。モックと実装（Amplify）で共通。
 *
 * モック段階ではここを手で書く。Amplify のスキーマ（amplify/data/resource.ts）は
 * /mock-to-spec でモックから起こしてから作るので、画面はスキーマの型に直接依存しない。
 * 実装段階では src/data/amplify/ 側で「スキーマの型 → この型」に変換する。
 *
 * Todo はひな形の例。/mock-build で本番の業務に合わせて置き換える。
 */

export type Todo = {
  id: string;
  content: string;
  isDone: boolean;
  /** 担当者名 */
  assignee: string | null;
  /** 期日（YYYY-MM-DD） */
  dueDate: string | null;
};

/** 新規作成時の入力（id はストア側で採番） */
export type NewTodo = Omit<Todo, "id">;

/** 更新時の入力（変える項目だけ） */
export type TodoPatch = Partial<NewTodo>;
