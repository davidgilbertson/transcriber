import { parse } from './vendor/smol-toml.js';
import { createEvalScatter } from './eval_scatter.js';

const EXCLUDED_MODELS_KEY = 'transcriber.evals.excludedModels';

function loadExcludedModels(models) {
  try {
    const saved = JSON.parse(localStorage.getItem(EXCLUDED_MODELS_KEY));
    return new Set(Array.isArray(saved) ? models.filter(model => saved.includes(model)) : []);
  } catch {
    return new Set();
  }
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function loadText(url, { optional = false } = {}) {
  // Refresh must pick up hand edits even when the server sends cache headers.
  const response = await fetch(url, { cache: 'no-store' });
  if (optional && response.status === 404) return '{}';
  if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
  return response.text();
}

function errorRate(score) {
  return score?.words ? 100 * score.errors / score.words : null;
}

function metric(value, maximum, kind, label) {
  const node = element('div', `metric ${kind}${label ? ' labeled' : ''}`);
  if (label) node.append(element('span', 'metric-label', label));
  const track = element('div', 'metric-track');
  track.setAttribute('aria-hidden', 'true');
  const fill = element('div', 'metric-fill');
  fill.style.width = `${maximum && value !== null ? value / maximum * 100 : 0}%`;
  track.append(fill);
  const number = value === null ? '—' : `${value.toFixed(1)}${kind === 'errors' ? '%' : 's'}`;
  node.append(track, element('span', 'metric-value', number));
  return node;
}

function render(results, prices, cachedScores) {
  const runs = Object.entries(results).sort(([a], [b]) => b.localeCompare(a));
  const models = [...new Set(runs.flatMap(([, run]) => Object.keys(run.models)))];
  const excludedModels = loadExcludedModels(models);
  const resultRows = new Map(models.map(model => [model, []]));
  const times = runs.flatMap(([, run]) => Object.values(run.models).map(entry => entry.response_time_s));
  const maximum = Math.max(0, ...times);
  const means = new Map(models.map(model => {
    const values = runs.filter(([, run]) => model in run.models).map(([, run]) => run.models[model].response_time_s);
    return [model, values.reduce((sum, time) => sum + time, 0) / values.length];
  }));
  const maxMean = Math.max(0, ...means.values());
  const scores = new Map();
  const totals = new Map(models.map(model => [model, { errors: 0, words: 0 }]));
  let needsScoring = false;
  for (const [name, run] of runs) {
    const runScores = new Map();
    if (run.correct_text !== undefined) {
      const cached = cachedScores[name];
      for (const [model, entry] of Object.entries(run.models)) {
        const score = cached?.models[model];
        if (cached?.reference !== run.correct_text || score?.text !== entry.text) {
          needsScoring = true;
          continue;
        }
        runScores.set(model, score);
        totals.get(model).errors += score.errors;
        totals.get(model).words += score.words;
      }
    }
    scores.set(name, runScores);
  }
  const status = document.querySelector('#status');
  status.hidden = !needsScoring;
  if (needsScoring) status.textContent = 'Run uv run python -m tools.score_evals, then refresh to update scores.';
  const maxErrorRate = Math.max(0, ...[...scores.values()].flatMap(run => [...run.values()].map(score => errorRate(score) ?? 0)));
  const maxTotalErrorRate = Math.max(0, ...[...totals.values()].map(score => errorRate(score) ?? 0));
  const rates = new Map(models.map(model => {
    const amount = prices[model]?.match(/^\$(\d+(?:\.\d+)?)\/hr$/)?.[1];
    return [model, amount === undefined ? null : Number(amount)];
  }));
  const points = models.map(model => ({
    model, wer: errorRate(totals.get(model)), seconds: means.get(model), price: rates.get(model),
  })).filter(point => point.wer !== null);
  const scatter = points.length ? createEvalScatter(points, excludedModels) : null;
  const summary = element('section', 'summary');
  summary.append(element('h2', '', 'Model Summary'));
  const table = element('table');
  const head = element('thead');
  const headings = element('tr');
  for (const label of ['', 'Model', 'WER ↓', 'Mean response time ↓', 'Approx USD / hour']) {
    const cell = element('th', '', label);
    cell.scope = 'col';
    if (label.startsWith('WER') || label.startsWith('Mean response')) cell.className = 'metric-column';
    if (label.startsWith('WER')) cell.title = 'Lower is better. Word insertions, deletions and substitutions per 100 reference words, pooled across scored recordings. SCTK matches capitalization and punctuation in the accepted reference.';
    headings.append(cell);
  }
  head.append(headings);
  table.append(head);
  const body = element('tbody');
  for (const model of models) {
    const row = element('tr');
    const visibility = element('td', 'visibility');
    const checkbox = element('input');
    checkbox.type = 'checkbox';
    checkbox.defaultChecked = !excludedModels.has(model);
    checkbox.setAttribute('aria-label', `Show ${model} in results`);
    checkbox.addEventListener('change', () => {
      if (checkbox.checked) excludedModels.delete(model);
      else excludedModels.add(model);
      for (const resultRow of resultRows.get(model)) resultRow.hidden = !checkbox.checked;
      scatter?.update();
      try {
        localStorage.setItem(EXCLUDED_MODELS_KEY, JSON.stringify([...excludedModels]));
      } catch {
        // Filtering still works for this page when storage is unavailable.
      }
    });
    visibility.append(checkbox);
    const speed = element('td');
    speed.append(metric(means.get(model), maxMean, 'duration', ''));
    const total = totals.get(model);
    const score = element('td');
    score.append(metric(errorRate(total), maxTotalErrorRate, 'errors', ''));
    score.title = `${total.errors} word errors / ${total.words} reference words`;
    row.append(visibility, element('td', '', model), score, speed, element('td', '', prices[model] ?? 'Not listed'));
    body.append(row);
  }
  table.append(body);
  summary.append(table);
  if (scatter) {
    summary.append(scatter.svg, scatter.note);
  }
  let totalCost = 0;
  let unpricedResults = 0;
  for (const [, run] of runs) {
    for (const model of Object.keys(run.models)) {
      const hourlyRate = rates.get(model);
      if (run.duration_s === undefined || hourlyRate === null) {
        unpricedResults++;
        continue;
      }
      totalCost += run.duration_s / 3600 * hourlyRate;
    }
  }
  const costNote = element('p', 'cost-note', `Estimated total eval cost: US$${totalCost.toFixed(3)}${unpricedResults ? ` (${unpricedResults} results unpriced)` : ''}`);
  costNote.title = 'Audio duration × listed model price, summed over cached results. Excludes retries and deleted results; uses the prices currently listed.';
  summary.append(costNote);
  document.querySelector('#summary').replaceChildren(...(models.length ? [summary] : []));

  const sections = runs.map(([name, run], index) => {
    const section = element('section', 'run');
    section.append(element('h2', 'run-header', `#${index + 1} · ${name}`));
    const correct = element('div', 'row correct');
    correct.append(element('div', 'meta name', 'Correct text'), element('div', 'text', run.correct_text ?? 'No reference yet — run the eval script to get a successful transcription.'));
    section.append(correct);
    for (const [model, entry] of Object.entries(run.models)) {
      const row = element('div', 'row');
      row.hidden = excludedModels.has(model);
      const meta = element('div', 'meta');
      meta.append(element('div', 'name', model));
      const score = scores.get(name).get(model);
      const metrics = element('div', 'metrics');
      const errors = metric(errorRate(score), maxErrorRate, 'errors', 'WER');
      errors.title = score ? `${score.errors} word errors / ${score.words} reference words. Bar scale shared across all recordings.` : 'No current score';
      const duration = metric(entry.response_time_s, maximum, 'duration', 'Time');
      duration.title = 'Response time. Bar scale shared across all recordings.';
      metrics.append(errors, duration);
      meta.append(metrics);
      const text = element('div', 'text');
      if (!score) {
        text.textContent = entry.text;
      } else {
        for (const [op, value] of score.parts) {
          text.append(op === 'C' ? document.createTextNode(value) : element(op === 'D' ? 'del' : 'mark', '', value));
        }
      }
      row.append(meta, text);
      section.append(row);
      resultRows.get(model).push(row);
    }
    return section;
  });
  document.querySelector('#runs').replaceChildren(...sections);
}

try {
  const [results, prices, scores] = await Promise.all([
    loadText('../.private/eval_results.toml'),
    loadText('./eval_prices.json'),
    loadText('../.private/eval_scores.json', { optional: true }),
  ]);
  render(parse(results), JSON.parse(prices), JSON.parse(scores));
} catch (error) {
  const status = document.querySelector('#status');
  status.className = 'error';
  status.hidden = false;
  status.textContent = `Could not load evals. Check the results file, then refresh.\n${error.message}`;
}
