"""Fictional but plausible coin names/tickers that collide with no listed coin (CoinGecko list)."""
import json
import re
from pathlib import Path

import numpy as np

REF = Path(__file__).resolve().parent.parent / "data" / "coingecko_coins_list.json"

ROOTS = ["aster", "lumen", "vela", "orbit", "kair", "tess", "helio", "prism", "cobal", "ember", "quant", "aurel",
         "zephyr", "merid", "corv", "halcy", "lyr", "onyx", "sol", "terra", "nimb", "vort", "cirr", "astr", "cael",
         "nov", "lux", "mira", "sela", "ondr", "tyde", "sable", "argo", "fenn", "vey", "kova", "rune", "glyph",
         "ferro", "lith", "cypr", "dawn", "ash", "brisk", "pell", "verd", "cind", "flux", "nexa", "zenn", "obel",
         "plinth", "quill", "rho", "sigil", "talon", "umbr", "vant", "wisp", "yarr", "zinn", "alto", "basil",
         "corin", "delph", "ely", "fjor", "gale", "hyper", "isle", "jade", "kelp", "lore", "mosa", "nadir", "opal",
         "pira", "quor", "rill", "strat", "thal", "ulma", "vire", "wend", "xen", "yuma", "zola", "arca", "bryn",
         "cove", "dune", "echo", "fable", "gild", "hearth", "iris", "juno", "kite", "lattic", "mast", "north"]
MORPHS = ["", "a", "ia", "on", "ex", "is", "ium", "o", "ara", "net", "fi", "ix", "en", "us", "ar", "io", "ly"]
ONSETS = ["v", "k", "z", "n", "l", "s", "t", "m", "r", "b", "d", "f", "p", "j", "br", "tr", "pr", "st"]
VOWELS = ["a", "e", "i", "o", "u", "a", "e", "o"]
CODAS = ["", "", "", "n", "r", "s", "x", "l"]
SECOND_WORDS = ["", "", "", "", "", "", "", " Network", " Protocol", " Chain", " Finance", " AI", " Labs"]


def _known():
    coins = json.loads(REF.read_text())
    syms = {c["symbol"].upper() for c in coins}
    names = {re.sub(r"[^a-z0-9]", "", c["name"].lower()) for c in coins}
    return syms, names


def _word(rng):
    if rng.random() < 0.7:
        root, morph = str(rng.choice(ROOTS)), str(rng.choice(MORPHS))
        if root[-1] in "aeiouy" and morph[:1] in tuple("aeiouy"):
            morph = morph[1:]
        return (root + morph).capitalize(), root
    n = rng.integers(2, 4)
    w = "".join(rng.choice(ONSETS) + rng.choice(VOWELS) for _ in range(n)) + rng.choice(CODAS)
    return w.capitalize(), w[:3].lower()


def _ticker(word, rng):
    w = word.upper()
    consonants = w[0] + re.sub(r"[AEIOUY]", "", w[1:])
    options = [w[:3], w[:4], consonants[:3], consonants[:4], (w[0] + consonants[1:4]), w[:5]]
    return [o for o in options if len(o) >= 3]


def generate(n, seed):
    rng = np.random.default_rng(seed + 7919)
    known_syms, known_names = _known()
    used_syms, used_names, used_stems, out = set(), set(), set(), []
    while len(out) < n:
        word, stem = _word(rng)
        if not 3 <= len(word) <= 9 or stem in used_stems or word[:4].lower() in used_stems:
            continue
        name = word + rng.choice(SECOND_WORDS)
        key = re.sub(r"[^a-z0-9]", "", word.lower())
        if key in known_names or key in used_names or re.sub(r"[^a-z0-9]", "", name.lower()) in known_names:
            continue
        for sym in _ticker(word, rng):
            if sym not in known_syms and sym not in used_syms:
                out.append((sym, name))
                used_syms.add(sym)
                used_names.add(key)
                used_stems.update({stem, word[:4].lower()})
                break
    return out


if __name__ == "__main__":
    for s, nm in generate(100, 1):
        print(f"{s:6s} {nm}")
