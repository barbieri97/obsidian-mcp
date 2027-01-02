// As duas cenas. Cada passo do texto tem uma pose; a rolagem interpola entre poses vizinhas.
import {
  DirectionalLight, HemisphereLight, Mesh, PCFShadowMap, PerspectiveCamera, PlaneGeometry, Quaternion, Scene,
  ShadowMaterial, SRGBColorSpace, Vector3, WebGLRenderer,
} from '../vendor/three.min.js';
import { createBox, sheet, SLOT } from './box.js';
import { answer, capture, loadFonts, loadImage, request, sketch } from './paper.js';

// Papéis: -1 fora de cena, 0 de frente para a câmera, 1 na abertura, 2 dentro (pedidos).
// Folhas: 0 dentro da caixa, 1 saindo pela abertura, 2 de frente para a câmera.
const BASE = { ry: -0.55, x: 0, y: 0, z: 0, open: 0, mode: 0 };
const READ = { ry: -0.35, x: -0.5, y: 0.75, z: -2.2 };

const SCENES = {
  async vault() {
    const nota = await loadImage('/assets/nota.webp');
    return {
      papers: {
        pedido: { kind: 'slip', map: request('Ler a nota “Horta 12 de novembro”') },
        nota: { kind: 'sheet', map: capture(nota) },
      },
      steps: [
        { nota: 1, pedido: -1, z: 0.5, y: 0.1 },
        { nota: 0, pedido: -1, open: 1, y: -0.55, z: -0.9, ry: -0.5 },
        { nota: 0, pedido: 0, y: 0.35, z: -0.4 },
        { nota: 2, pedido: 2, ...READ },
      ],
    };
  },

  async fluxos() {
    const [nota, escala, desenho, rega] = await Promise.all(
      ['nota.webp', 'escala.webp', 'desenho.webp', 'rega.svg'].map((name) => loadImage(`/assets/${name}`)),
    );
    const up = { y: 0.45, z: -0.5 };
    return {
      papers: {
        p1: { kind: 'slip', map: request('O que decidimos sobre a rega da horta?') },
        r1: { kind: 'card', map: answer('1 nota encontrada', ['Horta 12 de novembro', 'Linha 8: Rega às 7h e às 18h']) },
        nota: { kind: 'sheet', map: capture(nota, { x: 78, y: 592, w: 482, h: 40 }), value: 'marca' },
        p2: { kind: 'slip', map: request('Desenhe o fluxo de rega da horta') },
        r2: { kind: 'card', map: answer('Excalidraw', ['Pasta padrão: Excalidraw', 'Formas, textos e setas']) },
        desenho: { kind: 'sheet', map: sketch(rega), back: capture(desenho), value: 'traco', turn: 'verso' },
        p3: { kind: 'slip', map: request('Crie a escala de rega', 'Sem ferramenta de escrita'), value: 'aviso' },
        escala: { kind: 'sheet', map: capture(escala) },
      },
      steps: [
        { p1: 0, ...up },
        { p1: 2, r1: 2, ...up, ry: -0.4 },
        { p1: 2, nota: 2, ...READ },
        { p1: 2, nota: 2, marca: 1, perto: 1, ...READ },
        { p1: 2, p2: 0, ...up },
        { p1: 2, p2: 2, r2: 2, ...up, ry: -0.4 },
        { p1: 2, p2: 2, desenho: 2, traco: 1, ...READ },
        { p1: 2, p2: 2, desenho: 2, traco: 1, verso: 1, ...READ },
        { p1: 2, p2: 2, mode: 1, ry: -0.2, y: 0.15, z: 1.3 },
        { p1: 2, p2: 2, mode: 1, p3: 0, aviso: 1, ...up, ry: -0.3 },
        { p1: 2, p2: 2, mode: 2, aviso: 1, ry: -0.2, y: 0.15, z: 1.3 },
        { p1: 2, p2: 2, mode: 2, p3: 2, escala: 2, ...READ },
      ],
    };
  },
};

const smooth = (v) => v * v * (3 - 2 * v);
const part = (v, from, to) => smooth(Math.min(1, Math.max(0, (v - from) / (to - from))));

/** Ordem dentro de cada transição: o que sai vai primeiro; depois chega o que entra. */
function windowFor(key, from, to, kinds) {
  if (key === 'marca' || key === 'traco' || key === 'aviso') return to > from ? [0.55, 1] : [0, 0.3];
  if (kinds[key] === 'slip') return [0, 0.6];
  if (kinds[key]) return to > from ? [0.4, 1] : [0, 0.5];
  return [0, 1];
}

export async function createScene(name, stage, onLost) {
  await loadFonts();
  const spec = await SCENES[name]();

  const small = innerWidth < 960;
  const renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' });
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.setPixelRatio(Math.min(devicePixelRatio, small ? 1.5 : 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;
  const canvas = renderer.domElement;
  canvas.setAttribute('aria-hidden', 'true');

  const scene = new Scene();
  const camera = new PerspectiveCamera(30, 1, 0.1, 40);
  camera.position.set(0, 2.5, 7.9);
  camera.lookAt(0, 0, 0);

  scene.add(new HemisphereLight('#ffffff', '#a9c4da', 2.2));
  const sun = new DirectionalLight('#ffffff', 2);
  sun.position.set(2.5, 6, 4);
  sun.castShadow = true;
  sun.shadow.mapSize.setScalar(small ? 512 : 1024);
  Object.assign(sun.shadow.camera, { left: -4, right: 4, top: 4, bottom: -4 });
  sun.shadow.bias = -0.002;
  scene.add(sun);

  const box = createBox();
  scene.add(box.group);
  const floor = new Mesh(new PlaneGeometry(14, 14), new ShadowMaterial({ opacity: 0.16 }));
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor);

  const SIZE = { slip: [1.5, 0.63], card: [1.5, 0.63], sheet: [1.55, 1.398] };
  const kinds = {};
  const papers = Object.entries(spec.papers).map(([key, paper]) => {
    kinds[key] = paper.kind;
    const mesh = sheet(...SIZE[paper.kind], paper.map, paper.back);
    scene.add(mesh);
    return { key, ...paper, mesh };
  });

  // Todas as poses com todos os campos, para interpolar sem exceções.
  const fields = new Set(Object.keys(BASE).concat('marca', 'traco', 'verso', 'aviso', 'perto', Object.keys(kinds)));
  const poses = spec.steps.map((step) => {
    const pose = {};
    for (const key of fields) pose[key] = step[key] ?? BASE[key] ?? (kinds[key] === 'slip' ? -1 : 0);
    return pose;
  });

  const ahead = new Vector3();
  const upward = new Vector3();
  const facing = { position: new Vector3(), quaternion: new Quaternion() };
  const atSlot = { position: new Vector3(), quaternion: new Quaternion() };
  const tilt = new Quaternion();
  const X = new Vector3(1, 0, 0);
  const Y = new Vector3(0, 1, 0);

  function faceCamera(distance, height) {
    camera.getWorldDirection(ahead);
    upward.set(0, 1, 0).applyQuaternion(camera.quaternion);
    facing.position.copy(camera.position).addScaledVector(ahead, distance).addScaledVector(upward, height);
    facing.quaternion.copy(camera.quaternion);
  }

  /** Papel deitado na abertura; out é quanto o centro avançou para fora dela. */
  function slotPose(out, lean) {
    atSlot.position.set(0, SLOT.y - Math.sin(lean) * Math.max(0, out), SLOT.z + Math.cos(lean) * out);
    box.group.localToWorld(atSlot.position);
    tilt.setFromAxisAngle(X, -Math.PI / 2 + lean);
    atSlot.quaternion.copy(box.group.quaternion).multiply(tilt);
  }

  function placeSlip(paper, v) {
    paper.mesh.visible = v > -1 && v < 2;
    if (!paper.mesh.visible) return;
    paper.mesh.castShadow = v > 0.6;
    faceCamera(4.1, -0.52 + Math.min(0, v) * 1.6);
    if (v <= 0) {
      paper.mesh.position.copy(facing.position);
      paper.mesh.quaternion.copy(facing.quaternion);
      return;
    }
    slotPose(0.5 - Math.max(0, v - 1) * 1.1, 0);
    const k = smooth(Math.min(1, v));
    paper.mesh.position.lerpVectors(facing.position, atSlot.position, k);
    paper.mesh.quaternion.slerpQuaternions(facing.quaternion, atSlot.quaternion, k);
  }

  function placeSheet(paper, v, pose) {
    paper.mesh.visible = v > 0;
    if (!paper.mesh.visible) return;
    paper.mesh.castShadow = v < 1.4;
    const half = SIZE[paper.kind][1] / 2;
    const near = paper.kind === 'sheet' ? pose.perto : 0;
    slotPose(-half - 0.1 + Math.min(1, v) * (half + 0.35), 0.42 * Math.min(1, v));
    if (v <= 1) {
      paper.mesh.position.copy(atSlot.position);
      paper.mesh.quaternion.copy(atSlot.quaternion);
      return;
    }
    if (paper.kind === 'sheet') faceCamera(3.35 - near * 0.4, 0);
    else faceCamera(4.1, -0.52);
    const k = smooth(v - 1);
    paper.mesh.position.lerpVectors(atSlot.position, facing.position, k);
    paper.mesh.quaternion.slerpQuaternions(atSlot.quaternion, facing.quaternion, k);
    if (paper.turn) paper.mesh.quaternion.multiply(tilt.setFromAxisAngle(Y, Math.PI * pose[paper.turn]));
  }

  const now = {};
  function apply(t) {
    const i = Math.min(poses.length - 1, Math.floor(t));
    const a = poses[i];
    const b = poses[Math.min(poses.length - 1, i + 1)];
    for (const key of fields) {
      const [from, to] = windowFor(key, a[key], b[key], kinds);
      now[key] = a[key] === b[key] ? a[key] : a[key] + (b[key] - a[key]) * part(t - i, from, to);
    }
    box.group.position.set(now.x, now.y, now.z);
    box.group.rotation.y = now.ry;
    box.group.updateMatrixWorld();
    box.setOpen(now.open);
    box.setMode(now.mode);
    floor.position.y = now.y - 0.88;
    for (const paper of papers) {
      (paper.kind === 'slip' ? placeSlip : placeSheet)(paper, now[paper.key], now);
      if (paper.value) paper.map.userData.set(now[paper.value]);
    }
  }

  // Um quadro só é desenhado quando a posição, o tamanho ou a visibilidade mudam.
  let current = 0;
  let target = 0;
  let frame = 0;
  let shown = false;
  let before = 0;

  function draw(time) {
    frame = 0;
    if (!shown) return;
    const dt = Math.min(0.05, before ? (time - before) / 1000 : 0.016);
    before = time;
    current += (target - current) * (1 - Math.exp(-dt * 9));
    if (Math.abs(target - current) < 0.0015) current = target;
    apply(current);
    renderer.render(scene, camera);
    if (current !== target) schedule();
    else before = 0;
  }
  function schedule() { if (!frame && shown) frame = requestAnimationFrame(draw); }

  // A cena cabe sempre num quadrado igual ao menor lado do palco, como a imagem estática.
  function resize() {
    const { clientWidth: w, clientHeight: h } = stage;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.fov = w >= h ? 30 : (Math.atan(Math.tan(Math.PI / 12) * (h / w)) * 360) / Math.PI;
    camera.updateProjectionMatrix();
    schedule();
  }
  stage.append(canvas);
  const observer = new ResizeObserver(resize);
  observer.observe(stage);
  resize();
  const lost = (event) => { event.preventDefault(); onLost(); };
  canvas.addEventListener('webglcontextlost', lost);

  return {
    goTo(t) { target = t; schedule(); },
    jumpTo(t) { current = target = t; apply(t); renderer.render(scene, camera); },
    setVisible(value) { shown = value; before = 0; schedule(); },
    dispose() {
      cancelAnimationFrame(frame);
      shown = false;
      observer.disconnect();
      canvas.removeEventListener('webglcontextlost', lost);
      renderer.dispose();
      canvas.remove();
    },
  };
}
