#!/usr/bin/env python3
"""
word_freq.py — Stream a corpus, count token frequencies, print top 100.

Memory-efficient: reads line-by-line, never holds the full file in RAM.
"""

import re
import sys
from collections import Counter

# Regex tuned for Darija/Arabizi lyrics: keeps latin letters, digits,
# apostrophes (n'koun), and Arabic script ranges. Drops punctuation.
TOKEN_RE = re.compile(r"[\w\u0600-\u06FF']+", re.UNICODE)


def iter_tokens(path: str):
    """Yield lowercase tokens from a file, one line at a time."""
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            for tok in TOKEN_RE.findall(line.lower()):
                # Skip pure-punctuation / single apostrophe artifacts
                if tok.strip("'"):
                    yield tok


def main(corpus_path: str, top_n: int = 100) -> None:
    counts = Counter()
    total = 0

    for tok in iter_tokens(corpus_path):
        counts[tok] += 1
        total += 1

    if total == 0:
        print("Corpus is empty or unreadable.", file=sys.stderr)
        return

    print(f"Total tokens: {total:,}")
    print(f"Unique tokens: {len(counts):,}\n")
    print(f"{'Rank':>4}  {'Word':<25} {'Freq':>10}  {'%':>6}")
    print("-" * 50)

    for rank, (word, freq) in enumerate(counts.most_common(top_n), start=1):
        pct = 100.0 * freq / total
        print(f"{rank:>4}  {word:<25} {freq:>10,}  {pct:>5.2f}%")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python word_freq.py <corpus_file> [top_n]", file=sys.stderr)
        sys.exit(1)

    path = sys.argv[1]
    top_n = int(sys.argv[2]) if len(sys.argv) > 2 else 100
    main(path, top_n)