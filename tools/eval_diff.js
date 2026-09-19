import { diffWordsWithSpace } from './vendor/diff.js';
import { alignWords } from './eval_scores.js';

export function scoredDiff(reference, transcription) {
  const parts = [];
  let expectedEnd = 0;
  let actualEnd = 0;
  function append(before, after, ignored) {
    for (const part of diffWordsWithSpace(before, after)) {
      parts.push({ ...part, ignored: Boolean(ignored && (part.added || part.removed)) });
    }
  }
  for (const { expected, actual, changed } of alignWords(reference, transcription).alignment) {
    // Punctuation and whitespace between scoring tokens never contribute to WER.
    append(
      expected ? reference.slice(expectedEnd, expected.start) : '',
      actual ? transcription.slice(actualEnd, actual.start) : '',
      true,
    );
    append(
      expected ? reference.slice(expected.start, expected.end) : '',
      actual ? transcription.slice(actual.start, actual.end) : '',
      !changed,
    );
    if (expected) expectedEnd = expected.end;
    if (actual) actualEnd = actual.end;
  }
  append(reference.slice(expectedEnd), transcription.slice(actualEnd), true);
  return parts;
}
