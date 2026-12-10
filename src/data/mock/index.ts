/**
 * Repository のモック実装。src/data/repositories.ts のインターフェースに合わせる。
 * モデルを増やしたら、同じ形で create○○Repository を足して createMockRepositories に登録する。
 */
import type { Repositories, TodoRepository } from "../repositories";
import type { Todo } from "../types";
import { db } from "./db";

const TABLE = "Todo";

const todos: TodoRepository = {
  list: () => db.run(TABLE, "list", () => db.rows(TABLE) as Todo[]),
  create: (input) => db.run(TABLE, "create", () => db.insert(TABLE, input) as Todo),
  update: (id, patch) => db.run(TABLE, "update", () => db.update(TABLE, id, patch) as Todo),
  remove: (id) => db.run(TABLE, "remove", () => db.delete(TABLE, id)),
};

export function createMockRepositories(): Repositories {
  return {
    todos,
    subscribe: db.onDataChange,
  };
}
