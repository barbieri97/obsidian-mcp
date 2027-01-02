// Papéis da cena: pedidos, respostas e folhas, desenhados em canvas para virar textura.
import { CanvasTexture, SRGBColorSpace } from '../vendor/three.min.js';

export const COLORS = {
  ink: '#15232f', soft: '#465a69', pen: '#14599f', pale: '#d5e7f7', mark: '#ffe066', paper: '#ffffff', alert: '#b3261e',
};
const SANS = '"Instrument Sans", sans-serif';
const MONO = '"JetBrains Mono", monospace';

export async function loadFonts() {
  await Promise.all([
    document.fonts.load(`600 40px ${SANS}`), document.fonts.load(`400 40px ${SANS}`), document.fonts.load(`500 40px ${MONO}`),
  ]);
}

export async function loadImage(src) {
  const image = new Image();
  image.src = src;
  await image.decode();
  return image;
}

/** Textura em canvas com uma função que redesenha só quando o valor muda. */
function drawn(width, height, draw) {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.anisotropy = 8;
  let last;
  texture.userData.set = (value) => {
    const next = Math.round(value * 60) / 60;
    if (next === last) return;
    last = next;
    draw(ctx, next, width, height);
    texture.needsUpdate = true;
  };
  texture.userData.set(0);
  return texture;
}

function wrap(ctx, text, x, y, max, line) {
  let row = '';
  for (const word of text.split(' ')) {
    if (row && ctx.measureText(`${row} ${word}`).width > max) {
      ctx.fillText(row, x, y);
      row = word;
      y += line;
    } else row = row ? `${row} ${word}` : word;
  }
  ctx.fillText(row, x, y);
  return y + line;
}

/** Pedido da pessoa ou do assistente (amarelo). Com stamp > 0, recebe um aviso de recusa. */
export function request(text, stampText) {
  return drawn(1000, 420, (ctx, stamp, w, h) => {
    ctx.fillStyle = COLORS.mark;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = COLORS.ink;
    ctx.font = `500 34px ${MONO}`;
    ctx.fillText('Pedido', 60, 84);
    ctx.font = `600 66px ${SANS}`;
    wrap(ctx, text, 60, 180, w - 120, 78);
    if (stamp > 0) {
      ctx.fillStyle = COLORS.alert;
      ctx.fillRect(0, h - 96, w * stamp, 96);
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, h - 96, w * stamp, 96);
      ctx.clip();
      ctx.fillStyle = '#fff';
      ctx.font = `600 46px ${SANS}`;
      ctx.fillText(stampText, 60, h - 32);
      ctx.restore();
    }
  });
}

/** Resposta curta de uma ferramenta (azul-claro). */
export function answer(title, lines) {
  return drawn(1000, 420, (ctx, _, w, h) => {
    ctx.fillStyle = COLORS.pale;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = COLORS.pen;
    ctx.font = `600 38px ${MONO}`;
    ctx.fillText(title, 60, 92);
    ctx.fillStyle = COLORS.ink;
    ctx.font = `600 54px ${SANS}`;
    let y = 190;
    for (const text of lines) y = wrap(ctx, text, 60, y, w - 120, 68) + 14;
  });
}

/** Captura real do Obsidian; value de 0 a 1 passa o marca-texto sobre a linha indicada. */
export function capture(image, mark) {
  return drawn(1084, 978, (ctx, value, w, h) => {
    ctx.drawImage(image, 0, 0, w, h);
    if (!mark || value <= 0) return;
    ctx.globalCompositeOperation = 'multiply';
    ctx.fillStyle = COLORS.mark;
    ctx.fillRect(mark.x, mark.y, mark.w * value, mark.h);
    ctx.globalCompositeOperation = 'source-over';
  });
}

/** Desenho exportado pela ferramenta; value de 0 a 1 mostra o traçado aparecendo. */
export function sketch(image) {
  return drawn(1084, 978, (ctx, value, w, h) => {
    ctx.fillStyle = COLORS.paper;
    ctx.fillRect(0, 0, w, h);
    const iw = w - 90;
    const ih = iw * (312 / 772);
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, 45 + iw * value, h);
    ctx.clip();
    if (value > 0) ctx.drawImage(image, 45, (h - ih) / 2, iw, ih);
    ctx.restore();
  });
}

/** Folha genérica guardada na caixa. */
export function filler() {
  return drawn(256, 180, (ctx, _, w, h) => {
    ctx.fillStyle = COLORS.paper;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = COLORS.ink;
    ctx.fillRect(20, 20, 110, 11);
    ctx.fillStyle = '#9fb1be';
    for (let i = 0; i < 7; i++) ctx.fillRect(20, 50 + i * 17, 205 - ((i * 53) % 90), 5);
  });
}

/** Etiqueta da caixa. value: 0 = só o nome, 1 = somente leitura, 2 = leitura e escrita. */
export function plate() {
  return drawn(1000, 380, (ctx, value, w, h) => {
    ctx.fillStyle = COLORS.paper;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = COLORS.ink;
    ctx.textAlign = 'center';
    if (value < 0.5) {
      ctx.font = `600 110px ${SANS}`;
      ctx.fillText('Meu Vault', w / 2, 190);
      ctx.fillStyle = COLORS.soft;
      ctx.font = `500 50px ${MONO}`;
      ctx.fillText('obsidian-mcp', w / 2, 285);
    } else {
      const write = value >= 1.5;
      ctx.font = `600 88px ${SANS}`;
      ctx.fillText(write ? 'Leitura e escrita' : 'Somente leitura', w / 2, 175);
      ctx.fillStyle = COLORS.pen;
      ctx.font = `600 60px ${MONO}`;
      ctx.fillText(write ? '32 ferramentas' : '18 ferramentas', w / 2, 285);
    }
    ctx.textAlign = 'left';
  });
}
