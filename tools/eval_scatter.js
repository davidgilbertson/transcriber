import { placeScatterLabels } from './scatter_labels.js';

const COLORS = ['#2563eb', '#b45309', '#059669', '#9333ea', '#dc2626',
  '#0891b2', '#be185d', '#4d7c0f', '#4338ca', '#9a3412',
  '#0f766e', '#a21caf', '#a16207', '#0369a1', '#9f1239'];

function svgElement(tag, attributes, text) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function axisTicks(maximum) {
  const magnitude = 10 ** Math.floor(Math.log10((maximum || 1) / 5));
  const step = [1, 2, 5, 10].find(value => value * magnitude >= (maximum || 1) / 5) * magnitude;
  return Array.from({ length: Math.ceil((maximum || 1) / step) + 1 }, (_, index) => index * step);
}

export function createEvalScatter(points, excludedModels) {
  const note = document.createElement('p');
  note.className = 'scatter-note';
  const svg = svgElement('svg', {
    class: 'eval-scatter', role: 'img',
    'aria-label': 'Model word error rate and mean response time. Dot size represents hourly price.',
  });
  const xTicks = axisTicks(Math.max(...points.map(point => point.wer)));
  const yTicks = axisTicks(Math.max(...points.map(point => point.seconds)));
  const prices = points.flatMap(point => point.price === null ? [] : [point.price]);
  const minPrice = Math.min(...prices);
  const priceRange = Math.max(...prices) - minPrice;
  const dots = points.map((point, index) => ({
    ...point,
    color: COLORS[index % COLORS.length],
    radius: point.price !== null && priceRange > 0 ? 2.5 + 10 * (point.price - minPrice) / priceRange : 2.5,
  })).sort((a, b) => b.radius - a.radius);

  function update() {
    const width = svg.clientWidth;
    if (!width) return;
    const left = width < 600 ? 46 : 58;
    const right = width - (width < 600 ? 14 : 24);
    const top = 22;
    const bottom = svg.clientHeight - 60;
    const x = wer => left + (right - left) * wer / xTicks.at(-1);
    const y = seconds => bottom - (bottom - top) * seconds / yTicks.at(-1);
    const formatTick = value => Number(value.toPrecision(4));

    svg.replaceChildren();
    for (const tick of xTicks) {
      svg.append(
        svgElement('line', { x1: x(tick), x2: x(tick), y1: top, y2: bottom, class: 'scatter-grid' }),
        svgElement('text', { x: x(tick), y: bottom + 20, 'text-anchor': 'middle' }, `${formatTick(tick)}%`),
      );
    }
    for (const tick of yTicks) {
      svg.append(
        svgElement('line', { x1: left, x2: right, y1: y(tick), y2: y(tick), class: 'scatter-grid' }),
        svgElement('text', { x: left - 9, y: y(tick), 'text-anchor': 'end', 'dominant-baseline': 'middle' }, formatTick(tick)),
      );
    }
    svg.append(
      svgElement('text', { x: (left + right) / 2, y: bottom + 43, 'text-anchor': 'middle' }, 'Word error rate'),
      svgElement('text', { transform: `translate(14 ${(top + bottom) / 2}) rotate(-90)`, 'text-anchor': 'middle' }, 'Mean response time (s)'),
    );

    const checked = dots.filter(point => !excludedModels.has(point.model));
    const unchecked = dots.filter(point => excludedModels.has(point.model));
    const markers = [...unchecked, ...checked].map(point => ({
      ...point, x: x(point.wer), y: y(point.seconds), text: point.model,
    }));
    const probe = svgElement('text', { class: 'scatter-label' }, 'Ag');
    svg.append(probe);
    const metrics = probe.getBBox();
    const lineHeight = Math.ceil(metrics.height);
    const widths = new Map();
    function measure(text) {
      if (!widths.has(text)) {
        probe.textContent = text;
        widths.set(text, probe.getComputedTextLength());
      }
      return widths.get(text);
    }
    const labels = placeScatterLabels(markers, { left, right, top, bottom }, measure, lineHeight);
    probe.remove();
    note.hidden = labels.length === markers.length;
    note.textContent = note.hidden ? '' : `Showing ${labels.length} of ${markers.length} labels. Hover a dot for its name.`;
    for (const label of labels) {
      if (!label.leader) continue;
      const [start, end] = label.link;
      svg.append(svgElement('line', { x1: start.x, y1: start.y, x2: end.x, y2: end.y, class: 'scatter-leader' }));
    }
    for (const point of markers) {
      const dot = svgElement('circle', {
        cx: point.x, cy: point.y, r: point.radius,
        fill: excludedModels.has(point.model) ? '#737373' : point.color, 'fill-opacity': 0.6,
      });
      const price = point.price === null ? 'Price not listed' : `$${point.price.toFixed(2)} per audio hour`;
      dot.append(svgElement('title', {}, `${point.model}\nWER ${point.wer.toFixed(1)}%\nMean response ${point.seconds.toFixed(2)}s\n${price}`));
      svg.append(dot);
    }
    for (const label of labels) {
      const text = svgElement('text', { class: 'scatter-label' });
      if (excludedModels.has(label.point.model)) text.classList.add('excluded');
      label.lines.forEach((line, i) => text.append(svgElement('tspan', {
        x: label.left + 1, y: label.top - metrics.y + i * lineHeight,
      }, line)));
      svg.append(text);
    }
  }

  new ResizeObserver(update).observe(svg);
  return { svg, note, update };
}
