import { StrictMode, type ComponentType } from "react";
import ReactDOM from "react-dom/client";
import App from "./App.tsx";
import "./index.css";
import { dataSource, initRepositories } from "./data/repositories";

const root = ReactDOM.createRoot(document.getElementById("root")!);

async function start() {
  await initRepositories();

  // モックのときだけデータの動きパネルを読み込む（Amplify のときは本番と同じ見た目）
  let Panel: ComponentType | null = null;
  if (dataSource === "mock") {
    Panel = (await import("./dev/DataPanel")).DataPanel;
  }

  root.render(
    <StrictMode>
      {Panel ? (
        <div className="flex min-h-screen">
          <div className="min-w-0 flex-1">
            <App />
          </div>
          <Panel />
        </div>
      ) : (
        <App />
      )}
    </StrictMode>,
  );
}

start().catch((e: unknown) => {
  root.render(
    <pre style={{ padding: 24, color: "#b91c1c", whiteSpace: "pre-wrap" }}>
      起動に失敗しました：{e instanceof Error ? e.message : String(e)}
    </pre>,
  );
});
