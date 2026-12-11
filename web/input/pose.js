// カメラと MediaPipe の姿勢検出（髙尾さん）。ゲームの画面（input.js）と試験台（dev.html）で共有する。
// React（src/）からも読めるように、画面の部品には依存しない。
import { PoseLandmarker, FilesetResolver } from "@mediapipe/tasks-vision";

const WASM = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.3.0/wasm";
// モデルは手元（web/input/models/）を先に使う。会場の回線が遅くても動くように。無ければ Google から取る
const MODELS = {
  lite: ["/input/models/pose_landmarker_lite.task",
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"],
  full: ["/input/models/pose_landmarker_full.task",
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task"],
};

export async function openCamera(video, { width = 1280, height = 720 } = {}) {
  video.autoplay = true;
  video.playsInline = true;
  video.muted = true;
  video.srcObject = await navigator.mediaDevices.getUserMedia({ video: { width, height } });
  await video.play();
  return video;
}

export async function createPose({ model = "full", numPoses = 1 } = {}) {
  const files = await FilesetResolver.forVisionTasks(WASM);
  let lastErr;
  for (const path of MODELS[model]) {
    for (const delegate of ["GPU", "CPU"]) {
      try {
        return await PoseLandmarker.createFromOptions(files, {
          baseOptions: { modelAssetPath: path, delegate },
          runningMode: "VIDEO",
          numPoses,
        });
      } catch (e) { lastErr = e; }
    }
  }
  throw lastErr;
}

// 1画面に1人（12/11 髙尾さん）。カメラの前の人を、この画面のプレイヤー（player）として返す。
// 返すのは { player, lm, w } か null。lm は画像の座標（0〜1）、w は腰の中心を原点にした実寸（m、y が下）。
export function personOf(res, player = 1) {
  if (!res.landmarks.length) return null;
  return { player, lm: res.landmarks[0], w: res.worldLandmarks[0] };
}

// この画面のプレイヤーの番号。URL の ?player=2 で 2P。付けなければ 1P
export function screenPlayer() {
  return Number(new URLSearchParams(location.search).get("player")) === 2 ? 2 : 1;
}

// 骨格の線（試験台とゲームの画面の小窓で描く）
export const BONES = [[11, 12], [11, 13], [13, 15], [12, 14], [14, 16], [11, 23], [12, 24], [23, 24],
  [23, 25], [25, 27], [24, 26], [26, 28]];
