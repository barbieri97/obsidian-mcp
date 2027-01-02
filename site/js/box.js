// A caixa de arquivo: o vault. A abertura na frente: o servidor.
import {
  BoxGeometry, EdgesGeometry, ExtrudeGeometry, Group, LineBasicMaterial, LineSegments, Mesh,
  MeshBasicMaterial, MeshStandardMaterial, Path, PlaneGeometry, Shape,
} from '../vendor/three.min.js';
import { filler, plate } from './paper.js';

const W = 2.5, H = 1.75, D = 1.7, T = 0.07;
export const SLOT = { y: 0.3, z: D / 2 };

const line = new LineBasicMaterial({ color: '#0c1e2e' });
function outlined(mesh, angle = 30) {
  mesh.add(new LineSegments(new EdgesGeometry(mesh.geometry, angle), line));
  return mesh;
}

/** Folha fina com frente e verso próprios. */
export function sheet(width, height, front, back) {
  const blank = new MeshBasicMaterial({ color: '#ffffff' });
  const face = new MeshBasicMaterial({ map: front });
  const mesh = new Mesh(new BoxGeometry(width, height, 0.012),
    [blank, blank, blank, blank, face, back ? new MeshBasicMaterial({ map: back }) : blank]);
  mesh.castShadow = true;
  return outlined(mesh);
}

export function createBox() {
  const group = new Group();
  const body = new MeshStandardMaterial({ color: '#2f7cc4', roughness: 0.85 });
  const top = new MeshStandardMaterial({ color: '#1f66ab', roughness: 0.85 });
  const add = (geometry, material, x, y, z, parent = group) => {
    const mesh = outlined(new Mesh(geometry, material));
    mesh.position.set(x, y, z);
    mesh.castShadow = mesh.receiveShadow = true;
    parent.add(mesh);
    return mesh;
  };

  add(new BoxGeometry(W, T, D), body, 0, -H / 2 + T / 2, 0);
  add(new BoxGeometry(W, H, T), body, 0, 0, -D / 2 + T / 2);
  add(new BoxGeometry(T, H, D), body, -W / 2 + T / 2, 0, 0);
  add(new BoxGeometry(T, H, D), body, W / 2 - T / 2, 0, 0);

  const front = new Shape();
  front.moveTo(-W / 2, -H / 2).lineTo(W / 2, -H / 2).lineTo(W / 2, H / 2).lineTo(-W / 2, H / 2).closePath();
  const hole = new Path();
  const hw = 0.88, hh = 0.07;
  hole.moveTo(-hw, SLOT.y - hh).lineTo(hw, SLOT.y - hh).lineTo(hw, SLOT.y + hh).lineTo(-hw, SLOT.y + hh).closePath();
  front.holes.push(hole);
  add(new ExtrudeGeometry(front, { depth: T, bevelEnabled: false }), body, 0, 0, D / 2 - T);

  const dark = new Mesh(new PlaneGeometry(hw * 2 + 0.1, 0.3), new MeshBasicMaterial({ color: '#0c1e2e' }));
  dark.position.set(0, SLOT.y, D / 2 - T - 0.01);
  group.add(dark);

  const label = plate();
  const tag = new Mesh(new PlaneGeometry(1.3, 0.494), new MeshBasicMaterial({ map: label }));
  tag.position.set(0, -0.3, D / 2 + 0.006);
  group.add(outlined(tag));

  // Chave de escrita, usada só no terceiro fluxo.
  const toggle = new Group();
  toggle.position.set(0.92, -0.3, D / 2);
  add(new BoxGeometry(0.2, 0.494, 0.05), new MeshStandardMaterial({ color: '#15232f' }), 0, 0, 0.02, toggle);
  const knob = add(new BoxGeometry(0.15, 0.2, 0.12), new MeshStandardMaterial({ color: '#ffe066', roughness: 0.6 }), 0, 0, 0.08, toggle);
  group.add(toggle);

  const lid = new Group();
  lid.position.set(0, H / 2, -D / 2);
  add(new BoxGeometry(W + 0.1, 0.2, D + 0.1), top, 0, 0.1, D / 2, lid);
  group.add(lid);

  const files = [];
  const lines = filler();
  for (let i = 0; i < 8; i++) {
    const file = sheet(2.05, 1.42, lines);
    file.position.set(0, -0.08, -0.62 + i * 0.16);
    group.add(file);
    files.push(file);
  }

  return {
    group,
    /** open: 0 a 1. As folhas sobem com a tampa aberta. */
    setOpen(open) {
      lid.rotation.x = -1.95 * open;
      files.forEach((file, i) => {
        file.visible = open > 0.02;
        file.position.y = -0.08 + open * (1.2 - i * 0.11);
        file.rotation.x = open * (-0.28 + i * 0.07);
        file.rotation.z = open * (((i * 37) % 11) - 5) * 0.018;
      });
    },
    setMode(mode) {
      label.userData.set(Math.round(mode));
      toggle.visible = mode > 0.5;
      const on = Math.min(1, Math.max(0, mode - 1));
      knob.position.y = -0.12 + on * 0.24;
    },
  };
}
