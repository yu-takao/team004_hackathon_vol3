/**
 * Repository の Amplify（Gen 2）実装。実装段階で使う。
 *
 * - amplify_outputs.json はサンドボックス起動後に生成される。モック段階ではまだ無いので、
 *   import.meta.glob で「あれば読む」形にしている（無くてもモックのビルドは通る）
 * - スキーマの型（null を含む）→ 画面の型（src/data/types.ts）への変換はここでだけ行う
 *
 * モデルを増やしたら、モックと同じ形で create○○Repository を足して登録する。
 */
import { Amplify } from "aws-amplify";
import { generateClient } from "aws-amplify/data";
import type { Schema } from "../../../amplify/data/resource";
import type { Repositories, TodoRepository } from "../repositories";
import type { Todo } from "../types";

const outputsFiles = import.meta.glob("../../../amplify_outputs.json", {
  eager: true,
  import: "default",
});

type Client = ReturnType<typeof generateClient<Schema>>;
type TodoRecord = Schema["Todo"]["type"];

/** GraphQL のエラーを1つの Error にまとめて投げる */
function unwrap<T>(res: { data: T | null; errors?: ReadonlyArray<{ message: string }> }): T {
  if (res.errors?.length) throw new Error(res.errors.map((e) => e.message).join("\n"));
  if (res.data == null) throw new Error("データが返ってきませんでした");
  return res.data;
}

function toTodo(r: TodoRecord): Todo {
  return {
    id: r.id,
    content: r.content ?? "",
    isDone: r.isDone ?? false,
    assignee: r.assignee ?? null,
    dueDate: r.dueDate ?? null,
  };
}

function createTodoRepository(client: Client): TodoRepository {
  return {
    async list() {
      const items: TodoRecord[] = [];
      let nextToken: string | null | undefined;
      do {
        const res = await client.models.Todo.list({ nextToken });
        if (res.errors?.length) throw new Error(res.errors.map((e) => e.message).join("\n"));
        items.push(...res.data);
        nextToken = res.nextToken;
      } while (nextToken);
      return items.map(toTodo);
    },
    async create(input) {
      return toTodo(unwrap(await client.models.Todo.create(input)));
    },
    async update(id, patch) {
      return toTodo(unwrap(await client.models.Todo.update({ id, ...patch })));
    },
    async remove(id) {
      unwrap(await client.models.Todo.delete({ id }));
    },
  };
}

export function createAmplifyRepositories(): Repositories {
  const outputs = Object.values(outputsFiles)[0];
  if (!outputs) {
    throw new Error(
      "amplify_outputs.json がありません。別のターミナルで `npx ampx sandbox` を起動し、生成されてから開き直してください。",
    );
  }
  Amplify.configure(outputs as Parameters<typeof Amplify.configure>[0]);
  const client = generateClient<Schema>();

  return {
    todos: createTodoRepository(client),
    subscribe(listener) {
      // observeQuery は最初に現在の一覧を1回流すので、2回目以降だけ通知する
      let first = true;
      const sub = client.models.Todo.observeQuery().subscribe({
        next: () => {
          if (first) {
            first = false;
            return;
          }
          listener();
        },
      });
      return () => sub.unsubscribe();
    },
  };
}
