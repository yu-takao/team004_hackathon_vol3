/**
 * モック段階専用の「データの動き」パネル。画面の右側に常に出しておく。
 *
 *  - 動き:     追加・更新・削除を時系列で表示（更新は変わった項目だけ before → after）
 *  - テーブル: 今のデータをそのまま表で表示
 *  - シナリオ: src/data/mock/scenarios.ts の時系列シナリオを1ステップずつ進める
 *  - 上部の操作: 待ち時間・次の操作を失敗させる・空にする・初期データに戻す
 *
 * VITE_DATA_SOURCE=amplify のときは読み込まれない（main.tsx）。
 */
import { useState, useSyncExternalStore } from "react";
import { db } from "../data/mock/db";
import { scenarios } from "../data/mock/scenarios";
import type { ChangeEvent, Row } from "../data/mock/store";
import { repos } from "../data/repositories";

type Tab = "flow" | "tables" | "scenario";

const fmtTime = (at: number) =>
  new Date(at).toLocaleTimeString("ja-JP", { hour12: false });

const fmtValue = (v: unknown) =>
  v === null || v === undefined ? "（なし）" : typeof v === "object" ? JSON.stringify(v) : String(v);

function changedKeys(before: Row, after: Row) {
  const keys = new Set([...Object.keys(before), ...Object.keys(after)]);
  return [...keys].filter((k) => JSON.stringify(before[k]) !== JSON.stringify(after[k]));
}

const KIND_STYLE: Record<ChangeEvent["kind"], { label: string; cls: string }> = {
  insert: { label: "追加", cls: "bg-emerald-100 text-emerald-800" },
  update: { label: "更新", cls: "bg-amber-100 text-amber-800" },
  delete: { label: "削除", cls: "bg-rose-100 text-rose-800" },
  error: { label: "失敗", cls: "bg-red-600 text-white" },
  step: { label: "ステップ", cls: "bg-sky-100 text-sky-800" },
  reset: { label: "リセット", cls: "bg-zinc-200 text-zinc-700" },
};

function EventItem({ e }: { e: ChangeEvent }) {
  const style = KIND_STYLE[e.kind];
  if (e.kind === "step" || e.kind === "reset") {
    return (
      <li className="my-2 flex items-center gap-2 text-xs text-zinc-600">
        <span className="h-px flex-1 bg-zinc-300" />
        <span className={`rounded px-1.5 py-0.5 ${style.cls}`}>{style.label}</span>
        <span className="font-medium">{e.label}</span>
        <span className="h-px flex-1 bg-zinc-300" />
      </li>
    );
  }
  return (
    <li className="rounded border border-zinc-200 bg-white p-2 text-xs">
      <div className="mb-1 flex items-center gap-2">
        <span className="tabular-nums text-zinc-400">#{e.seq}</span>
        <span className="tabular-nums text-zinc-400">{fmtTime(e.at)}</span>
        <span className={`rounded px-1.5 py-0.5 font-medium ${style.cls}`}>{style.label}</span>
        <span className="font-mono">
          {e.table}
          {"id" in e ? ` / ${e.id}` : ""}
        </span>
      </div>
      {e.kind === "insert" && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-2 font-mono text-emerald-700">
          {Object.entries(e.after)
            .filter(([k]) => k !== "id")
            .map(([k, v]) => (
              <Fragment key={k} k={k} v={`+ ${fmtValue(v)}`} />
            ))}
        </dl>
      )}
      {e.kind === "update" && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-2 font-mono">
          {changedKeys(e.before, e.after).map((k) => (
            <Fragment
              key={k}
              k={k}
              v={
                <>
                  <span className="text-rose-600 line-through">{fmtValue(e.before[k])}</span>
                  {" → "}
                  <span className="text-emerald-700">{fmtValue(e.after[k])}</span>
                </>
              }
            />
          ))}
        </dl>
      )}
      {e.kind === "delete" && (
        <p className="font-mono text-rose-600 line-through">
          {Object.entries(e.before)
            .filter(([k]) => k !== "id")
            .map(([k, v]) => `${k}=${fmtValue(v)}`)
            .join(", ")}
        </p>
      )}
      {e.kind === "error" && <p className="text-red-700">{e.message}</p>}
    </li>
  );
}

function Fragment({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <>
      <dt className="text-zinc-500">{k}</dt>
      <dd className="break-all">{v}</dd>
    </>
  );
}

function TableView({ name, rows, recentIds }: { name: string; rows: Row[]; recentIds: Set<string> }) {
  const cols = [...new Set(rows.flatMap((r) => Object.keys(r)))];
  return (
    <section className="mb-4">
      <h3 className="mb-1 text-xs font-semibold">
        {name} <span className="font-normal text-zinc-500">（{rows.length}行）</span>
      </h3>
      {rows.length === 0 ? (
        <p className="text-xs text-zinc-500">行がありません</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse font-mono text-[11px]">
            <thead>
              <tr>
                {cols.map((c) => (
                  <th key={c} className="border-b border-zinc-300 px-1 py-0.5 text-left text-zinc-500">
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className={recentIds.has(r.id) ? "bg-amber-50" : ""}>
                  {cols.map((c) => (
                    <td key={c} className="border-b border-zinc-100 px-1 py-0.5 whitespace-nowrap">
                      {fmtValue(r[c])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function ScenarioView() {
  const [index, setIndex] = useState(0);
  const [pos, setPos] = useState(0);
  const [running, setRunning] = useState(false);
  const scenario = scenarios[index];

  if (!scenario) return <p className="text-xs text-zinc-500">シナリオがありません（scenarios.ts）</p>;

  const restart = () => {
    db.reset({ clearLog: true });
    db.step(`シナリオ開始：${scenario.name}`);
    setPos(0);
  };

  const next = async () => {
    const step = scenario.steps[pos];
    if (!step) return;
    setRunning(true);
    db.step(`${pos + 1}. ${step.label}`);
    try {
      await step.run?.(repos());
    } catch {
      // 失敗はストアのログに残る
    } finally {
      setRunning(false);
      setPos(pos + 1);
    }
  };

  return (
    <div className="text-xs">
      <select
        className="mb-2 w-full rounded border border-zinc-300 bg-white p-1"
        value={index}
        onChange={(e) => {
          setIndex(Number(e.target.value));
          setPos(0);
        }}
      >
        {scenarios.map((s, i) => (
          <option key={s.name} value={i}>
            {s.name}
          </option>
        ))}
      </select>
      {scenario.description && <p className="mb-2 text-zinc-600">{scenario.description}</p>}
      <ol className="mb-3 space-y-1">
        {scenario.steps.map((s, i) => (
          <li
            key={s.label}
            className={`rounded px-2 py-1 ${
              i < pos ? "text-zinc-400 line-through" : i === pos ? "bg-sky-50 font-medium" : ""
            }`}
          >
            {i + 1}. {s.label}
            {!s.run && <span className="ml-1 text-zinc-400">（何も起きない）</span>}
          </li>
        ))}
      </ol>
      <div className="flex gap-2">
        <button className="rounded border border-zinc-300 px-2 py-1" onClick={restart}>
          最初から
        </button>
        <button
          className="rounded bg-zinc-900 px-2 py-1 text-white disabled:opacity-40"
          onClick={next}
          disabled={running || pos >= scenario.steps.length}
        >
          {pos >= scenario.steps.length ? "完了" : "次のステップ"}
        </button>
      </div>
      <p className="mt-2 text-zinc-500">「動き」タブで、ステップごとのデータの変化を確認できます。</p>
    </div>
  );
}

export function DataPanel() {
  const snap = useSyncExternalStore(db.subscribe, db.getSnapshot);
  const [open, setOpen] = useState(true);
  const [tab, setTab] = useState<Tab>("flow");

  if (!open) {
    return (
      <button
        className="fixed right-2 bottom-2 rounded-full bg-zinc-900 px-3 py-1.5 text-xs text-white shadow"
        onClick={() => setOpen(true)}
      >
        データの動きを開く
      </button>
    );
  }

  const last = snap.log.at(-1);
  const recentIds = new Set(last && "id" in last ? [last.id] : []);

  return (
    <aside className="sticky top-0 flex h-screen w-[420px] shrink-0 flex-col border-l border-zinc-200 bg-zinc-50">
      <header className="flex items-center justify-between border-b border-zinc-200 px-3 py-2">
        <h2 className="text-sm font-semibold">
          データの動き <span className="text-xs font-normal text-zinc-500">（モック）</span>
        </h2>
        <button className="text-xs text-zinc-500" onClick={() => setOpen(false)}>
          閉じる
        </button>
      </header>

      <div className="flex flex-wrap items-center gap-2 border-b border-zinc-200 px-3 py-2 text-xs">
        <label className="flex items-center gap-1">
          待ち時間
          <select
            className="rounded border border-zinc-300 bg-white p-0.5"
            value={snap.settings.latencyMs}
            onChange={(e) => db.setSettings({ latencyMs: Number(e.target.value) })}
          >
            <option value={0}>なし</option>
            <option value={300}>0.3秒</option>
            <option value={1500}>1.5秒</option>
            <option value={5000}>5秒</option>
          </select>
        </label>
        <label className="flex items-center gap-1">
          <input
            type="checkbox"
            checked={snap.settings.failNext}
            onChange={(e) => db.setSettings({ failNext: e.target.checked })}
          />
          次の操作を失敗させる
        </label>
        <button className="rounded border border-zinc-300 bg-white px-1.5 py-0.5" onClick={() => db.clear()}>
          空にする
        </button>
        <button className="rounded border border-zinc-300 bg-white px-1.5 py-0.5" onClick={() => db.reset()}>
          初期データに戻す
        </button>
      </div>

      <nav className="flex border-b border-zinc-200 text-xs">
        {(
          [
            ["flow", `動き（${snap.log.length}）`],
            ["tables", "テーブル"],
            ["scenario", "シナリオ"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            className={`flex-1 py-1.5 ${tab === key ? "border-b-2 border-zinc-900 font-semibold" : "text-zinc-500"}`}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </nav>

      <div className="flex-1 overflow-y-auto p-3">
        {tab === "flow" && (
          <>
            <div className="mb-2 flex justify-end">
              <button className="text-xs text-zinc-500 underline" onClick={() => db.clearLog()}>
                ログを消す
              </button>
            </div>
            {snap.log.length === 0 ? (
              <p className="text-xs text-zinc-500">まだ何も起きていません。画面を操作するか、シナリオを進めてください。</p>
            ) : (
              <ol className="space-y-1.5">
                {[...snap.log].reverse().map((e) => (
                  <EventItem key={e.seq} e={e} />
                ))}
              </ol>
            )}
          </>
        )}
        {tab === "tables" &&
          Object.entries(snap.tables).map(([name, rows]) => (
            <TableView key={name} name={name} rows={rows} recentIds={recentIds} />
          ))}
        {tab === "scenario" && <ScenarioView />}
      </div>
    </aside>
  );
}
