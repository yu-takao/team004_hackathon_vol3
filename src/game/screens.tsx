/**
 * 待ちの画面に重ねる、1P・2P の画面がつながっているかの表示（2人で遊ぶとき用）。仮の見た目。
 */
import { ME, type Frame, type PlayerId } from "./types";

export function ClientsBadge({ frame }: { frame: Frame | null }) {
  const c = frame?.clients ?? { "1": ME === 1, "2": ME === 2 };
  const other: PlayerId = ME === 1 ? 2 : 1;
  const both = c["1"] && c["2"];
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-6 z-10 flex flex-col items-center gap-1 font-sans text-sm font-bold text-white">
      <div className="flex gap-3">
        {([1, 2] as PlayerId[]).map((p) => {
          const on = c[String(p) as "1" | "2"];
          return (
            <span key={p} className={`rounded-full border-2 border-black px-3 py-0.5 ${on ? "bg-lime-400 text-black" : "bg-black/60 text-zinc-300"}`}>
              {p}P {on ? "つながっています" : "待っています"}
            </span>
          );
        })}
      </div>
      {!both && (
        <span className="rounded-full bg-black/60 px-3 py-0.5">
          {other}P の人は {location.origin}{location.pathname}?player={other}&cam を開く（1台で試すときは、そのままスタート）
        </span>
      )}
    </div>
  );
}
