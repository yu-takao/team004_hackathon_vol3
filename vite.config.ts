import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import basicSsl from "@vitejs/plugin-basic-ssl";

// https://vitejs.dev/config/
// npm run dev:lan … 2人で遊ぶとき。同じ Wi-Fi の別の PC から https://<この PC のアドレス>:5173/game.html?player=2&cam で開ける
// （別の PC でカメラを使うには https が要る。証明書は仮のものなので、ブラウザの警告は「詳細設定 → このサイトに進む」で進める）
// 中継先のサーバー。ふだんは localhost:8090。別のポートで動かすときは GAME_SERVER=localhost:8091 npm run dev
const SERVER = process.env.GAME_SERVER ?? "localhost:8090";

export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss(), ...(mode === "lan" ? [basicSsl()] : [])],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  // 対戦の画面（game.html）から、Python のサーバー（server/main.py・mock/server.py、ポート 8090）の WebSocket へ中継する
  server: {
    proxy: {
      "/ws": { target: `ws://${SERVER}`, ws: true },
      "/input": `http://${SERVER}`, // 姿勢のモデル（web/input/models/）と筋トレの試験台（/input/dev.html）
      "/dev": `http://${SERVER}`,
    },
  },
  build: {
    rollupOptions: {
      input: {
        main: path.resolve(__dirname, "index.html"),
        game: path.resolve(__dirname, "game.html"),
      },
    },
  },
}));
