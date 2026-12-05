import assert from 'node:assert/strict';
import test from 'node:test';
import { placeScatterLabels } from './scatter_labels.js';

const measure = text => text.length * 7;

test('sparse labels stay on one line at the edges and avoid a diagonal chart line', () => {
  const bounds = { left: 10, top: 10, right: 470, bottom: 310 };
  const points = [
    { x: 10, y: 10, radius: 8, text: 'upper left corner' },
    { x: 470, y: 310, radius: 5, text: 'lower right corner' },
    { x: 240, y: 160, radius: 12, text: 'middle of the diagonal' },
  ];
  const labels = placeScatterLabels(points, bounds, measure, 16, [[points[0], points[1]]]);
  assert.equal(labels.length, points.length);
  for (const label of labels) {
    assert.deepEqual(label.lines, [label.point.text]);
    const diagonalY = x => 10 + (x - 10) * 300 / 460;
    assert.ok(label.bottom < diagonalY(label.left) || label.top > diagonalY(label.right));
  }
});

test('a name wider than the plot wraps at a natural break', () => {
  const point = { x: 50, y: 100, radius: 4, text: 'North Harbour' };
  const [label] = placeScatterLabels([point], { left: 0, top: 0, right: 80, bottom: 200 }, measure, 16);
  assert.deepEqual(label.lines, ['North', 'Harbour']);
});

test('random sparse and crowded layouts never cover a marker, another name or the axes', () => {
  let seed = 42;
  function random() {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 2 ** 32;
  }
  for (const width of [250, 600, 1200]) {
    const bounds = { left: 0, top: 0, right: width, bottom: 400 };
    for (const count of [8, 24]) {
      for (let sample = 0; sample < 8; sample++) {
        const points = Array.from({ length: count }, (_, index) => ({
          x: random() * width, y: random() * 400, radius: 3 + random() * 9,
          text: `sample-${index}-${random() < 0.5 ? 'long-identifier' : 'name'}`,
        }));
        const labels = placeScatterLabels(points, bounds, measure, 16);
        assert.ok(labels.length > 0);
        for (const [i, box] of labels.entries()) {
          assert.ok(box.left >= 0 && box.top >= 0 && box.right <= width && box.bottom <= 400);
          for (const other of labels.slice(i + 1)) {
            assert.ok(box.right <= other.left || other.right <= box.left || box.bottom <= other.top || other.bottom <= box.top);
          }
          for (const point of points) {
            const dx = Math.max(0, box.left - point.x, point.x - box.right);
            const dy = Math.max(0, box.top - point.y, point.y - box.bottom);
            assert.ok(Math.hypot(dx, dy) > point.radius);
          }
        }
      }
    }
  }
});
