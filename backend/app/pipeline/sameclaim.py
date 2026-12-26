"""Do two sentences make the same claim? Embeddings can't tell: a denial scores 0.93 or more against the claim it denies.

Returning the wrong verdict is far worse than keeping a claim twice, so the rule is strict: the same words and numbers in the
same order. Only ways of writing them are evened out (case, punctuation, spelling, contractions, number formats). Anything
else becomes a claim of its own, and the page links the near match."""
import re
import unicodedata
from functools import lru_cache

# What a unit written after a number means: (unit, how many of it, a word that belongs after it).
_UNITS = {w: (unit, times, after) for unit, times, after, words in (
    ("bc", 1, "", "bc bce"), ("ad", 1, "", "ad ce"), ("bp", 1, "", "bp"),
    ("year", 1, "", "year years yr yrs"), ("year", 1e3, "", "ka kyr"), ("year", 1e6, "", "ma myr"),
    ("year", 1e3, "ago", "kya"), ("year", 1e6, "ago", "mya"),
    ("century", 1, "", "century centuries"), ("month", 1, "", "month months"), ("day", 1, "", "day days"), ("hour", 1, "", "hour hours"),
    ("mm", 1, "", "mm millimetre millimetres millimeter millimeters"), ("cm", 1, "", "cm centimetre centimetres centimeter centimeters"),
    ("m", 1, "", "m metre metres meter meters"), ("km", 1, "", "km kilometre kilometres kilometer kilometers"),
    ("ft", 1, "", "ft foot feet"), ("mile", 1, "", "mile miles"), ("kg", 1, "", "kg kilogram kilograms"),
    ("tonne", 1, "", "t tonne tonnes"), ("ton", 1, "", "ton tons"), ("%", 1, "", "% percent"), ("degree", 1, "", "\u00b0 degree degrees"),
) for w in words.split()}
_TIMES = {"hundred": 1e2, "thousand": 1e3, "million": 1e6, "billion": 1e9}
_NUMBER_WORDS = {w: str(n) for n, w in enumerate(
    "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(), 2)}
_NUMBER_WORDS |= {w: str(n) for n, w in zip(range(30, 100, 10), "thirty forty fifty sixty seventy eighty ninety".split())}
_SPELLING = dict(pair.split("|") for pair in (
    "programme|program programmes|programs colour|color colours|colors centre|center centres|centers grey|gray artefact|artifact "
    "artefacts|artifacts archaeology|archeology archaeological|archeological archaeologist|archeologist archaeologists|archeologists "
    "civilisation|civilization civilisations|civilizations").split())
_TOKEN_RE = re.compile(
    rf"(?:(?<!\w)(-))?(\d+(?:\.\d+)?)(?:(st|nd|rd|th)\b|(?:[\s-]*({'|'.join(_TIMES)})\b)?"
    rf"(?:[\s-]*({'|'.join(sorted(map(re.escape, _UNITS), key=len, reverse=True))})(?![^\W\d_]))?)"
    r"|([^\W\d_]+(?:'[^\W\d_]+)*)|(\S)")


def _fold(text: str) -> str:
    """Lower case and plain quotes. Accents go from Latin letters only: elsewhere they make another letter, and a stroke
    through a word or a sign means "not"."""
    out = []
    for ch in unicodedata.normalize("NFD", text):
        if unicodedata.category(ch) == "No":  # 10\u2076 is not 106, and 3\u00bd is not 31/2
            ch = ("^" if "super" in unicodedata.decomposition(ch) else " ") + ch
        elif "\u0300" <= ch <= "\u036f" and not "\u0334" <= ch <= "\u0338" and out and out[-1].isascii() and out[-1].isalpha():
            continue
        out.append(ch)
    t = unicodedata.normalize("NFKC", "".join(out)).casefold()
    return t.translate({0x2019: "'", 0x2018: "'", 0x02BC: "'", 0x2212: "-", 0x2010: "-", 0x2011: "-", 0x2013: "-", 0x2032: "'", 0x2033: '"', 0x2044: "/"})


def _means_something(sign: str, before: str, after: str) -> bool:
    """Punctuation is dropped, except beside a figure: 1/2, 3,5 and the marks for feet and inches."""
    return not unicodedata.category(sign).startswith("P") or sign in "%\u2030" or before.isdigit() and (sign in "'\"" or after.isdigit() and sign in "/:,.")


@lru_cache(maxsize=8192)
def words_of(text: str) -> tuple[str, ...]:
    """The sentence as a list of words, numbers with their units, and signs, written one way."""
    t = _fold(text or "")
    t = re.sub(r"!\s?=|=\s?/\s?=|<\s?>", " \u2260 ", t)
    t = re.sub(r"(?<!\S)!(?=\w)", " not ", t).replace("&", " and ")
    t = re.sub(r"\b(?:[^\W\d_]\.){2,}", lambda m: m.group().replace(".", ""), t)  # U.S., B.C.
    t = re.sub(r"n't\b", " not", t.replace("won't", "will not").replace("can't", "can not")).replace("cannot", "can not")
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t).replace("per cent", "percent")
    t = re.sub(r"\bad (\d+)", r"\1 ad", t)
    t = re.sub(r"[a-z]+", lambda m: _NUMBER_WORDS.get(m.group(), m.group()), t)
    t = re.sub(r"(?:\b(?:ca?\.|ca|circa|around|approximately|roughly)|[~\u2248])\s*(?=\d)", "about ", t)
    out = []
    for m in _TOKEN_RE.finditer(t):
        minus, number, ordinal, times, unit, word, sign = m.groups()
        if number:
            unit, factor, after = _UNITS.get(unit, ("", 1, ""))
            value = round(float(number) * _TIMES.get(times, 1) * factor, 6)
            if unit == "ad" and 1000 <= value <= 2100:
                unit = ""  # "in AD 1946" is "in 1946"
            out += [f"{minus or ''}{value}{ordinal and '.' or ''}{unit}", *([after] if after else [])]
        elif word:
            out.append(_SPELLING.get(word, word))
        elif _means_something(sign, t[max(m.start() - 1, 0):m.start()], t[m.end():m.end() + 1]):
            out.append(sign)
    return tuple(out)


def same_claim(text: str, claim: str) -> bool:
    return words_of(text) == words_of(claim)
