// Botões de copiar e ligação entre a rolagem e as cenas 3D.
// O conteúdo já está no HTML: se algo aqui falhar, a página continua completa.

const root = document.documentElement;

for (const button of document.querySelectorAll('.copy')) {
  if (!navigator.clipboard) break;
  button.hidden = false;
  button.addEventListener('click', async () => {
    const status = document.getElementById('copiado');
    try {
      await navigator.clipboard.writeText(button.previousElementSibling.textContent);
      button.textContent = 'Copiado';
      status.textContent = 'Copiado para a área de transferência.';
    } catch {
      button.textContent = 'Não foi possível copiar';
      status.textContent = 'Não foi possível copiar. Selecione o texto.';
    }
    setTimeout(() => { button.textContent = 'Copiar'; status.textContent = ''; }, 2500);
  });
}

const acts = [...document.querySelectorAll('[data-scene]')].map((element) => ({
  element,
  name: element.dataset.scene,
  stage: element.querySelector('.stage'),
  steps: [...element.querySelectorAll('[data-step]')],
  scene: null,
  loading: false,
  near: false,
  visible: false,
}));

function useStatic() {
  root.classList.remove('gl');
  for (const act of acts) {
    act.scene?.dispose();
    act.scene = null;
    act.stage.classList.remove('live');
  }
}

/** Posição contínua entre os passos: 0 no primeiro, 1 no segundo, com pausa em cada um. */
function position(act) {
  const wide = innerWidth >= 960;
  const focus = innerHeight * (wide ? 0.52 : 0.74);
  const centers = act.steps.map((step) => {
    const box = step.getBoundingClientRect();
    return box.top + box.height / 2;
  });
  // A abertura sempre começa na primeira pose, mesmo em telas em que o texto fica no alto.
  if (act.name === 'vault') centers[0] = Math.max(centers[0], focus - scrollY);
  if (focus <= centers[0]) return 0;
  for (let i = 0; i < centers.length - 1; i++) {
    if (focus < centers[i + 1]) {
      const part = (focus - centers[i]) / (centers[i + 1] - centers[i]);
      return i + Math.min(1, Math.max(0, (part - 0.22) / 0.56));
    }
  }
  return centers.length - 1;
}

function update() {
  if (!root.classList.contains('gl')) return;
  for (const act of acts) {
    if (act.scene && act.visible) act.scene.goTo(position(act));
  }
}

let started = false;

async function load(act) {
  if (act.loading || !started || !act.near || !root.classList.contains('gl')) return;
  act.loading = true;
  try {
    const { createScene } = await import('./scenes.js');
    const scene = await createScene(act.name, act.stage, useStatic);
    if (!root.classList.contains('gl')) return scene.dispose();
    act.scene = scene;
    scene.jumpTo(position(act));
    scene.setVisible(act.visible);
    act.stage.classList.add('live');
  } catch (error) {
    console.warn('Cena 3D indisponível; usando imagens.', error);
    useStatic();
  }
}

function webglWorks() {
  // Recusa também o WebGL emulado por software, que travaria em aparelhos fracos.
  const gl = document.createElement('canvas').getContext('webgl2', { failIfMajorPerformanceCaveat: true });
  gl?.getExtension('WEBGL_lose_context')?.loseContext();
  return Boolean(gl);
}

if (root.classList.contains('gl')) {
  const near = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      const act = acts.find((a) => a.element === entry.target);
      act.near = entry.isIntersecting;
      load(act);
    }
  }, { rootMargin: '100% 0px' });
  const visible = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      const act = acts.find((a) => a.stage === entry.target);
      act.visible = entry.isIntersecting;
      act.scene?.setVisible(act.visible);
    }
    update();
  });
  for (const act of acts) { near.observe(act.element); visible.observe(act.stage); }

  // O Three.js só é baixado quando a pessoa começa a usar a página.
  const events = ['scroll', 'pointermove', 'pointerdown', 'touchstart', 'keydown'];
  const start = () => {
    if (started) return;
    started = true;
    for (const name of events) removeEventListener(name, start);
    // Testar o WebGL inicia a GPU; por isso também espera a primeira interação.
    if (webglWorks()) acts.forEach(load);
    else useStatic();
  };
  for (const name of events) addEventListener(name, start, { passive: true });
  if (scrollY > 0) start();

  addEventListener('scroll', update, { passive: true });
  addEventListener('resize', update);
  matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', (e) => { if (e.matches) useStatic(); });
}
