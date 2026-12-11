import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  // 対戦の画面（game.html）から、Python のサーバー（server/main.py・mock/server.py、ポート 8090）の WebSocket へ中継する
  server: {
    proxy: {
      "/ws": { target: "ws://localhost:8090", ws: true },
      "/input": "http://localhost:8090", // 姿勢のモデル（web/input/models/）と筋トレの試験台（/input/dev.html）
      "/dev": "http://localhost:8090",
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
});
