/**
 * 自分のアバターを回しながら見せる小窓（矢島さん）。筋肉量に合わせて腕・脚が太る。
 * モデルは assets/robot/（1P アヒル、2P ニワトリ）。太さの段階は assets/robot/muscle_look.json。
 */
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import chickenUrl from "../../assets/robot/chicken.glb?url";
import duckUrl from "../../assets/robot/duck.glb?url";
import { MORPH, STEPS, muscleStep } from "./muscleLook";
import { ROBOT_PARTS, type Group, type PlayerId } from "./types";

const AVATAR_URL: Record<PlayerId, string> = { 1: duckUrl, 2: chickenUrl };

export function AvatarPreview({ player, muscle, className }: {
  player: PlayerId;
  muscle: Record<Group, number> | undefined;
  className?: string;
}) {
  const boxRef = useRef<HTMLDivElement>(null);
  const muscleRef = useRef(muscle);
  useEffect(() => { muscleRef.current = muscle; }, [muscle]);

  useEffect(() => {
    const box = boxRef.current!;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    box.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    scene.add(new THREE.HemisphereLight(0xffffff, 0x404050, 2.2));
    const sun = new THREE.DirectionalLight(0xffffff, 2.2);
    sun.position.set(3, 4, 2);
    scene.add(sun);
    const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 20);
    camera.position.set(4.5, 1.2, 0);
    camera.lookAt(0, 1.0, 0);
    const turn = new THREE.Group(); // ここを回す
    scene.add(turn);

    // 部位の名前 → その部位の morph を持つメッシュ（1つの部位に材質が複数あると、子のメッシュに分かれる）
    const morphs: { group: Group; mesh: THREE.Mesh; index: number }[] = [];
    const shown: Record<string, number> = {};
    let alive = true;
    new GLTFLoader().load(AVATAR_URL[player], (gltf) => {
      if (!alive) return;
      gltf.scene.traverse((o) => {
        const mesh = o as THREE.Mesh;
        const index = mesh.morphTargetDictionary?.[MORPH];
        if (index === undefined) return;
        const partName = ROBOT_PARTS.parts[mesh.name] ? mesh.name : mesh.parent?.name ?? "";
        const group = ROBOT_PARTS.parts[partName]?.group;
        if (group) morphs.push({ group, mesh, index });
      });
      turn.add(gltf.scene);
      // 体の大きさに合わせて、全身が入るところまで引く（鍛えきった太さも入るように少し余らせる）
      const box = new THREE.Box3().setFromObject(gltf.scene);
      const c = box.getCenter(new THREE.Vector3()), h = box.max.y - box.min.y;
      const dist = (h * 0.62) / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
      camera.position.set(dist, c.y + h * 0.08, 0);
      camera.lookAt(0, c.y, 0);
    });

    const resize = () => {
      const w = box.clientWidth, h = box.clientHeight;
      renderer.setSize(w, h);
      camera.aspect = w / Math.max(h, 1);
      camera.updateProjectionMatrix();
    };
    const ro = new ResizeObserver(resize);
    ro.observe(box);
    resize();

    let last = performance.now();
    renderer.setAnimationLoop(() => {
      const now = performance.now(), dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      turn.rotation.y += dt * 0.6;
      // 太さは、段階の weight へなめらかに近づける（段階が上がった瞬間にむくっと太る）
      for (const g of ROBOT_PARTS.groups) {
        const target = STEPS[muscleStep(muscleRef.current?.[g] ?? 1)].weight;
        const cur = shown[g] ?? target;
        shown[g] = cur + (target - cur) * Math.min(1, dt * 6);
      }
      for (const m of morphs) m.mesh.morphTargetInfluences![m.index] = shown[m.group];
      renderer.render(scene, camera);
    });

    return () => {
      alive = false;
      renderer.setAnimationLoop(null);
      ro.disconnect();
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [player]);

  return <div ref={boxRef} className={className} />;
}
