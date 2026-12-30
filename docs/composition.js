// Analytic dimensions of the H-157 and H-158 examples. No CATPart data loaded.
(() => {
  const get = id => document.getElementById(id);
  const controls = get('cut-controls');
  const state = {depth: 10, diameter: 10, second: 14};
  const format = new Intl.NumberFormat('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const signed = n => (n < 0 ? '−' : '+') + Math.abs(n).toFixed(3);
  const buttons = controls.querySelectorAll('button');
  function draw() {
    const {depth, diameter, second} = state;
    const y = 247 - 3 * depth;
    get('pocket-floor').setAttribute('d', `M36 199H288V247H189V${y}H135V247H36Z`);
    get('pocket-leader').setAttribute('d', `M162 ${y}H308`);
    get('pocket-size').setAttribute('y', y + 6);
    get('pocket-size').textContent = depth + ' deep';
    get('hole-opening').setAttribute('r', 0.9 * diameter);
    get('hole-size').textContent = 'Hole 1 · Ø' + diameter;
    get('second-hole').setAttribute('visibility', second ? 'visible' : 'hidden');
    get('second-opening').setAttribute('r', 0.9 * second);
    get('second-size').textContent = second ? 'Hole 2 · Ø' + second : 'Hole 2 off';
    get('cuts-desc').textContent = 'Hole 1 at (−44, 21), Ø' + diameter +
      (second ? '. Hole 2 at (38, −16), Ø' + second : '. Hole 2 off') +
      '. The pocket at the center is ' + depth + ' mm deep.';
    const a = Math.PI * (diameter/2)**2 * 16;
    const b = Math.PI * (second/2)**2 * 16;
    const volume = 140*80*16 - Math.PI*15**2*depth - a - b;
    get('cut-volume').textContent = format.format(volume) + ' mm³';
    get('cut-center').textContent = signed((44*a - 38*b)/volume) + ', ' +
      signed((16*b - 21*a)/volume) + ' mm';
    for (const button of buttons) {
      const field = Object.keys(button.dataset)[0];
      button.setAttribute('aria-pressed', String(Number(button.dataset[field]) === state[field]));
    }
  }
  for (const button of buttons) button.addEventListener('click', () => {
    const field = Object.keys(button.dataset)[0];
    state[field] = Number(button.dataset[field]);
    draw();
  });
  controls.hidden = false;
  draw();
})();
