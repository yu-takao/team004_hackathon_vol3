// 録画（web/input/out/rec-*.json）を数え役に流し、数えた回数を出す。閾値を詰めるときに使う。
//   node web/input/replay.mjs                    全部の録画
//   node web/input/replay.mjs rec-153012-squat.json --trace squat   値の動きも出す
import { readFileSync, readdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { RepCounter, EXERCISES } from "./reps.js";

const OUT = join(dirname(fileURLToPath(import.meta.url)), "out");
const args = process.argv.slice(2);
const ti = args.indexOf("--trace");
const trace = ti >= 0 ? args.splice(ti, 2)[1] : null;
const files = args.length ? args : readdirSync(OUT).filter((f) => f.startsWith("rec-")).sort();

for (const f of files) {
  const rec = JSON.parse(readFileSync(join(OUT, f), "utf-8"));
  const counters = { 1: new RepCounter(), 2: new RepCounter() };
  const t0 = rec.frames[0]?.t ?? 0;
  for (const fr of rec.frames) {
    for (const p of fr.people) {
      const done = counters[p.player].update(fr.t, p.w, p.lm);
      if (trace && p.player === 1) {
        const v = EXERCISES[trace].keys.map((k) => counters[1].values[k]?.toFixed(3) ?? "-").join(" ");
        console.log(`${(fr.t - t0).toFixed(2).padStart(6)}  ${v}${done.includes(trace) ? "  ← 1回" : ""}`);
      }
    }
  }
  const dur = (rec.frames.at(-1)?.t ?? t0) - t0;
  console.log(`${f}（${rec.label}、${dur.toFixed(1)}秒、${rec.frames.length}コマ）`,
    [1, 2].map((pid) => `${pid}P ${JSON.stringify(counters[pid].counts)}`).join("  "));
}
