/**
 * サーバー（Python、server/main.py か mock/server.py）とのつなぎ。WebSocket の /ws。
 * 開発中は Vite が /ws を localhost:8090 へ中継する（vite.config.ts の server.proxy）。
 */
import { ME, type Frame, type GameEvent, type InputMsg } from "./types";

export interface Connection {
  send(msg: InputMsg): void;
  close(): void;
}

export function connect(handlers: {
  onFrame(f: Frame): void;
  onEvent(e: GameEvent): void;
  onStatus(text: string): void;
}): Connection {
  let ws: WebSocket | null = null;
  let closed = false;
  let retry: ReturnType<typeof setTimeout> | undefined;

  function open() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.onopen = () => {
      handlers.onStatus("");
      ws?.send(JSON.stringify({ type: "join", player: ME })); // この画面が何Pか
    };
    ws.onmessage = (e) => {
      const msg = JSON.parse(e.data as string);
      if (msg.type === "frame") handlers.onFrame(msg as Frame);
      else if (msg.type === "event") handlers.onEvent(msg as GameEvent);
    };
    ws.onclose = () => {
      if (closed) return;
      handlers.onStatus("サーバーとつながっていません（uv run python -m mock.server を起動）。再接続します…");
      retry = setTimeout(open, 1000);
    };
  }
  open();

  return {
    send(msg) {
      if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
    },
    close() {
      closed = true;
      clearTimeout(retry);
      ws?.close();
    },
  };
}
