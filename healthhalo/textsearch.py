"""Small TF-IDF search in NumPy: weighted term overlap between a question and known texts."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable

import numpy as np

STOP = set("a an and are as at be by do does for from how i in is it its me my of on or that the "
           "this to was what when where which who why will with you your".split())  # fmt: skip


def characters(text: str) -> list[str]:
    """Letter groups of 2 to 4 inside words, so spelling variants and Tamil endings still match."""
    out = []
    for word in re.findall(r"[^\s?!.,;:()\"']+", text.lower()):
        word = f" {word} "
        out += [word[i : i + n] for n in (2, 3, 4) for i in range(len(word) - n + 1)]
    return out


def words(text: str) -> list[str]:
    found = [w for w in re.findall(r"\w\w+", text.lower()) if w not in STOP]
    return found + [f"{a} {b}" for a, b in zip(found, found[1:], strict=False)]


class Index:
    def __init__(self, texts: list[str], split: Callable[[str], list[str]]):
        self.split = split
        counts = [Counter(split(t)) for t in texts]
        seen = Counter(term for c in counts for term in c)
        self.column = {term: k for k, term in enumerate(sorted(seen))}
        self.idf = np.array([np.log((1 + len(texts)) / (1 + seen[t])) + 1 for t in self.column])
        self.rows = np.array([self._row(c) for c in counts], dtype=np.float32)

    def _row(self, counts: Counter) -> np.ndarray:
        row = np.zeros(len(self.column))
        for term, n in counts.items():
            if term in self.column:
                k = self.column[term]
                row[k] = (1 + np.log(n)) * self.idf[k]
        return row / (np.linalg.norm(row) or 1.0)

    def scores(self, text: str) -> np.ndarray:
        return self.rows @ self._row(Counter(self.split(text)))
