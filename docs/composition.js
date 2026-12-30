// Analytic dimensions of the generated H-157 example. No CATPart data loaded.
(() => {
  const get = id => document.getElementById(id);
  const controls = get('cut-controls');
  let depth = 10, diameter = 10;
  const format = new Intl.NumberFormat('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const buttons = controls.querySelectorAll('button');
  function draw() {
    const y = 247 - 3 * depth;
    get('pocket-floor').setAttribute('d', `M36 199H288V247H189V${y}H135V247H36Z`);
    get('pocket-leader').setAttribute('d', `M162 ${y}H308`);
    get('pocket-size').setAttribute('y', y + 6);
    get('pocket-size').textContent = depth + ' deep';
    get('hole-opening').setAttribute('r', 0.9 * diameter);
    get('hole-size').textContent = 'Ø' + diameter + ' through';
    const volume = 140*80*16 - Math.PI*(15**2 * depth + (diameter/2)**2 * 16);
    get('cut-volume').textContent = format.format(volume) + ' mm³';
    for (const b of buttons) {
      const active = Number(b.dataset.depth) === depth || Number(b.dataset.diameter) === diameter;
      b.setAttribute('aria-pressed', String(active));
    }
  }
  for (const button of buttons) button.addEventListener('click', () => {
    if (button.dataset.depth) depth = Number(button.dataset.depth);
    if (button.dataset.diameter) diameter = Number(button.dataset.diameter);
    draw();
  });
  controls.hidden = false;
  draw();
})();
