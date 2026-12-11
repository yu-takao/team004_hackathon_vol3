/**
 * 3D の空間（佐藤さん）：土俵・光・カメラと、1コマの位置をロボットに写す。
 * 物理の座標（x・y が地面、z が上）を、three.js の座標（x・z が地面、y が上）に (x, y, z) → (x, z, -y) で写す。
 * ロボットは、assets/robot/ のモデルができるまで、mock/robot_parts.json の大きさの箱で描く。
 */
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import type { Frame, GameEvent, PlayerId, RobotParts } from "./types";

const COLORS: Record<PlayerId, number> = { 1: 0x2f7dd1, 2: 0xd1442f };

export interface GameScene {
  update(frame: Frame): void;
  onEvent(ev: GameEvent): void;
  dispose(): void;
}

export function createScene(el: HTMLElement, parts: RobotParts): GameScene {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(devicePixelRatio);
  renderer.shadowMap.enabled = true;
  el.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x1b1d24);
  const camera = new THREE.PerspectiveCamera(45, 1, 0.05, 100);
  camera.position.set(0, 2.4, 4.2);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 0.7, 0);
  controls.update();

  scene.add(new THREE.HemisphereLight(0xffffff, 0x404050, 1.2));
  const sun = new THREE.DirectionalLight(0xffffff, 2.0);
  sun.position.set(2, 5, 3);
  sun.castShadow = true;
  sun.shadow.bias = -0.0005;
  sun.shadow.normalBias = 0.02;
  scene.add(sun);

  const floor = new THREE.Mesh(new THREE.CircleGeometry(8, 64), new THREE.MeshStandardMaterial({ color: 0x2a2c35 }));
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -0.1;
  floor.receiveShadow = true;
  scene.add(floor);

  let ring: THREE.Mesh | null = null;
  let ringR = 0;
  function makeRing(r: number) {
    if (ring) scene.remove(ring);
    ring = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.08, 64), new THREE.MeshStandardMaterial({ color: 0xc9b48a }));
    ring.position.y = -0.04;
    ring.receiveShadow = true;
    scene.add(ring);
    ringR = r;
  }

  const robots = new Map<PlayerId, Record<string, THREE.Mesh>>();
  function makeRobot(id: PlayerId) {
    const meshes: Record<string, THREE.Mesh> = {};
    for (const [name, p] of Object.entries(parts.parts)) {
      const [hx, hy, hz] = p.size;
      const m = new THREE.Mesh(new THREE.BoxGeometry(hx * 2, hz * 2, hy * 2),
        new THREE.MeshStandardMaterial({ color: COLORS[id], roughness: 0.5 }));
      m.castShadow = true;
      scene.add(m);
      meshes[name] = m;
    }
    robots.set(id, meshes);
    return meshes;
  }

  function resize() {
    const w = el.clientWidth || innerWidth, h = el.clientHeight || innerHeight;
    renderer.setSize(w, h);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  addEventListener("resize", resize);
  resize();
  renderer.setAnimationLoop(() => renderer.render(scene, camera));

  return {
    update(frame) {
      if (!ring || ringR !== frame.arena.radius) makeRing(frame.arena.radius);
      for (const pl of frame.players) {
        const meshes = robots.get(pl.id) ?? makeRobot(pl.id);
        for (const [name, f] of Object.entries(pl.parts)) {
          const m = meshes[name];
          if (!m) continue;
          m.position.set(f.pos[0], f.pos[2], -f.pos[1]);
          m.quaternion.set(f.quat[1], f.quat[3], -f.quat[2], f.quat[0]); // (w, x, y, z) → three の (x, z, -y, w)
          const g = parts.parts[name].group;
          const muscle = g ? pl.muscle[g] ?? 1 : 1; // 腰・胴・頭（group が null）は筋肉量を持たない
          const s = Math.max(0.3, muscle); // 筋肉量で太さを変える
          m.scale.set(s, 1, s);
          m.visible = muscle > 0;
        }
      }
    },
    onEvent() {
      // 当たったときの揺れ・光などの演出をここに足す
    },
    dispose() {
      removeEventListener("resize", resize);
      renderer.setAnimationLoop(null);
      controls.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    },
  };
}
