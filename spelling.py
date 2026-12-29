"""Recognise more regional variants than we can safely change without context."""

import re

from breame.spelling import AMERICAN_ENGLISH_SPELLINGS, BRITISH_ENGLISH_SPELLINGS

EXTRA_PAIRS = {"analyzer": "analyser", "analyzers": "analysers"}
SPELLING_VARIANTS = (
    AMERICAN_ENGLISH_SPELLINGS.keys()
    | BRITISH_ENGLISH_SPELLINGS.keys()
    | EXTRA_PAIRS.keys()
    | set(EXTRA_PAIRS.values())
)


def is_spelling_variant(word: str) -> bool:
    return word.removesuffix("'s") in SPELLING_VARIANTS


def safe_pair(us: str, uk: str) -> bool:
    # A meter can be a measuring device. A micrometer can be a tool.
    if us in {"meter", "meters", "micrometer", "micrometers"}:
        return False
    # Only accept these changes when the dictionary confirms the entire pair.
    return (
        us.replace("iz", "is").replace("yz", "ys") == uk
        or us.replace("or", "our") == uk
        or us.replace("er", "re") == uk
        or uk.replace("ll", "l") == us
        or us.replace("gray", "grey") == uk
        or us
        in {
            "aluminum",
            "jewelry",
            "aging",
            "practiced",
            "practicing",
            "defense",
            "defenses",
            "offense",
            "offenses",
        }
    )


UK_SPELLINGS = {
    us: uk for us, uk in AMERICAN_ENGLISH_SPELLINGS.items() if safe_pair(us, uk)
} | EXTRA_PAIRS


def use_uk_spelling(text: str) -> str:
    def convert(match: re.Match[str]) -> str:
        word = match[0]
        replacement = UK_SPELLINGS.get(word.lower())
        if not replacement:
            return word
        if word.isupper():
            return replacement.upper()
        if word.istitle():
            return replacement.capitalize()
        return replacement if word.islower() else word

    # Match links and email addresses as a unit so their components stay intact.
    return re.sub(r"https?://\S+|\S+@\S+|\w+", convert, text)
