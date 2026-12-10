import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { repos } from "./repositories";

export type QueryState<T> =
  | { status: "loading" }
  | { status: "error"; error: Error }
  | { status: "success"; data: T };

/**
 * 読み込み・エラー・成功の3状態を持つ最小のデータ取得フック。
 * 画面は必ずこの3状態（＋データが空のとき）を描き分ける。
 * 状態はモックのデータパネル（遅延・失敗・空にする）で再現できる。
 *
 * データが変わると（repos().subscribe）表示を保ったまま裏で取り直す。
 * なので画面側で追加・更新のあとに refetch を呼ぶ必要はない。
 */
export function useQuery<T>(fetcher: () => Promise<T>) {
  const [state, setState] = useState<QueryState<T>>({ status: "loading" });
  const fetcherRef = useRef(fetcher);
  useLayoutEffect(() => {
    fetcherRef.current = fetcher;
  });

  /** 表示を保ったまま取り直す（結果が来てから状態を変える） */
  const refresh = useCallback(async () => {
    try {
      const data = await fetcherRef.current();
      setState({ status: "success", data });
    } catch (e) {
      setState({ status: "error", error: e instanceof Error ? e : new Error(String(e)) });
    }
  }, []);

  /** 読み込み中の表示に戻してから取り直す（エラー画面の「再読み込み」用） */
  const refetch = useCallback(() => {
    setState({ status: "loading" });
    void refresh();
  }, [refresh]);

  useEffect(() => {
    void refresh();
    return repos().subscribe(() => void refresh());
  }, [refresh]);

  return { state, refetch };
}
