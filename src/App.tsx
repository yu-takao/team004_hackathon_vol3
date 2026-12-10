/**
 * ひな形の例の画面（Todo 一覧）。/mock-build で業務の画面に置き換える。
 *
 * 見てほしい書き方:
 *  - データは repos() 経由でだけ触る（モックと Amplify を差し替えられる）
 *  - 読み込み中・エラー・空・通常 の4状態を必ず描き分ける
 *  - 追加・更新のあとに取り直す処理は書かない（useQuery が変更を受けて自動で取り直す）
 *
 * shadcn/ui を入れたら、ボタンや表は src/components/ui の部品に置き換える。
 */
import { useState } from "react";
import { repos } from "./data/repositories";
import type { Todo } from "./data/types";
import { useQuery } from "./data/useQuery";

function TodoRow({ todo }: { todo: Todo }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <li className="flex items-center gap-3 border-b border-zinc-100 py-2">
      <input
        type="checkbox"
        checked={todo.isDone}
        disabled={busy}
        onChange={() => act(() => repos().todos.update(todo.id, { isDone: !todo.isDone }))}
      />
      <div className="min-w-0 flex-1">
        <p className={todo.isDone ? "text-zinc-400 line-through" : ""}>{todo.content}</p>
        <p className="text-xs text-zinc-500">
          {todo.assignee ?? "担当者なし"}
          {todo.dueDate && ` ・ 期日 ${todo.dueDate}`}
        </p>
        {error && <p className="text-xs text-red-600">{error}</p>}
      </div>
      <button
        className="text-xs text-zinc-500 hover:text-red-600 disabled:opacity-40"
        disabled={busy}
        onClick={() => act(() => repos().todos.remove(todo.id))}
      >
        削除
      </button>
    </li>
  );
}

function AddForm() {
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!content.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await repos().todos.create({ content: content.trim(), isDone: false, assignee: null, dueDate: null });
      setContent("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="mb-4">
      <div className="flex gap-2">
        <input
          className="flex-1 rounded border border-zinc-300 px-2 py-1"
          placeholder="新しいタスク"
          value={content}
          onChange={(e) => setContent(e.target.value)}
          disabled={busy}
        />
        <button className="rounded bg-zinc-900 px-3 py-1 text-white disabled:opacity-40" disabled={busy}>
          {busy ? "追加中…" : "追加"}
        </button>
      </div>
      {error && <p className="mt-1 text-xs text-red-600">{error}</p>}
    </form>
  );
}

export default function App() {
  const { state, refetch } = useQuery(() => repos().todos.list());

  return (
    <main className="mx-auto max-w-xl p-6">
      <h1 className="mb-4 text-xl font-bold">タスク一覧（ひな形の例）</h1>
      <AddForm />

      {state.status === "loading" && <p className="text-sm text-zinc-500">読み込み中…</p>}

      {state.status === "error" && (
        <div className="rounded border border-red-200 bg-red-50 p-3 text-sm">
          <p className="text-red-700">読み込みに失敗しました：{state.error.message}</p>
          <button className="mt-2 underline" onClick={refetch}>
            再読み込み
          </button>
        </div>
      )}

      {state.status === "success" && state.data.length === 0 && (
        <p className="rounded border border-dashed border-zinc-300 p-6 text-center text-sm text-zinc-500">
          タスクはまだありません。上の欄から追加してください。
        </p>
      )}

      {state.status === "success" && state.data.length > 0 && (
        <ul>
          {state.data.map((t) => (
            <TodoRow key={t.id} todo={t} />
          ))}
        </ul>
      )}
    </main>
  );
}
