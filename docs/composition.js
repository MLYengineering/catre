// Analytic design values and the H-163 local diameter ID to record mapping.
(() => {
  const get = id => document.getElementById(id);
  const controls = get('cut-controls');
  const state = {depth: 10, diameter: 10, second: 10, third: 10, end1: 8, end2: 8, end3: 8};
  const holes = [
    {key: 'diameter', end: 'end1', id: 4208, x: -55, y: 24, fill: '#839fdf'},
    {key: 'second', end: 'end2', id: 4268, x: 12, y: -32, fill: '#70c8b7'},
    {key: 'third', end: 'end3', id: 4328, x: 54, y: 18, fill: '#f0af84'}
  ];
  const format = new Intl.NumberFormat('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const signed = n => (n < 0 ? '−' : '+') + Math.abs(n).toFixed(3);
  const buttons = controls.querySelectorAll('button');
  function draw() {
    const {depth} = state;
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
    const command = ['python3 -m catre compose --pad 180 110 20'];
    if (depth) command.push('--pocket 15 ' + depth);
    const history = depth ? ['Pad', 'Pocket'] : ['Pad'];
    const bindings = [];
    const description = [];
    let volume = 180*110*20 - Math.PI*15**2*depth;
    let mx = 0, my = 0, row = depth ? 101 : 74;
    for (const [i, {key, end, id, x, y, fill}] of holes.entries()) {
      const d = state[key], label = 'Hole ' + (i + 1), limit = state[end];
      // Each local section shows the cut at its own Y. Z scale is 3 px/mm.
      const left = -0.75*d, right = 0.75*d, floorY = 60 - 3*limit;
      const section = !d ? 'M-60 0H60V60H-60Z' : limit ?
        `M-60 0H60V60H${right}V${floorY}H${left}V60H-60Z` :
        `M-60 0H${left}V60H-60Z M${right} 0H60V60H${right}Z`;
      get(end + '-section').setAttribute('d', section);
      get(end + '-size').textContent = label + (!d ? ' off' : limit ? ' · ' + limit + ' mm' : ' · thru');
      get(key + '-hole').setAttribute('visibility', d ? 'visible' : 'hidden');
      get(key + '-opening').setAttribute('r', 0.75 * d);
      get(key + '-opening').setAttribute('fill', limit ? fill : '#fff');
      get(key + '-size').textContent = label + (d ? ' · Ø' + d : ' off');
      if (!d) continue;
      const blind = limit > 0;
      command.push(`--bore ${i+1} ${x} ${y} ${d} ${limit || 'through'}`);
      history.push(label + (blind ? ' (blind)' : ''));
      description.push(label + ' at (' + x + ', ' + y + '), Ø' + d +
        (blind ? ', ' + limit + ' mm deep' : ', through'));
      bindings.push(id + ' → ' + row);
      row += blind ? 41 : 39;
      const cut = Math.PI * (d/2)**2 * (blind ? limit : 20);
      volume -= cut;
      mx -= cut*x;
      my -= cut*y;
    }
    get('cut-command').textContent = [...command, 'plate.CATPart'].join(' ');
    get('cut-history').textContent = history.join(' → ');
    get('cut-bindings').textContent = bindings.join(' · ');
    get('cuts-title').textContent = history.join(', ');
    get('cuts-desc').textContent = description.join('. ') +
      (depth ? '. The centered pocket is ' + depth + ' mm deep.' : '. Pocket removed.');
    get('cut-volume').textContent = format.format(volume) + ' mm³';
    get('cut-center').textContent = signed(mx/volume) + ', ' + signed(my/volume) + ' mm';
    for (const button of buttons) {
      const field = Object.keys(button.dataset)[0];
      const extent = holes.find(h => h.end === field);
      button.disabled = extent ? !state[extent.key] : field !== 'depth' && button.dataset[field] === '0' &&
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

// H-166 and H-168. The plan is to scale. The projected section magnifies Z by 1.5.
(() => {
  const get = id => document.getElementById(id);
  const controls = get('mount-controls');
  const buttons = Array.from(controls.querySelectorAll('button'));
  const revisions = [
    [20, 50, 30, 6, 8, 'The original pocket has corners at X ±25 and Y ±15 mm.'],
    [24, 50, 30, 9, 12, 'The edit moves two floors and the exit. Hole 2 stays 13 mm deep.'],
    [24, 30, 50, 9, 12, 'Wrong cut. The corners moved to X ±15 and Y ±25 mm. The volume is unchanged.'],
    [20, 50, 30, 6, 8, 'The through hole starts on the pocket floor. Its wall is 14 mm long.'],
    [20, 50, 30, 9, 8, 'The entry moved 3 mm. The other five circular rims stayed in place.'],
    [24, 50, 30, 9, 12, 'The plate is now 24 mm thick. Hole 3 spans 15 mm below the pocket.']
  ];
  const format = new Intl.NumberFormat('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  function draw(index) {
    const [height, width, length, depth, first, verdict] = revisions[index];
    const rect = get('mount-cut');
    rect.setAttribute('x', 230-width);
    rect.setAttribute('y', 144-length);
    rect.setAttribute('width', 2*width);
    rect.setAttribute('height', 2*length);
    rect.setAttribute('fill', index === 2 ? '#f0af84' : '#99b8ff');
    const y = z => 302+3*z;
    const inside = index >= 3;
    const start = inside ? depth : 0;
    const x = inside ? 250 : 338;
    get('mount-hole3').setAttribute('cx', x);
    get('mount-hole3').setAttribute('cy', inside ? 136 : 108);
    get('mount-tag3').setAttribute('x', x);
    get('mount-tag3').setAttribute('y', inside ? 102 : 88);
    get('mount-through').setAttribute('x', x);
    get('mount-levelp').setAttribute('x', inside ? 208 : 230);
    get('mount-section').setAttribute('d', inside ?
      `M50 302H90V${y(first)}H110V302H150V341H170V302H180V${y(depth)}H240V${y(height)}H50Z M260 ${y(depth)}H280V302H410V${y(height)}H260Z` :
      `M50 302H90V${y(first)}H110V302H150V341H170V302H${230-width}V${y(depth)}H${230+width}V302H328V${y(height)}H50Z M348 302H410V${y(height)}H348Z`);
    get('mount-level1').textContent = first;
    get('mount-levelp').textContent = depth;
    get('mount-level1').setAttribute('y', y(first)+21);
    get('mount-levelp').setAttribute('y', y(depth)+21);
    get('mount-size').textContent = `${width} × ${length} × ${depth} mm`;
    get('mount-exit').textContent = `${start} → ${height} mm`;
    const volume = 180*110*height-width*length*depth-25*Math.PI*(first+13+height-start);
    get('mount-volume').textContent = format.format(volume)+' mm³';
    get('mount-verdict').textContent = verdict;
    get('mount-desc').textContent = `Plan and projected depths. The pocket measures ${width} by ${length} by ${depth} mm. Holes 1 and 2 end at ${first} and 13 mm. Hole 3 starts at ${start} and exits at ${height} mm.`;
    buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(i === index)));
  }
  buttons.forEach((b, i) => b.addEventListener('click', () => draw(i)));
  controls.hidden = false;
  draw(5);
})();
