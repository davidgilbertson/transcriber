import assert from 'node:assert/strict';
import { wordErrors } from './eval_scores.js';
import { scoredDiff } from './eval_diff.js';

assert.deepEqual(wordErrors('Hello, WORLD!', 'hello world'), { errors: 2, words: 2 });
assert.deepEqual(wordErrors('It’s fine.', "It's fine"), { errors: 0, words: 2 });
assert.deepEqual(wordErrors('the cat sat', 'the dog sat'), { errors: 1, words: 3 });
assert.deepEqual(wordErrors('the cat sat', 'the cat'), { errors: 1, words: 3 });
assert.deepEqual(wordErrors('the cat sat', 'the small cat sat'), { errors: 1, words: 3 });
assert.deepEqual(wordErrors('go go home', 'go home'), { errors: 1, words: 3 });
assert.deepEqual(wordErrors('', ''), { errors: 0, words: 0 });
assert.deepEqual(wordErrors('', 'invented words'), { errors: 2, words: 0 });
assert.deepEqual(wordErrors('café 42', 'café 43'), { errors: 1, words: 2 });
console.log('Word-error scoring checks passed.');

const examples = [
  ['dam went online, or is it the sort...', 'dam went online? Or is it the sort...', 0],
  ['Use NASA.', 'use nasa?', 2],
  ['foo/bar', 'foo slash bar', 1],
  ['The cat, sat.', 'the dog? sat!', 2],
  ["I can't go.", 'I cant go.', 1],
  ['It’s fine.', "It's fine!", 0],
  ['go go home', 'go home', 1],
  ['foo/bar', 'foo bar', 0],
  ['Hello.', '', 1],
  ['', 'Hello!', 1],
  ['?', '.', 0],
  ['İ foo', 'i bar', 2],
  ['Yes, this works.', 'Yes. This works.', 0],
  ['Yes; this works.', 'Yes? This works.', 0],
  ['Yes. This works.', 'Yes, this works.', 0],
  ['Yes, this works.', 'Yes, This works.', 1],
  ['Yes, this works.', 'Yes. That works.', 1],
  ['Yes, this works.', 'Yes, that works.', 1],
  ['GERD', 'gerd', 1],
  ['Yes, GERD works.', 'Yes. Gerd works.', 1],
  ['this works.', 'This works.', 1],
  [', this works.', '. This works.', 1],
];
for (const [reference, transcription, errors] of examples) {
  const parts = scoredDiff(reference, transcription);
  assert.equal(parts.filter(part => !part.added).map(part => part.value).join(''), reference);
  assert.equal(parts.filter(part => !part.removed).map(part => part.value).join(''), transcription);
  assert.equal(wordErrors(reference, transcription).errors, errors);
  if (!errors) assert.ok(parts.filter(part => part.added || part.removed).every(part => part.ignored));
}
const mixed = scoredDiff('The cat, sat.', 'the dog? sat!');
assert.deepEqual(mixed.filter(part => (part.added || part.removed) && !part.ignored).map(part => part.value), ['The', 'the', 'cat', 'dog']);
const acronym = scoredDiff('Yes, GERD works.', 'Yes. Gerd works.');
assert.deepEqual(acronym.filter(part => (part.added || part.removed) && !part.ignored).map(part => part.value), ['GERD', 'Gerd']);
const slash = scoredDiff('foo/bar', 'foo slash bar');
assert.deepEqual(slash.filter(part => (part.added || part.removed) && !part.ignored).map(part => part.value), ['slash']);
console.log('Score-aligned highlighting checks passed.');
