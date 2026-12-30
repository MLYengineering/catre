// Analytic design values and the H-162 local diameter ID to record mapping.
(() => {
  const get = id => document.getElementById(id);
  const controls = get('cut-controls');
  const state = {depth: 10, diameter: 10, second: 10, third: 10, limit: 8};
  const holes = [
    {key: 'diameter', id: 4208, x: -55, y: 24},
    {key: 'second', id: 4268, x: 12, y: -32},
    {key: 'third', id: 4328, x: 54, y: 18}
  ];
  const format = new Intl.NumberFormat('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const signed = n => (n < 0 ? '−' : '+') + Math.abs(n).toFixed(3);
  const buttons = controls.querySelectorAll('button');
  function draw() {
    const {depth, second, limit} = state;
    const floor = 268 - 3 * depth;
    get('pocket-floor').setAttribute('d', depth ?
      `M28 208H298V268H185.5V${floor}H140.5V268H28Z` : 'M28 208H298V268H28Z');
    for (const id of ['pocket-opening', 'pocket-mouth', 'pocket-radius', 'pocket-leader']) {
      get(id).setAttribute('visibility', depth ? 'visible' : 'hidden');
    }
    get('pocket-label').textContent = depth ? 'R15 pocket' : 'Pocket off';
    get('pocket-leader').setAttribute('d', `M163 ${floor}H315`);
    get('pocket-size').setAttribute('y', depth ? floor + 6 : 244);
    get('pocket-size').textContent = depth ? depth + ' deep' : '20 thick';
    const left = 181 - 0.75 * second, right = 181 + 0.75 * second;
    const bottom = 370 - 3 * (limit || 20);
    const section = !second ? 'M28 310H298V370H28Z' : limit ?
      `M28 310H298V370H${right}V${bottom}H${left}V370H28Z` :
      `M28 310H${left}V370H28Z M${right} 310H298V370H${right}Z`;
    get('bore-section').setAttribute('d', section);
    get('second-opening').setAttribute('fill', limit ? '#70c8b7' : '#fff');
    get('bore-leader').setAttribute('d', second ? `M181 ${limit ? bottom : 340}H315` : '');
    get('bore-size').setAttribute('y', second && limit ? bottom + 6 : 346);
    get('bore-size').textContent = !second ? 'Hole 2 off' : limit ? limit + ' deep' : 'Through';
    const history = depth ? ['Pad', 'Pocket'] : ['Pad'];
    const bindings = [];
    const description = [];
    let volume = 180*110*20 - Math.PI*15**2*depth;
    let mx = 0, my = 0;
    for (const [i, {key, id, x, y}] of holes.entries()) {
      const d = state[key], label = 'Hole ' + (i + 1);
      get(key + '-hole').setAttribute('visibility', d ? 'visible' : 'hidden');
      get(key + '-opening').setAttribute('r', 0.75 * d);
      get(key + '-size').textContent = label + (d ? ' · Ø' + d : ' off');
      if (!d) continue;
      const blind = key === 'second' && limit > 0;
      history.push(label + (blind ? ' (blind)' : ''));
      description.push(label + ' at (' + x + ', ' + y + '), Ø' + d +
        (blind ? ', ' + limit + ' mm deep' : ', through'));
      const extraRows = key === 'third' && second && limit ? 2 : 0;
      bindings.push(id + ' → ' + ((depth ? 101 : 74) + 39 * bindings.length + extraRows));
      const cut = Math.PI * (d/2)**2 * (blind ? limit : 20);
      volume -= cut;
      mx -= cut*x;
      my -= cut*y;
    }
    get('cut-history').textContent = history.join(' → ');
    get('cut-bindings').textContent = bindings.join(' · ');
    get('cuts-title').textContent = history.join(', ');
    get('cuts-desc').textContent = description.join('. ') +
      (depth ? '. The centered pocket is ' + depth + ' mm deep.' : '. Pocket removed.');
    get('cut-volume').textContent = format.format(volume) + ' mm³';
    get('cut-center').textContent = signed(mx/volume) + ', ' + signed(my/volume) + ' mm';
    for (const button of buttons) {
      const field = Object.keys(button.dataset)[0];
      button.disabled = field === 'limit' ? !second : field !== 'depth' && button.dataset[field] === '0' &&
        state[field] > 0 && bindings.length === 1;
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
