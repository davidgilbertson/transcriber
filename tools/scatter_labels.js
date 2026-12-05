const clamp = (value, min, max) => Math.max(min, Math.min(max, value));

function clearance(point, box) {
  const x = clamp(point.x, box.left, box.right);
  const y = clamp(point.y, box.top, box.bottom);
  return Math.hypot(point.x - x, point.y - y) - point.radius;
}

function hitsMarker([start, end], point) {
  const dx = end.x - start.x, dy = end.y - start.y;
  const fraction = clamp(((point.x - start.x) * dx + (point.y - start.y) * dy) / (dx * dx + dy * dy), 0, 1);
  return Math.hypot(point.x - start.x - fraction * dx, point.y - start.y - fraction * dy) < point.radius + 1;
}

// At a plot edge the box may slide sideways. Let the connector meet its
// facing edge off-centre so several connectors can still fan out.
function attach(start, shift, low, high) {
  return clamp(start < low || start > high ? start : start + shift, low, high);
}

// Clip a segment against each pair of parallel edges. If the two surviving
// parameter intervals overlap, some part of the segment is inside the box.
function hitsBox([a, b], box, padding) {
  let from = 0, to = 1;
  for (const [start, end, low, high] of [
    [a.x, b.x, box.left - padding, box.right + padding],
    [a.y, b.y, box.top - padding, box.bottom + padding],
  ]) {
    if (start === end) {
      if (start < low || start > high) return false;
      continue;
    }
    const enter = (low - start) / (end - start), leave = (high - start) / (end - start);
    from = Math.max(from, Math.min(enter, leave));
    to = Math.min(to, Math.max(enter, leave));
    if (from > to) return false;
  }
  return true;
}

function crosses([a, b], [c, d]) {
  const side = (p, q, v) => (q.x - p.x) * (v.y - p.y) - (q.y - p.y) * (v.x - p.x);
  return side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;
}

function conflicts(a, b) {
  return (a.left < b.right + 5 && a.right > b.left - 5 && a.top < b.bottom + 5 && a.bottom > b.top - 5)
    || hitsBox(a.link, b, 2) || hitsBox(b.link, a, 2) || crosses(a.link, b.link);
}

// Try one balanced break at a word or identifier boundary. Keep punctuation
// with the name so model IDs, version numbers, etc. still read correctly.
function wrap(text, measure) {
  let best, width = Infinity;
  for (const match of text.matchAll(/[\s/_-]+/g)) {
    const split = match.index + match[0].length;
    const lines = [text.slice(0, split).trimEnd(), text.slice(split).trimStart()];
    if (!lines.every(Boolean)) continue;
    const widest = Math.max(...lines.map(measure));
    if (widest < width) {
      best = lines;
      width = widest;
    }
  }
  return best;
}

// All coordinates are in plot pixels. Points carry {x, y, radius, text}.
// Supply the renderer's text-width function and line height. Optional segments
// are pairs of {x, y} endpoints for chart marks the labels should avoid.
export function placeScatterLabels(points, bounds, measure, lineHeight, segments = []) {
  function candidates(point, lines) {
    const width = Math.ceil(Math.max(...lines.map(measure))) + 2;
    const height = lines.length * lineHeight;
    if (width > bounds.right - bounds.left || height > bounds.bottom - bounds.top) return [];
    const options = [];
    // Keep nearby horizontal names on a common baseline with their markers.
    const directions = [[1, 0], [-1, 0], [0, -1], [0, 1], [1, -1], [-1, -1], [1, 1], [-1, 1],
      [1, -2], [-1, -2], [1, 2], [-1, 2], [2, -1], [-2, -1], [2, 1], [-2, 1]];
    for (const gap of [6, 18, 34, 54, 80, 112]) {
      for (const [rank, [dx, dy]] of directions.entries()) {
        const offset = (point.radius + gap) / Math.hypot(dx, dy);
        const left = clamp(point.x + dx * offset + (Math.sign(dx) - 1) * width / 2, bounds.left, bounds.right - width);
        const top = clamp(point.y + dy * offset + (Math.sign(dy) - 1) * height / 2, bounds.top, bounds.bottom - height);
        const box = { left, top, right: left + width, bottom: top + height };
        if (clearance(point, box) < 4) continue;
        const tip = { x: attach(point.x, dx * offset, left, box.right), y: attach(point.y, dy * offset, top, box.bottom) };
        const distance = Math.hypot(tip.x - point.x, tip.y - point.y);
        const start = {
          x: point.x + (tip.x - point.x) * point.radius / distance,
          y: point.y + (tip.y - point.y) * point.radius / distance,
        };
        const link = [start, tip];
        if (segments.some(segment => hitsBox(segment, box, 2) || crosses(segment, link))) continue;
        let nearest = Infinity;
        for (const other of points) {
          if (other === point) continue;
          nearest = Math.min(nearest, clearance(other, box));
          if (nearest < 4 || hitsMarker(link, other)) {
            nearest = 0;
            break;
          }
        }
        if (nearest < 4) continue;
        const reach = distance - point.radius;
        const ambiguous = nearest < reach + 7;
        const leader = reach > 12 || ambiguous;
        const cost = reach + rank * 0.8 + (leader ? 12 : 0) + (ambiguous ? 20 : 0) + (lines.length - 1) * 100;
        options.push({ ...box, point, lines, link, leader, cost });
      }
    }
    return options;
  }

  const groups = points.map(point => candidates(point, [point.text]).sort((a, b) => a.cost - b.cost));
  function solve() {
    // Start with constrained points, then give each point a chance to improve
    // its position once it knows where all of its neighbours actually landed.
    const order = groups.toSorted((a, b) => a.length - b.length);
    let best = [], bestCost = Infinity;
    for (const sequence of [order, order.toReversed(), groups]) {
      const placed = new Map();
      for (const group of [...sequence, ...sequence.toReversed()]) {
        placed.delete(group);
        const others = [...placed.values()];
        const choice = group.find(option => others.every(other => !conflicts(option, other)));
        if (choice) placed.set(group, choice);
      }
      // A valid greedy choice can monopolise the only usable spot for a
      // neighbour. Try moving its occupants before giving up on a name.
      for (const group of sequence) {
        if (placed.has(group)) continue;
        for (const choice of group) {
          const blockers = [...placed].filter(([, other]) => conflicts(choice, other));
          if (blockers.length > 2) continue;
          const occupied = new Map(placed);
          for (const [key] of blockers) occupied.delete(key);
          occupied.set(group, choice);
          for (const [key] of blockers) {
            const neighbours = [...occupied.values()];
            const free = key.find(option => neighbours.every(other => !conflicts(option, other)));
            if (!free) break;
            occupied.set(key, free);
          }
          if (occupied.size === placed.size + 1) {
            for (const [key, option] of occupied) placed.set(key, option);
            break;
          }
        }
      }
      const labels = [...placed.values()];
      const cost = labels.reduce((total, label) => total + label.cost, 0);
      if (labels.length > best.length || (labels.length === best.length && cost < bestCost)) {
        best = labels;
        bestCost = cost;
      }
    }
    return best;
  }
  const singleLine = solve();
  if (singleLine.length === points.length) return singleLine;
  for (const [index, point] of points.entries()) {
    const lines = wrap(point.text, measure);
    if (lines) groups[index].push(...candidates(point, lines));
    groups[index].sort((a, b) => a.cost - b.cost);
  }
  const wrapped = solve();
  return wrapped.length > singleLine.length ? wrapped : singleLine;
}
