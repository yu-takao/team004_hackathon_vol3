// UI（矢島さん）：場面・残り時間・本数・筋肉量の表示と、出来事の演出。今は文字と棒だけの仮のもの。
const PHASE = { lobby: "待ち", training: "筋トレタイム", fight: "対戦", round_end: "1本", result: "結果" };
const GROUP = { arm_l: "左腕", arm_r: "右腕", leg_l: "左脚", leg_r: "右脚", torso: "胴" };

export function createUI(el, parts) {
  el.innerHTML = `
    <div class="top"><span class="phase"></span><span class="time"></span><span class="score"></span></div>
    <div class="side p1"></div><div class="side p2"></div>
    <button class="start">スタート</button>
    <div class="toast"></div>
    <div class="status"></div>
    <div class="cam"></div>
    <div class="help"></div>`;
  const $ = (s) => el.querySelector(s);
  let startCb = () => {};
  $(".start").onclick = () => startCb();

  function bars(pl) {
    return `<h3>${pl.id}P <small>${pl.mass}kg</small></h3>` + parts.groups.map((g) => {
      const v = pl.muscle[g];
      return `<div class="bar"><span>${GROUP[g]}</span><i style="width:${Math.min(100, v * 50)}%"></i><b>${v.toFixed(2)}</b></div>`;
    }).join("");
  }

  let toastTimer;
  function toast(text) {
    $(".toast").textContent = text;
    $(".toast").classList.add("on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => $(".toast").classList.remove("on"), 1200);
  }

  return {
    onStart(cb) { startCb = cb; },
    setStatus(text) { $(".status").textContent = text; },
    setHelp(text) { $(".help").textContent = text; },
    camEl() { return $(".cam"); },
    update(f) {
      $(".phase").textContent = PHASE[f.phase] ?? f.phase;
      $(".time").textContent = f.phase === "lobby" || f.phase === "result" ? "" : Math.ceil(f.time_left);
      $(".score").textContent = `${f.score[0]} - ${f.score[1]}`;
      $(".start").style.display = f.phase === "lobby" || f.phase === "result" ? "" : "none";
      for (const pl of f.players) $(`.p${pl.id}`).innerHTML = bars(pl);
    },
    onEvent(e) {
      if (e.kind === "phase") toast(PHASE[e.phase] ?? e.phase);
      else if (e.kind === "ring_out") toast(`${e.player}P 場外！`);
      else if (e.kind === "part_off") toast(`${e.player}P の部位がとれた`);
      else if (e.kind === "round_end") toast(`${e.winner}P が1本（${e.reason === "ring_out" ? "場外" : "時間切れ"}）`);
      else if (e.kind === "result") toast(`${e.winner}P の勝ち！`);
    },
  };
}
