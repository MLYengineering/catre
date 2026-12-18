// Orthographic projections of the published design dimensions. No file parsing.
(() => {
  const get = id => document.getElementById(id);
  const buttons = [...document.querySelectorAll('#viewer button')];
  let diameter = 30;
  let mode = 'iso';

  const label = (x, y, text) => `<text x="${x}" y="${y}" text-anchor="middle">${text}</text>`;
  const line = d => `<path d="${d}" class="dim"/>`;
  const dot = (x, y) => `<circle cx="${x}" cy="${y}" r="4" fill="#152963"/>`;

  function iso(r) {
    // Orthogonal projection, sin(elevation) = .64. The pocket opens toward the viewer.
    const a = Math.PI / 6, k = 3.65, e = 0.64;
    const project = (x, y, z) => [
      350 + k * (x * Math.cos(a) + y * Math.sin(a)),
      198 + k * e * (y * Math.cos(a) - x * Math.sin(a)) + k * z * Math.sqrt(1-e*e)
    ];
    const plate = z => [[-70,-40],[70,-40],[70,40],[-70,40]].map(([x,y])=>project(x,y,z));
    const top = plate(0), base = plate(16);
    const face = (points, fill) => `<polygon points="${points.join(' ')}" fill="${fill}" stroke="#193eac" stroke-width="1.3"/>`;
    const edge = i => [top[i], top[i+1], base[i+1], base[i]];
    const rx = k*r, ry = rx*e, bottom = project(0,0,10)[1];
    const ellipse = (y, fill) => `<ellipse cx="350" cy="${y}" rx="${rx}" ry="${ry}" fill="${fill}"/>`;
    for (const [name,val] of Object.entries({cx:350, cy:198, rx, ry})) get('clip').setAttribute(name,val);
    const x = 350-rx/Math.SQRT2, y = 198-ry/Math.SQRT2;
    return face(edge(2),'url(#side)') + face([top[3],top[0],base[0],base[3]],'#4771d7')
      + face(top,'url(#top)') + ellipse(198,'url(#wall)')
      + `<g clip-path="url(#mouth)">${ellipse(bottom,'#5282ef')}</g>
         <ellipse cx="350" cy="198" rx="${rx}" ry="${ry}" fill="none" stroke="#dcecff" stroke-width="2"/>`
      + line(`M${x} ${y} L202 78 H95`) + dot(x,y) + label(141,65,`Ø${diameter}`)
      + line('M495 270L542 350H630') + dot(495,270) + label(586,337,'16')
      + label(350,427,'UNDERSIDE  /  140 × 80');
  }

  function plan(r) {
    const radius = r*4;
    return `<rect x="70" y="52" width="560" height="320" fill="url(#top)" stroke="#1636a0"/>
      <circle cx="350" cy="212" r="${radius}" fill="url(#wall)"/>
      <circle cx="350" cy="212" r="${radius-3}" fill="#426ee4"/>
      <path d="M37 212H663M350 24V400" stroke="#283f81" stroke-dasharray="14 5 2 5"/>
      <g fill="white" stroke="#1b3973" stroke-width="2.4" paint-order="stroke">${label(350,220,`Ø${diameter}`)}
      ${label(210-radius/2,200,70-r)}${label(490+radius/2,200,70-r)}
      ${label(316,139-radius/2,40-r)}${label(316,303+radius/2,40-r)}</g>`
      + label(350,427,'BOTTOM  /  EDGE MARGINS');
  }

  function cut(r) {
    const x = 350-r*4, b = 350+r*4;
    const path = `M70 164H630V228H${b}V188H${x}V228H70Z`;
    return `<path d="${path}" fill="#99c1ff" stroke="#173ca9"/><path d="${path}" fill="url(#hatch)"/>`
      + line(`M${x} 239V291M${b} 239V291M${x} 278H${b}M350 176L416 105H532M350 211L385 265H535`)
      + dot(350,176) + dot(350,211) + label(467,92,'6 roof') + label(483,257,'10 deep')
      + label(350,312,`Ø${diameter}`) + label(350,427,'AXIAL SECTION  /  CUT FROM BELOW');
  }

  function draw() {
    get('view').innerHTML = ({iso, plan, cut})[mode](diameter/2);
    get('model-desc').textContent = `${({iso:'3D underside',plan:'Bottom view',cut:'Cross section'})[mode]} of the 140 by 80 by 16 mm plate. A ${diameter} mm diameter pocket cut 10 mm from below leaves a 6 mm roof.`;
    const volume = 140*80*16 - Math.PI*(diameter/2)**2*10;
    get('volume').textContent = volume.toLocaleString('en-US', {minimumFractionDigits:2,maximumFractionDigits:2})+' mm³';
    for (const button of buttons) {
      const active = button.dataset.d ? +button.dataset.d === diameter : button.dataset.mode === mode;
      button.setAttribute('aria-pressed',String(active));
    }
  }

  for (const button of buttons) button.addEventListener('click', () => {
    if (button.dataset.d) diameter = +button.dataset.d;
    else mode = button.dataset.mode;
    draw();
  });
  draw();
  get('viewer').hidden = false;

  if (navigator.clipboard) {
    get('copy').hidden = false;
    get('copy').addEventListener('click',async () => {
      try {
        await navigator.clipboard.writeText(get('commands').textContent);
        get('copy').textContent = 'Copied';
      } catch {
        const range = document.createRange();
        range.selectNodeContents(get('commands'));
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        get('copy').textContent = 'Copy selection manually';
      }
    });
  }
})();
