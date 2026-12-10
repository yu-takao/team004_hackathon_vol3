/**
 * 画面からデータへの入口。画面はここで定義した Repository だけを呼ぶ。
 *
 *   モック段階: src/data/mock/   … ブラウザ内のストア（バックエンドなし）
 *   実装段階:   src/data/amplify/ … generateClient<Schema>() で Amplify Data を呼ぶ
 *
 * 切り替えは環境変数 VITE_DATA_SOURCE（未設定なら mock）。
 *   npm run dev          → モック
 *   npm run dev:amplify  → Amplify（サンドボックスが起動していること）
 */
import type { NewTodo, Todo, TodoPatch } from "./types";

export interface TodoRepository {
  list(): Promise<Todo[]>;
  create(input: NewTodo): Promise<Todo>;
  update(id: string, patch: TodoPatch): Promise<Todo>;
  remove(id: string): Promise<void>;
}

/** モデルを増やしたらここに足す */
export interface Repositories {
  todos: TodoRepository;
  /**
   * データが変わったら通知する。画面はこれで自動的に再取得する（useQuery）。
   * モック: ストアの変更 / Amplify: observeQuery の更新
   */
  subscribe(listener: () => void): () => void;
}

export type DataSource = "mock" | "amplify";

export const dataSource: DataSource =
  import.meta.env.VITE_DATA_SOURCE === "amplify" ? "amplify" : "mock";

let current: Repositories | null = null;

/** 起動時に1回だけ呼ぶ（main.tsx）。モックのときは aws-amplify を読み込まない。 */
export async function initRepositories(): Promise<Repositories> {
  if (current) return current;
  if (dataSource === "amplify") {
    const { createAmplifyRepositories } = await import("./amplify");
    current = createAmplifyRepositories();
  } else {
    const { createMockRepositories } = await import("./mock");
    current = createMockRepositories();
  }
  return current;
}

export function repos(): Repositories {
  if (!current) {
    throw new Error("initRepositories() が呼ばれる前に repos() が呼ばれました");
  }
  return current;
}
