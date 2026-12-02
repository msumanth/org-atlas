"""Do two task names look like the same piece of work?

Deliberately simple and word-based: no language model, no knowledge of
acronyms. It only has to be good enough to decide which pairs are worth
asking people about; people give the answer.
"""
import re

STOPWORDS = {"a", "an", "and", "for", "from", "in", "of", "on", "the", "to", "with"}
ASK_FROM = 0.6  # ask about a pair when the names score at least this


def words(name: str) -> frozenset[str]:
    out = set()
    for word in re.findall(r"[a-z0-9]+", name.lower()):
        if word in STOPWORDS:
            continue
        for ending, shortest_stem in (("ing", 3), ("es", 3), ("ed", 3), ("s", 2)):
            if word.endswith(ending) and len(word) - len(ending) >= shortest_stem:
                word = word[: -len(ending)]
                break
        if len(word) > 3 and word.endswith("e"):
            word = word[:-1]  # so "approve" and "approved" meet at "approv"
        out.add(word)
    return frozenset(out)


def score(a: str, b: str) -> float:
    """0 to 1. One name's words all appearing in the other counts as a strong match."""
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return 0.0
    if wa == wb:
        return 1.0
    small, large = sorted((wa, wb), key=len)
    if len(small) >= 2 and small <= large:
        return 0.9
    return len(wa & wb) / len(wa | wb)
