import { type ClientSchema, a, defineData } from "@aws-amplify/backend";

/**
 * Amplify Data のスキーマ。
 *
 * モックドリブンでは、ここはモックの後に作る（/mock-to-spec が「スキーマ案」を出す）。
 * 画面の型は src/data/types.ts にあり、変換は src/data/amplify/ で行う。
 *
 * Todo はひな形の例（src/data/types.ts の Todo に対応）。
 */
const schema = a.schema({
  Todo: a
    .model({
      content: a.string(),
      isDone: a.boolean(),
      assignee: a.string(),
      dueDate: a.date(),
    })
    .authorization((allow) => [allow.publicApiKey()]),
});

export type Schema = ClientSchema<typeof schema>;

export const data = defineData({
  schema,
  authorizationModes: {
    defaultAuthorizationMode: "apiKey",
    apiKeyAuthorizationMode: {
      expiresInDays: 30,
    },
  },
});
