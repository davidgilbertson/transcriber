// Keep original offsets so the display can use exactly the same word alignment.
function words(text) {
  let previousEnd = 0;
  return [...text.replaceAll('’', "'").matchAll(/[\p{L}\p{N}]+(?:'[\p{L}\p{N}]+)*/gu)]
    .map((match, index) => {
      const boundary = index ? text.slice(previousEnd, match.index).match(/([,;.?])\s+$/)?.[1] ?? '' : '';
      previousEnd = match.index + match[0].length;
      return { value: match[0], start: match.index, end: previousEnd, boundary };
    });
}

function wordsMatch(expected, actual) {
  if (expected.value === actual.value) return true;
  // Only the initial letter may change case when a model chooses a sentence break.
  // Keep acronym spelling significant, even next to a changed boundary.
  return /^([,;][.?]|[.?][,;])$/.test(expected.boundary + actual.boundary)
    && expected.value[0].toLowerCase() === actual.value[0].toLowerCase()
    && expected.value.slice(1) === actual.value.slice(1);
}

export function alignWords(reference, transcription) {
  const expected = words(reference);
  const actual = words(transcription);
  let previous = Array.from({ length: actual.length + 1 }, (_, i) => i);
  const costs = [previous];
  // Minimum number of word insertions, deletions and substitutions (Levenshtein).
  // A replacement counts once, rather than as both a deletion and an insertion.
  for (let i = 1; i <= expected.length; i++) {
    const current = [i];
    for (let j = 1; j <= actual.length; j++) {
      current[j] = Math.min(
        previous[j] + 1,
        current[j - 1] + 1,
        previous[j - 1] + Number(!wordsMatch(expected[i - 1], actual[j - 1])),
      );
    }
    previous = current;
    costs.push(current);
  }
  const alignment = [];
  let i = expected.length;
  let j = actual.length;
  while (i || j) {
    const changed = i && j ? !wordsMatch(expected[i - 1], actual[j - 1]) : true;
    // Prefer a paired word when several minimum-cost alignments are possible.
    if (i && j && costs[i][j] === costs[i - 1][j - 1] + Number(changed)) {
      alignment.push({ expected: expected[--i], actual: actual[--j], changed });
    } else if (i && costs[i][j] === costs[i - 1][j] + 1) {
      alignment.push({ expected: expected[--i], changed: true });
    } else {
      alignment.push({ actual: actual[--j], changed: true });
    }
  }
  return { errors: previous[actual.length], words: expected.length, alignment: alignment.reverse() };
}

export function wordErrors(reference, transcription) {
  const { errors, words } = alignWords(reference, transcription);
  return { errors, words };
}
