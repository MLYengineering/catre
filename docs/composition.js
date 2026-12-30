// Analytic geometry and the measured H-161 ID/serial mapping for this example.
(() => {
  const get = id => document.getElementById(id);
  const controls = get('cut-controls');
  const state = {depth: 10, diameter: 10, second: 10};
  const format = new Intl.NumberFormat('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const signed = n => (n < 0 ? '−' : '+') + Math.abs(n).toFixed(3);
  const buttons = controls.querySelectorAll('button');
  function draw() {
    const {depth, diameter, second} = state;
    const y = 247 - 3 * depth;
    get('pocket-floor').setAttribute('d', depth ?
      `M36 199H288V247H189V${y}H135V247H36Z` : 'M36 199H288V247H36Z');
    for (const id of ['pocket-opening', 'pocket-mouth', 'pocket-radius', 'pocket-leader']) {
      get(id).setAttribute('visibility', depth ? 'visible' : 'hidden');
    }
    get('pocket-label').textContent = depth ? 'R15 pocket' : 'Pocket off';
    get('pocket-leader').setAttribute('d', `M162 ${y}H308`);
    get('pocket-size').setAttribute('y', depth ? y + 6 : 229);
    get('pocket-size').textContent = depth ? depth + ' deep' : '16 thick';
    get('first-hole').setAttribute('visibility', diameter ? 'visible' : 'hidden');
    get('hole-opening').setAttribute('r', 0.9 * diameter);
    get('hole-size').textContent = diameter ? 'Hole 1 · Ø' + diameter : 'Hole 1 off';
    get('second-hole').setAttribute('visibility', second ? 'visible' : 'hidden');
    get('second-opening').setAttribute('r', 0.9 * second);
    get('second-size').textContent = second ? 'Hole 2 · Ø' + second : 'Hole 2 off';
    const history = ['Pad', depth && 'Pocket', diameter && 'Hole 1', second && 'Hole 2'].filter(Boolean);
    get('cut-history').textContent = history.join(' → ');
    const row = depth ? 101 : 74;
    const bindings = [diameter && '4208 → ' + row, second && '4268 → ' + (diameter ? row + 39 : row)];
    get('cut-bindings').textContent = bindings.filter(Boolean).join(' · ');
    get('cuts-title').textContent = 'Plate with ' + (diameter && second ? 'two through holes' : 'one through hole') +
      (depth ? ' and a centered blind pocket' : '');
    get('cuts-desc').textContent = (diameter ? 'Hole 1 at (−44, 21), Ø' + diameter : 'Hole 1 off') +
      (second ? '. Hole 2 at (38, −16), Ø' + second : '. Hole 2 off') +
      (depth ? '. The pocket at the center is ' + depth + ' mm deep.' : '. Pocket removed.');
    const a = Math.PI * (diameter/2)**2 * 16;
    const b = Math.PI * (second/2)**2 * 16;
    const volume = 140*80*16 - Math.PI*15**2*depth - a - b;
    get('cut-volume').textContent = format.format(volume) + ' mm³';
    get('cut-center').textContent = signed((44*a - 38*b)/volume) + ', ' +
      signed((16*b - 21*a)/volume) + ' mm';
    for (const button of buttons) {
      const field = Object.keys(button.dataset)[0];
      button.disabled = (button.dataset.diameter === '0' && !second) ||
        (button.dataset.second === '0' && !diameter);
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
