/**
 * 画面の上に重ねる 2D の粒（紙吹雪・羽根・星・汗・力こぶ）。3D の空間とは別の canvas に描く。
 */
type Kind = "confetti" | "feather" | "star" | "sweat" | "emoji";
interface P {
  kind: Kind;
  x: number; y: number; vx: number; vy: number;
  rot: number; vr: number;
  size: number; color: string;
  life: number; age: number;
  text?: string;
  sway?: number;
}

const CONFETTI = ["#ffe14d", "#ff4d8d", "#4dd2ff", "#7dff6b", "#ff8a3d", "#b46bff", "#ffffff"];

export function createParticles(canvas: HTMLCanvasElement) {
  const g = canvas.getContext("2d")!;
  const ps: P[] = [];
  let raf = 0;
  let last = 0;
  let rain: { until: number; colors: string[] } | null = null;

  function resize() {
    const dpr = Math.min(2, devicePixelRatio || 1);
    canvas.width = innerWidth * dpr;
    canvas.height = innerHeight * dpr;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  resize();
  addEventListener("resize", resize);

  function add(p: Partial<P> & Pick<P, "kind" | "x" | "y">) {
    ps.push({ vx: 0, vy: 0, rot: 0, vr: 0, size: 10, color: "#fff", life: 2, age: 0, ...p });
    if (!raf) {
      last = performance.now();
      raf = requestAnimationFrame(loop);
    }
  }
  const rnd = (a: number, b: number) => a + Math.random() * (b - a);

  function loop(now: number) {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    const W = innerWidth, H = innerHeight;
    if (rain && now < rain.until) {
      for (let i = 0; i < 4; i++)
        add({ kind: "confetti", x: rnd(0, W), y: -20, vx: rnd(-40, 40), vy: rnd(80, 220), rot: rnd(0, 6), vr: rnd(-8, 8),
          size: rnd(8, 16), color: rain.colors[(Math.random() * rain.colors.length) | 0], life: 6 });
    } else rain = null;
    g.clearRect(0, 0, W, H);
    for (let i = ps.length - 1; i >= 0; i--) {
      const p = ps[i];
      p.age += dt;
      if (p.age > p.life || p.y > H + 60) {
        ps.splice(i, 1);
        continue;
      }
      const fade = Math.min(1, (p.life - p.age) / 0.4);
      g.save();
      g.globalAlpha = fade;
      switch (p.kind) {
        case "confetti":
          p.vy += 260 * dt; p.vx *= 0.99; p.vy = Math.min(p.vy, 260);
          p.x += (p.vx + Math.sin(p.age * 6 + p.rot) * 40) * dt; p.y += p.vy * dt; p.rot += p.vr * dt;
          g.translate(p.x, p.y); g.rotate(p.rot); g.scale(1, Math.cos(p.age * 9 + p.rot));
          g.fillStyle = p.color; g.fillRect(-p.size / 2, -p.size / 4, p.size, p.size / 2);
          break;
        case "feather": {
          p.vy = p.vy * 0.96 + 60 * dt * 1.2; p.vx *= 0.96;
          const sway = Math.sin(p.age * 3 + (p.sway ?? 0));
          p.x += (p.vx + sway * 50) * dt; p.y += p.vy * dt; p.rot = sway * 0.8;
          g.translate(p.x, p.y); g.rotate(p.rot);
          g.fillStyle = p.color; g.strokeStyle = "rgba(0,0,0,.35)"; g.lineWidth = 1.5;
          g.beginPath(); g.ellipse(0, 0, p.size * 0.35, p.size, 0, 0, Math.PI * 2); g.fill(); g.stroke();
          g.beginPath(); g.moveTo(0, -p.size); g.lineTo(0, p.size * 1.3); g.stroke();
          break;
        }
        case "star": {
          p.vx *= 0.92; p.vy *= 0.92; p.x += p.vx * dt; p.y += p.vy * dt; p.rot += p.vr * dt;
          g.translate(p.x, p.y); g.rotate(p.rot); g.fillStyle = p.color;
          const s = p.size * (1 - p.age / p.life * 0.5);
          g.beginPath();
          for (let k = 0; k < 10; k++) {
            const r = k % 2 ? s * 0.45 : s, a = (k * Math.PI) / 5;
            g.lineTo(Math.cos(a) * r, Math.sin(a) * r);
          }
          g.closePath(); g.fill();
          break;
        }
        case "sweat":
          p.vy += 900 * dt; p.x += p.vx * dt; p.y += p.vy * dt;
          g.translate(p.x, p.y); g.rotate(Math.atan2(p.vy, p.vx) - Math.PI / 2);
          g.fillStyle = "#8fe3ff"; g.strokeStyle = "#1a6f99"; g.lineWidth = 2;
          g.beginPath(); g.moveTo(0, -p.size); g.quadraticCurveTo(p.size * 0.8, p.size * 0.3, 0, p.size * 0.6);
          g.quadraticCurveTo(-p.size * 0.8, p.size * 0.3, 0, -p.size); g.fill(); g.stroke();
          break;
        case "emoji":
          p.vy += -30 * dt; p.x += p.vx * dt; p.y += p.vy * dt;
          g.translate(p.x, p.y); g.rotate(Math.sin(p.age * 8) * 0.25);
          g.font = `${p.size}px sans-serif`; g.textAlign = "center"; g.textBaseline = "middle";
          g.fillText(p.text ?? "💪", 0, 0);
          break;
      }
      g.restore();
    }
    raf = ps.length || rain ? requestAnimationFrame(loop) : 0;
  }

  return {
    /** 当たった：星を放射状に */
    stars(x: number, y: number, color: string, n = 14) {
      for (let i = 0; i < n; i++) {
        const a = rnd(0, Math.PI * 2), v = rnd(250, 700);
        add({ kind: "star", x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, vr: rnd(-10, 10), size: rnd(8, 18), color, life: rnd(0.4, 0.8) });
      }
    },
    /** 羽根が舞う */
    feathers(x: number, y: number, color: string, n = 10) {
      for (let i = 0; i < n; i++)
        add({ kind: "feather", x, y, vx: rnd(-300, 300), vy: rnd(-350, -50), size: rnd(10, 18), color, life: rnd(2, 3.5), sway: rnd(0, 6) });
    },
    /** 汗が飛び散る */
    sweat(x: number, y: number, n = 6) {
      for (let i = 0; i < n; i++)
        add({ kind: "sweat", x, y, vx: rnd(-260, 260), vy: rnd(-500, -200), size: rnd(6, 11), life: 1.2 });
    },
    /** 絵文字が浮かび上がる（筋トレの力こぶなど） */
    emoji(x: number, y: number, text: string, n = 1) {
      for (let i = 0; i < n; i++)
        add({ kind: "emoji", x: x + rnd(-30, 30), y, vx: rnd(-40, 40), vy: rnd(-160, -100), size: rnd(30, 44), text, life: 1.3 });
    },
    /** 紙吹雪をばっと撒く */
    confetti(x: number, y: number, n = 80) {
      for (let i = 0; i < n; i++) {
        const a = rnd(-Math.PI, 0), v = rnd(300, 900);
        add({ kind: "confetti", x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, rot: rnd(0, 6), vr: rnd(-10, 10),
          size: rnd(8, 16), color: CONFETTI[(Math.random() * CONFETTI.length) | 0], life: 4 });
      }
    },
    /** 紙吹雪を上から降らせ続ける */
    rain(seconds: number, colors = CONFETTI) {
      rain = { until: performance.now() + seconds * 1000, colors };
      add({ kind: "star", x: -100, y: -100, life: 0.01 }); // 描画の繰り返しを動かす
    },
    clear() {
      ps.length = 0;
      rain = null;
    },
    dispose() {
      cancelAnimationFrame(raf);
      removeEventListener("resize", resize);
    },
  };
}
export type Particles = ReturnType<typeof createParticles>;
