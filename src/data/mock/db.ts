import { createFixtures } from "./fixtures";
import { MockStore } from "./store";

/** モック段階のデータの実体（シングルトン）。ページを再読み込みすると初期データに戻る */
export const db = new MockStore(createFixtures);
