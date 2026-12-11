/**
 * 3D の空間（佐藤さん）：土俵・光・カメラと、1コマの位置をロボットに写す。
 * 物理の座標（x・y が地面、z が上）を、three.js の座標（x・z が地面、y が上）に (x, y, z) → (x, z, -y) で写す。
 * 舞台は Blender で作った形（assets/arena/canyon.glb：谷の真ん中の岩の柱と、その上の八角形の土俵）を読む。
 * 体は、assets/robot/ のアバター（1P アヒル、2P ニワトリ。物理の体の寸法に合わせてある）で描く。腕・脚は筋肉量の段階で太る
 * （assets/robot/muscle_look.json）。モデルを読み終えるまでは、MuJoCo の当たり判定と同じ形の棒人間で描く（sim/robot.xml の寸法）。
 * カメラは、この画面の人（1P、2P の画面は URL に ?player=2）のロボットの背後の上から、相手の方を見下ろす。
 */
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import chickenUrl from "../../assets/robot/chicken.glb?url";
import duckUrl from "../../assets/robot/duck.glb?url";
import { MORPH, STEPS, muscleStep } from "./muscleLook";
import type { Frame, GameEvent, Group, PlayerId } from "./types";

const AVATAR_URL: Record<PlayerId, string> = { 1: duckUrl, 2: chickenUrl };

const COLORS: Record<PlayerId, number> = { 1: 0x2f7dd1, 2: 0xd1442f }; // 1P 青、2P 赤（UI と同じ）

// 背後から見下ろすカメラ（物理の座標、m）。sep は2体の腰と腰の距離
const CAM_BACK = (sep: number) => 2.8 + 0.3 * Math.min(sep, 8); // 自分の腰から後ろへ
const CAM_UP = (sep: number) => 4.6 + 0.4 * Math.min(sep, 8); // 高さ（見下ろす角度は約 45°）
const CAM_AHEAD = (sep: number) => Math.min(0.7 + 0.5 * sep, 3.5); // 見る先：自分の腰から相手の方へ
const CAM_AIM_Z = 0.5; // 見る先の高さ
const CAM_TURN = 2.5; // 回り込む速さ（1/秒）。相手が回り込んでも、ゆっくり背後へつく
const GLOVE = 0xf2f2ee, JOINT = 0x383a42, VISOR = 0x0d0f14;

export interface GameScene {
  update(frame: Frame): void;
  onEvent(ev: GameEvent): void;
  dispose(): void;
}

type Vec3 = [number, number, number];
/** 物理の向き (x, y, z) を three の向きへ */
const P = (x: number, y: number, z: number) => new THREE.Vector3(x, z, -y);

/**
 * 部位ごとの形。位置は部位の中心から（物理の座標、m）。sim/arena.py の PART_BODY と sim/robot.xml に合わせてある。
 * cap: 縦のカプセル [半径, 下端, 上端]、capY: 横（y）のカプセル [半径, y の幅の半分]、ball: 球、ellipsoid: だ円体、box: 箱（半分の大きさ）
 */
interface Item {
  cap?: Vec3;
  capY?: [number, number];
  ball?: number;
  ellipsoid?: Vec3;
  box?: Vec3;
  at?: Vec3;
  color?: number;
}
const SHAPES: Record<string, { group: Group | null; items: Item[] }> = {
  pelvis: { group: null, items: [{ capY: [0.09, 0.09] }] },
  torso: {
    group: null,
    items: [
      { cap: [0.11, -0.12, 0.12] },
      { capY: [0.05, 0.21], at: [-0.005, 0, 0.17] },
      { cap: [0.035, 0.21, 0.28], color: JOINT },
    ],
  },
  head: { group: null, items: [{ ball: 0.105 }, { ellipsoid: [0.025, 0.068, 0.028], at: [0.08, 0, 0.015], color: VISOR }] },
  upper_arm_l: { group: "arm_l", items: [{ ball: 0.055, at: [0, 0, 0.115], color: JOINT }, { cap: [0.045, -0.125, 0.085] }] },
  upper_arm_r: { group: "arm_r", items: [{ ball: 0.055, at: [0, 0, 0.115], color: JOINT }, { cap: [0.045, -0.125, 0.085] }] },
  lower_arm_l: {
    group: "arm_l",
    items: [
      { ball: 0.04, at: [0, 0, 0.155], color: JOINT },
      { cap: [0.038, -0.055, 0.125] },
      { box: [0.047, 0.04, 0.05], at: [0, 0, -0.145], color: GLOVE },
    ],
  },
  lower_arm_r: {
    group: "arm_r",
    items: [
      { ball: 0.04, at: [0, 0, 0.155], color: JOINT },
      { cap: [0.038, -0.055, 0.125] },
      { box: [0.047, 0.04, 0.05], at: [0, 0, -0.145], color: GLOVE },
    ],
  },
  thigh_l: { group: "leg_l", items: [{ ball: 0.06, at: [0, 0, 0.19], color: JOINT }, { cap: [0.07, -0.18, 0.14] }] },
  thigh_r: { group: "leg_r", items: [{ ball: 0.06, at: [0, 0, 0.19], color: JOINT }, { cap: [0.07, -0.18, 0.14] }] },
  shin_l: { group: "leg_l", items: [{ ball: 0.052, at: [0, 0, 0.183], color: JOINT }, { cap: [0.048, -0.187, 0.143] }] },
  shin_r: { group: "leg_r", items: [{ ball: 0.052, at: [0, 0, 0.183], color: JOINT }, { cap: [0.048, -0.187, 0.143] }] },
  foot_l: { group: "leg_l", items: [{ ball: 0.038, at: [-0.06, 0, 0.06], color: JOINT }, { box: [0.125, 0.05, 0.02], color: JOINT }] },
  foot_r: { group: "leg_r", items: [{ ball: 0.038, at: [-0.06, 0, 0.06], color: JOINT }, { box: [0.125, 0.05, 0.02], color: JOINT }] },
};

interface PartView {
  root: THREE.Group;
  thick: THREE.Group; // 筋肉量で太さを変える分（関節の球は変えない）。アバターでは使わない
  group: Group | null;
  morphs?: { mesh: THREE.Mesh; index: number }[]; // アバター：筋肉量で太らせる形のキー
  shown?: number; // アバター：いま見せている太さ（段階の weight へなめらかに近づける）
}

export function createScene(el: HTMLElement): GameScene {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(devicePixelRatio);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  el.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  // 空：上は濃い青、地平線は明るい水色
  const sky = document.createElement("canvas");
  sky.width = 2;
  sky.height = 256;
  const g2 = sky.getContext("2d")!;
  const grad = g2.createLinearGradient(0, 0, 0, 256);
  grad.addColorStop(0, "#1384ec");
  grad.addColorStop(0.55, "#4aa8f2");
  grad.addColorStop(1, "#a9dbfa");
  g2.fillStyle = grad;
  g2.fillRect(0, 0, 2, 256);
  const skyTex = new THREE.CanvasTexture(sky);
  skyTex.colorSpace = THREE.SRGBColorSpace;
  scene.background = skyTex;
  scene.fog = new THREE.Fog(0x9fd2f6, 90, 330); // 遠くの山ほど空の色に溶ける

  const camera = new THREE.PerspectiveCamera(55, 1, 0.05, 900);
  // この画面の人。2P の画面は URL に ?player=2（髙尾さんのカメラ入力と同じ決まり）
  const me: PlayerId = new URLSearchParams(location.search).get("player") === "2" ? 2 : 1;

  // 光：左前の上からの日の光（影あり）と、空の青・岩の色の照り返し
  scene.add(new THREE.HemisphereLight(0xbfe0ff, 0x8a5a6a, 1.6));
  const key = new THREE.DirectionalLight(0xfff1dc, 2.6);
  key.position.set(-3, 6, 4);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  Object.assign(key.shadow.camera, { left: -6, right: 6, top: 6, bottom: -6, near: 0.5, far: 25 }); // 影はカメラの見る先のまわりだけ（followRobots で動かす）
  key.shadow.bias = -0.0015;
  key.shadow.normalBias = 0.05;
  scene.add(key);
  scene.add(key.target);

  // 舞台（Blender の形）。読めなかったときは円柱で代わりに描く
  let fieldOk = false;
  let disposed = false;
  new GLTFLoader()
    .loadAsync("/assets/arena/canyon.glb")
    .then((gltf) => {
      if (disposed) return;
      gltf.scene.traverse((c) => {
        if (!(c instanceof THREE.Mesh)) return;
        const mats = Array.isArray(c.material) ? c.material : [c.material];
        for (const m of mats) {
          if (m instanceof THREE.MeshStandardMaterial) {
            m.flatShading = true;
            m.roughness = 0.95;
            m.metalness = 0;
            m.needsUpdate = true;
          }
        }
        c.receiveShadow = c.name === "ring" || c.name === "pillar";
        c.castShadow = false; // 土俵が自分に落とす影は、広い砂の面に筋（影のちらつき）が出るので付けない。ロボットの影は落ちる
      });
      scene.add(gltf.scene);
      fieldOk = true;
      if (ring) ring.visible = false;
    })
    .catch((e) => console.warn("舞台の形を読めない:", e));

  // 谷の霞：深いところほど青く見えるよう、うすい青の面を何枚も重ねる（物理の z = -5, -11, …）
  for (const z of [-5, -11, -18, -26, -35]) {
    const haze = new THREE.Mesh(
      new THREE.PlaneGeometry(140, 500),
      new THREE.MeshBasicMaterial({ color: 0x3f74c8, transparent: true, opacity: 0.2, depthWrite: false, fog: false }),
    );
    haze.rotation.x = -Math.PI / 2;
    haze.position.set(0, z, -180);
    scene.add(haze);
  }
  let ring: THREE.Mesh | null = null;
  function fallbackRing(r: number) {
    if (fieldOk || ring) return;
    ring = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.08, 64), new THREE.MeshStandardMaterial({ color: 0xc9b48a }));
    ring.position.y = -0.04;
    ring.receiveShadow = true;
    scene.add(ring);
  }

  // ロボット（棒人間）
  const ballGeo = (r: number) => new THREE.SphereGeometry(r, 20, 14);
  const capGeo = (r: number, len: number) => new THREE.CapsuleGeometry(r, Math.max(0.001, len), 6, 16);
  function makeRobot(id: PlayerId): Record<string, PartView> {
    const body = new THREE.MeshStandardMaterial({ color: COLORS[id], roughness: 0.45, metalness: 0.1 });
    const mats = new Map<number, THREE.MeshStandardMaterial>();
    const matOf = (c?: number) => {
      if (c === undefined) return body;
      let m = mats.get(c);
      if (!m) mats.set(c, (m = new THREE.MeshStandardMaterial({ color: c, roughness: 0.5 })));
      return m;
    };
    const out: Record<string, PartView> = {};
    for (const [name, s] of Object.entries(SHAPES)) {
      const root = new THREE.Group();
      const thick = new THREE.Group();
      root.add(thick);
      for (const it of s.items) {
        const at = it.at ?? [0, 0, 0];
        let m: THREE.Mesh;
        if (it.cap) {
          const [r, z0, z1] = it.cap;
          m = new THREE.Mesh(capGeo(r, z1 - z0 - 2 * r), matOf(it.color));
          m.position.copy(P(at[0], at[1], at[2] + (z0 + z1) / 2));
        } else if (it.capY) {
          const [r, half] = it.capY;
          m = new THREE.Mesh(capGeo(r, 2 * half), matOf(it.color));
          m.rotation.x = Math.PI / 2;
          m.position.copy(P(...at));
        } else if (it.ellipsoid) {
          const [a, b, c] = it.ellipsoid;
          m = new THREE.Mesh(ballGeo(1), matOf(it.color));
          m.scale.set(a, c, b);
          m.position.copy(P(...at));
        } else if (it.box) {
          const [hx, hy, hz] = it.box;
          m = new THREE.Mesh(new THREE.BoxGeometry(hx * 2, hz * 2, hy * 2), matOf(it.color));
          m.position.copy(P(...at));
        } else {
          m = new THREE.Mesh(ballGeo(it.ball ?? 0.05), matOf(it.color));
          m.position.copy(P(...at));
        }
        m.castShadow = true;
        m.receiveShadow = true;
        (it.ball && it.color === JOINT ? root : thick).add(m);
      }
      scene.add(root);
      out[name] = { root, thick, group: s.group };
    }
    return out;
  }
  const robots = new Map<PlayerId, Record<string, PartView>>();

  // アバター（assets/robot/）。読み終えたら、棒人間を消して差し替える
  const avatars = new Map<PlayerId, THREE.Object3D>();
  for (const id of [1, 2] as PlayerId[]) {
    new GLTFLoader()
      .loadAsync(AVATAR_URL[id])
      .then((gltf) => {
        if (disposed) return;
        avatars.set(id, gltf.scene);
        const old = robots.get(id);
        if (old) for (const v of Object.values(old)) scene.remove(v.root);
        robots.delete(id); // 次の1コマで makeAvatar から作り直す
      })
      .catch((e) => console.warn("アバターを読めない:", e));
  }
  function makeAvatar(tmpl: THREE.Object3D): Record<string, PartView> {
    const copy = tmpl.clone(true); // 形と材質は共有し、形のキーの重みだけ体ごとに持つ
    const out: Record<string, PartView> = {};
    for (const node of [...copy.children]) {
      const name = node.name;
      const group = (SHAPES[name]?.group ?? null) as Group | null;
      const root = new THREE.Group();
      node.position.set(0, 0, 0); // ノードの原点 = 部位の中心。位置と向きは root に1コマごとに入れる
      root.add(node);
      const morphs: { mesh: THREE.Mesh; index: number }[] = [];
      node.traverse((o) => {
        if (!(o instanceof THREE.Mesh)) return;
        o.castShadow = true;
        o.receiveShadow = true;
        const index = o.morphTargetDictionary?.[MORPH];
        if (index !== undefined) morphs.push({ mesh: o, index });
      });
      scene.add(root);
      out[name] = { root, thick: new THREE.Group(), group, morphs };
    }
    return out;
  }

  // 当たったときの光と、画面の揺れ
  const sparks: THREE.Mesh<THREE.SphereGeometry, THREE.MeshBasicMaterial>[] = [];
  let shake = 0;
  function spark(pos: Vec3, power: number) {
    const m = new THREE.Mesh(
      new THREE.SphereGeometry(1, 16, 12),
      new THREE.MeshBasicMaterial({ color: 0xfff1a8, transparent: true, opacity: 0.9, depthWrite: false }),
    );
    m.position.copy(P(...pos));
    m.userData = { t: 0, size: 0.1 + 0.14 * Math.min(power, 2) };
    scene.add(m);
    sparks.push(m);
    shake = Math.min(0.09, 0.03 + 0.03 * power);
  }

  // カメラ：自分のロボットの背後の上から、相手の方を見下ろす。2体が離れるほど引いて高くする（吹き飛んだ相手も画面に入れる）
  // 目標（1コマごと）へ、なめらかに近づける。向きは角度で回すので、相手が回り込んでもカメラが体を突き抜けない
  const startX = me === 1 ? -0.6 : 0.6; // 開始の位置（sim/sumo.py の START_DISTANCE 1.2 m）
  const want = { x: startX, y: 0, yaw: me === 1 ? 0 : Math.PI, sep: 1.2 };
  const cur = { ...want };
  let viewBack = 1; // 縦長の画面で引く倍率
  function resize() {
    const w = el.clientWidth || innerWidth,
      h = el.clientHeight || innerHeight;
    renderer.setSize(w, h);
    camera.aspect = w / h;
    viewBack = Math.max(1, 1.25 / camera.aspect); // 縦長の画面では、土俵の幅が入るように引く
    camera.updateProjectionMatrix();
  }
  const aim = new THREE.Vector3();
  function followRobots(dt: number) {
    const k = 1 - Math.exp(-dt * 4);
    cur.x += (want.x - cur.x) * k;
    cur.y += (want.y - cur.y) * k;
    cur.sep += (want.sep - cur.sep) * k;
    let dyaw = want.yaw - cur.yaw;
    dyaw = Math.atan2(Math.sin(dyaw), Math.cos(dyaw)); // 近いほうへ回る
    cur.yaw += dyaw * (1 - Math.exp(-dt * CAM_TURN));
    const cx = Math.cos(cur.yaw),
      cy = Math.sin(cur.yaw);
    const back = CAM_BACK(cur.sep) * viewBack,
      up = CAM_UP(cur.sep) * viewBack,
      ahead = CAM_AHEAD(cur.sep);
    camera.position.copy(P(cur.x - cx * back, cur.y - cy * back, up));
    aim.copy(P(cur.x + cx * ahead, cur.y + cy * ahead, CAM_AIM_Z));
    camera.lookAt(aim);
    // 日の光（影）も、見ている先へついていく
    key.target.position.set(aim.x, 0, aim.z);
    key.position.set(aim.x - 3, 6, aim.z + 4);
  }
  addEventListener("resize", resize);
  resize();

  const clock = new THREE.Clock();
  renderer.setAnimationLoop(() => {
    const dt = clock.getDelta();
    followRobots(dt);
    for (let i = sparks.length - 1; i >= 0; i--) {
      const s = sparks[i];
      s.userData.t += dt;
      const k = s.userData.t / 0.25;
      s.scale.setScalar(s.userData.size * (0.4 + k));
      s.material.opacity = 0.9 * (1 - k);
      if (k >= 1) {
        scene.remove(s);
        s.geometry.dispose();
        s.material.dispose();
        sparks.splice(i, 1);
      }
    }
    const ox = (Math.random() - 0.5) * shake,
      oy = (Math.random() - 0.5) * shake;
    camera.position.x += ox;
    camera.position.y += oy;
    renderer.render(scene, camera);
    camera.position.x -= ox;
    camera.position.y -= oy;
    shake *= Math.exp(-dt * 12);
  });

  return {
    update(frame) {
      fallbackRing(frame.arena.radius);
      // 自分のロボットの背後へつく。自分が谷へ落ちている間は、カメラをその場に残す（土俵へ戻ったら、また追う）
      const onRing = (p?: Vec3): p is Vec3 => !!p && p[2] > -1.5;
      const mine = frame.players.find((pl) => pl.id === me)?.parts?.pelvis?.pos;
      const foe = frame.players.find((pl) => pl.id !== me)?.parts?.pelvis?.pos;
      if (onRing(mine)) {
        want.x = mine[0];
        want.y = mine[1];
        // 相手の方を向く。相手が谷へ落ちていたら土俵の真ん中を向く。近すぎて向きが定まらないときは変えない
        const [tx, ty] = onRing(foe) ? [foe[0], foe[1]] : [0, 0];
        const dx = tx - mine[0],
          dy = ty - mine[1];
        const n = Math.hypot(dx, dy);
        if (n > 0.3) want.yaw = Math.atan2(dy, dx);
        want.sep = onRing(foe) ? n : 1.2;
      }
      for (const pl of frame.players) {
        let views = robots.get(pl.id);
        if (!views) {
          const tmpl = avatars.get(pl.id);
          robots.set(pl.id, (views = tmpl ? makeAvatar(tmpl) : makeRobot(pl.id)));
        }
        for (const [name, f] of Object.entries(pl.parts)) {
          const v = views[name];
          if (!v) continue;
          v.root.position.set(f.pos[0], f.pos[2], -f.pos[1]);
          v.root.quaternion.set(f.quat[1], f.quat[3], -f.quat[2], f.quat[0]); // (w, x, y, z) → three の (x, z, -y, w)
          const muscle = v.group ? (pl.muscle?.[v.group] ?? 1) : 1; // 腰・胴・頭（group が null）は筋肉量を持たない
          if (v.morphs) {
            // アバター：段階（貧弱・そこそこ・特化）の太さへ、むくっと近づける
            const target = v.group ? STEPS[muscleStep(muscle)].weight : 0;
            v.shown = (v.shown ?? target) + (target - (v.shown ?? target)) * 0.2;
            for (const m of v.morphs) m.mesh.morphTargetInfluences![m.index] = v.shown;
          } else {
            const s = Math.max(0.4, Math.min(1.8, 0.55 + 0.45 * muscle)); // 筋肉量で太さを変える
            v.thick.scale.set(s, 1, s);
          }
          v.root.visible = muscle > 0;
        }
      }
    },
    onEvent(e) {
      if (e.kind === "hit" && e.pos) spark(e.pos, e.power ?? 1);
    },
    dispose() {
      disposed = true;
      removeEventListener("resize", resize);
      renderer.setAnimationLoop(null);
      renderer.dispose();
      renderer.domElement.remove();
    },
  };
}
