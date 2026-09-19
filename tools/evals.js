import { parse } from './vendor/smol-toml.js';
import { scoredDiff } from './eval_diff.js';
import { wordErrors } from './eval_scores.js';

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function loadText(url) {
  // Refresh must pick up hand edits even when the server sends cache headers.
  const response = await fetch(url, { cache: 'no-store' });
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

function render(results, prices) {
  const runs = Object.entries(results).sort(([a], [b]) => b.localeCompare(a));
  const models = [...new Set(runs.flatMap(([, run]) => Object.keys(run.models)))];
  const times = runs.flatMap(([, run]) => Object.values(run.models).map(entry => entry.response_time_s));
  const maximum = Math.max(0, ...times);
  const means = new Map(models.map(model => {
    const values = runs.filter(([, run]) => model in run.models).map(([, run]) => run.models[model].response_time_s);
    return [model, values.reduce((sum, time) => sum + time, 0) / values.length];
  }));
  const maxMean = Math.max(0, ...means.values());
  const scores = new Map();
  const totals = new Map(models.map(model => [model, { errors: 0, words: 0 }]));
  for (const [name, run] of runs) {
    const runScores = new Map();
    if (run.correct_text !== undefined) {
      for (const [model, entry] of Object.entries(run.models)) {
        const score = wordErrors(run.correct_text, entry.text);
        runScores.set(model, score);
        totals.get(model).errors += score.errors;
        totals.get(model).words += score.words;
      }
    }
    scores.set(name, runScores);
  }
  const maxErrorRate = Math.max(0, ...[...scores.values()].flatMap(run => [...run.values()].map(score => errorRate(score) ?? 0)));
  const maxTotalErrorRate = Math.max(0, ...[...totals.values()].map(score => errorRate(score) ?? 0));
  const summary = element('section', 'summary');
  summary.append(element('h2', '', 'Model Summary'));
  const table = element('table');
  const head = element('thead');
  const headings = element('tr');
  for (const label of ['Model', 'WER ↓', 'Mean response time ↓', 'Approx USD / hour']) {
    const cell = element('th', '', label);
    cell.scope = 'col';
    if (label.startsWith('WER') || label.startsWith('Mean response')) cell.className = 'metric-column';
    if (label.startsWith('WER')) cell.title = 'Lower is better. Word insertions, deletions and substitutions per 100 reference words, pooled across recordings. Case-sensitive, except initial-letter case when comma/semicolon changes to period/question mark or vice versa. Most punctuation is ignored.';
    headings.append(cell);
  }
  head.append(headings);
  table.append(head);
  const body = element('tbody');
  for (const model of models) {
    const row = element('tr');
    const speed = element('td');
    speed.append(metric(means.get(model), maxMean, 'duration', ''));
    const total = totals.get(model);
    const score = element('td');
    score.append(metric(errorRate(total), maxTotalErrorRate, 'errors', ''));
    score.title = `${total.errors} word errors / ${total.words} reference words`;
    row.append(element('td', '', model), score, speed, element('td', '', prices[model] ?? 'Not listed'));
    body.append(row);
  }
  table.append(body);
  summary.append(table);
  let totalCost = 0;
  let unpricedResults = 0;
  for (const [, run] of runs) {
    for (const model of Object.keys(run.models)) {
      const hourlyRate = prices[model]?.match(/^\$(\d+(?:\.\d+)?)\/hr$/);
      if (run.duration_s === undefined || !hourlyRate) {
        unpricedResults++;
        continue;
      }
      totalCost += run.duration_s / 3600 * Number(hourlyRate[1]);
    }
  }
  const costNote = element('p', 'cost-note', `Estimated total eval cost: US$${totalCost.toFixed(3)}${unpricedResults ? ` (${unpricedResults} results unpriced)` : ''}`);
  costNote.title = 'Audio duration × listed model price, summed over cached results. Excludes retries and deleted results; uses the prices currently listed.';
  summary.append(costNote);
  document.querySelector('#summary').replaceChildren(...(models.length ? [summary] : []));

  const sections = runs.map(([name, run]) => {
    const section = element('section', 'run');
    section.append(element('h2', 'run-header', name));
    const correct = element('div', 'row correct');
    correct.append(element('div', 'meta name', 'Correct text'), element('div', 'text', run.correct_text ?? 'No reference yet — run the eval script to get a successful transcription.'));
    section.append(correct);
    for (const [model, entry] of Object.entries(run.models)) {
      const row = element('div', 'row');
      const meta = element('div', 'meta');
      meta.append(element('div', 'name', model));
      const score = scores.get(name).get(model);
      const metrics = element('div', 'metrics');
      const errors = metric(errorRate(score), maxErrorRate, 'errors', 'WER');
      errors.title = score ? `${score.errors} word errors / ${score.words} reference words; case-sensitive except initial-letter case at changed sentence boundaries. Most punctuation is ignored. Bar scale shared across all recordings.` : 'No reference text';
      const duration = metric(entry.response_time_s, maximum, 'duration', 'Time');
      duration.title = 'Response time. Bar scale shared across all recordings.';
      metrics.append(errors, duration);
      meta.append(metrics);
      const text = element('div', 'text');
      if (run.correct_text === undefined) {
        text.textContent = entry.text;
      } else {
        // Keep deletions visible: a model that omits a word must still show a difference.
        for (const part of scoredDiff(run.correct_text, entry.text)) {
          if (!part.value.trim()) {
            text.append(document.createTextNode(part.value));
            continue;
          }
          const node = element(part.added ? 'mark' : part.removed ? 'del' : 'span', part.ignored ? 'ignored' : '', part.value);
          if (part.added || part.removed) node.title = part.ignored ? 'Ignored by WER' : 'Contributes to a word error';
          text.append(node);
        }
      }
      row.append(meta, text);
      section.append(row);
    }
    return section;
  });
  document.querySelector('#runs').replaceChildren(...sections);
}

try {
  const [results, prices] = await Promise.all([
    loadText('../.private/eval_results.toml'),
    loadText('./eval_prices.json'),
  ]);
  render(parse(results), JSON.parse(prices));
} catch (error) {
  const status = document.querySelector('#status');
  status.className = 'error';
  status.hidden = false;
  status.textContent = `Could not load evals. Check the results file, then refresh.\n${error.message}`;
}
