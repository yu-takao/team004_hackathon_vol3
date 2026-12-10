/**
 * ブラウザ内だけで動く小さな「データベース」。モック段階専用。
 *
 * - テーブルごとに行を持ち、追加・更新・削除のたびに変更ログを残す
 * - データパネル（src/dev/DataPanel.tsx）がこのログを時系列で表示する
 * - 遅延・失敗の注入、空にする・初期データに戻す、で画面の各状態を再現する
 */

export type Row = { id: string } & Record<string, unknown>;

export type EventBody =
  | { kind: "insert"; table: string; id: string; after: Row }
  | { kind: "update"; table: string; id: string; before: Row; after: Row }
  | { kind: "delete"; table: string; id: string; before: Row }
  /** シナリオの区切り。run のないステップ（＝何も起きない）もここに残る */
  | { kind: "step"; label: string }
  /** 失敗を注入された操作 */
  | { kind: "error"; table: string; op: string; message: string }
  /** 空にする・初期データに戻す */
  | { kind: "reset"; label: string };

export type ChangeEvent = { seq: number; at: number } & EventBody;

export type MockSettings = {
  /** 1操作あたりの待ち時間（読み込み中の表示を確認するため） */
  latencyMs: number;
  /** 次の1操作だけ失敗させる（エラー表示を確認するため） */
  failNext: boolean;
};

export type Snapshot = {
  tables: Record<string, Row[]>;
  log: ChangeEvent[];
  settings: MockSettings;
};

type Seed = () => Record<string, Array<Record<string, unknown>>>;

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** 変更ログに渡す値は、後から書き換わらないよう複製しておく */
const clone = <T,>(v: T): T => structuredClone(v);

export class MockStore {
  private tables = new Map<string, Map<string, Row>>();
  private counters = new Map<string, number>();
  private log: ChangeEvent[] = [];
  private seq = 0;
  private uiListeners = new Set<() => void>();
  private dataListeners = new Set<() => void>();
  private snapshotCache: Snapshot | null = null;

  settings: MockSettings = { latencyMs: 300, failNext: false };

  constructor(private readonly seed: Seed) {
    this.load(seed());
  }

  // ---- 購読 ---------------------------------------------------------------

  /** データパネル用：ログ・設定・データのどれかが変わったら通知 */
  subscribe = (fn: () => void) => {
    this.uiListeners.add(fn);
    return () => this.uiListeners.delete(fn);
  };

  /** 画面用：データが変わったときだけ通知（設定変更では再取得しない） */
  onDataChange = (fn: () => void) => {
    this.dataListeners.add(fn);
    return () => this.dataListeners.delete(fn);
  };

  getSnapshot = (): Snapshot => {
    if (!this.snapshotCache) {
      const tables: Record<string, Row[]> = {};
      for (const [name, rows] of this.tables) tables[name] = [...rows.values()];
      this.snapshotCache = { tables, log: [...this.log], settings: { ...this.settings } };
    }
    return this.snapshotCache;
  };

  private notify(dataChanged: boolean) {
    this.snapshotCache = null;
    this.uiListeners.forEach((fn) => fn());
    if (dataChanged) this.dataListeners.forEach((fn) => fn());
  }

  private push(e: EventBody) {
    this.log.push({ ...e, seq: ++this.seq, at: Date.now() });
  }

  // ---- 読み書き -----------------------------------------------------------

  private table(name: string) {
    let t = this.tables.get(name);
    if (!t) {
      t = new Map();
      this.tables.set(name, t);
    }
    return t;
  }

  /** 読みやすい連番の id（例: todo-003）。差分を目で追いやすくするため */
  private nextId(table: string) {
    const n = (this.counters.get(table) ?? 0) + 1;
    this.counters.set(table, n);
    return `${table.toLowerCase()}-${String(n).padStart(3, "0")}`;
  }

  rows(table: string): Row[] {
    return [...this.table(table).values()].map(clone);
  }

  get(table: string, id: string): Row | undefined {
    const row = this.table(table).get(id);
    return row && clone(row);
  }

  insert(table: string, values: Record<string, unknown>): Row {
    const row: Row = { ...clone(values), id: this.nextId(table) };
    this.table(table).set(row.id, row);
    this.push({ kind: "insert", table, id: row.id, after: clone(row) });
    this.notify(true);
    return clone(row);
  }

  update(table: string, id: string, patch: Record<string, unknown>): Row {
    const t = this.table(table);
    const before = t.get(id);
    if (!before) throw new Error(`${table} に id=${id} の行がありません`);
    const after: Row = { ...before, ...clone(patch), id };
    t.set(id, after);
    this.push({ kind: "update", table, id, before: clone(before), after: clone(after) });
    this.notify(true);
    return clone(after);
  }

  delete(table: string, id: string): void {
    const t = this.table(table);
    const before = t.get(id);
    if (!before) throw new Error(`${table} に id=${id} の行がありません`);
    t.delete(id);
    this.push({ kind: "delete", table, id, before: clone(before) });
    this.notify(true);
  }

  /**
   * Repository から呼ぶ共通の包み。待ち時間と失敗の注入をここで行う。
   * 失敗させた操作はログに error として残る。
   */
  async run<T>(table: string, op: string, fn: () => T): Promise<T> {
    if (this.settings.latencyMs > 0) await sleep(this.settings.latencyMs);
    if (this.settings.failNext) {
      this.settings = { ...this.settings, failNext: false };
      const message = `（モック）${table}.${op} を失敗させました`;
      this.push({ kind: "error", table, op, message });
      this.notify(false);
      throw new Error(message);
    }
    return fn();
  }

  // ---- データパネルからの操作 ----------------------------------------------

  setSettings(patch: Partial<MockSettings>) {
    this.settings = { ...this.settings, ...patch };
    this.notify(false);
  }

  step(label: string) {
    this.push({ kind: "step", label });
    this.notify(false);
  }

  /** 初期データ（fixtures）に戻す。ログは残すかどうか選べる */
  reset({ clearLog = false }: { clearLog?: boolean } = {}) {
    this.tables.clear();
    this.counters.clear();
    if (clearLog) this.log = [];
    this.load(this.seed());
    this.push({ kind: "reset", label: "初期データに戻す" });
    this.notify(true);
  }

  /** 全テーブルを空にする（空の状態の表示を確認するため） */
  clear() {
    for (const t of this.tables.values()) t.clear();
    this.push({ kind: "reset", label: "全テーブルを空にする" });
    this.notify(true);
  }

  clearLog() {
    this.log = [];
    this.notify(false);
  }

  private load(data: ReturnType<Seed>) {
    for (const [table, rows] of Object.entries(data)) {
      const t = this.table(table);
      for (const values of rows) {
        const row: Row = { ...clone(values), id: this.nextId(table) };
        t.set(row.id, row);
      }
    }
  }
}
