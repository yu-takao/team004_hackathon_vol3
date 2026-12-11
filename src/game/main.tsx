/**
 * 対戦の画面の入口（game.html から読む）。矢島さんのアプリ（src/App.tsx）に組み込むまでの仮の入口。
 */
import ReactDOM from "react-dom/client";
import "../index.css";
import { GameView } from "./GameView";

ReactDOM.createRoot(document.getElementById("root")!).render(<GameView />);
