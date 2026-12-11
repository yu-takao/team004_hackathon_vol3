// 画面の入口（矢島さん）。サーバーとつなぎ、3D の空間・UI・入力を組み合わせる。
import { createScene } from "./scene/scene.js";
import { createUI } from "./ui/ui.js";
import { startInput } from "./input/input.js";

const parts = await (await fetch("/mock/robot_parts.json")).json();
const scene = createScene(document.getElementById("stage"), parts);
const ui = createUI(document.getElementById("ui"), parts);

let ws;
const send = (msg) => { if (ws && ws.readyState === 1) ws.send(JSON.stringify(msg)); };

function connect() {
  ws = new WebSocket(`ws://${location.host}/ws`);
  ws.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    if (msg.type === "frame") { scene.update(msg); ui.update(msg); }
    else if (msg.type === "event") { scene.onEvent?.(msg); ui.onEvent(msg); }
  };
  ws.onclose = () => { ui.setStatus("サーバーとつながっていません。再接続します…"); setTimeout(connect, 1000); };
  ws.onopen = () => ui.setStatus("");
}
connect();

ui.onStart(() => send({ type: "start" }));
startInput(send, ui);
