"""Search of a text for the value that a blinding hides (offset, seed, salt). Used by contracts/validate.py for a blinded
measurement-spec with blinding.mode; advisory, and partial by design: an ambiguous form is not reported.

Two detectors read the text, and a value that either finds is reported: the patterns of contracts 3.39.0 (PATTERN, BLOCK_PATTERN) and the
rules below. Only the numbers named in EXEMPTIONS are taken out first; each entry says what its number is.

The rules cut the text into tokens: protected names with digits (X(3872), Run 2, 76Ge), numbers (digits, English words, Chinese
numerals), words and single signs. A number is the hidden value when one of these rules holds:

1. name, link, number: 'hidden offset is 3', 'blinding seed: 325'. Up to MAX_GAP tokens may stand between name and link. The
   link is lost at any other word ('is applied to 1.5'); the search ends at a sentence end and, after a comma or a word such as
   'with', at a noun with a value of its own (', fit error 0.3').
2. name, number without a link: 'hidden offset 3.25', '(3)', '[3.25 MeV]'. The number needs a decimal part, an exponent or a
   unit, or it ends the clause.
3. number and unit before the name: '2.5 MeV blinding shift'; a count before 'salt events'; 'by 3.4 MeV (hidden)'.

For the rules a whole number or a number in words that counts something ('two methods', '2 custodians') is no value, unless '=', ':' or
another sure link stands before it or the name is that of a seed."""
from __future__ import annotations

import re

_NO_HINT = "(?!(?:blind|hidden|secret|salt|offset|shift|seed|value))"  # 'phi_s' is a name, 'phi_blinding_offset' names the value
# Digits that belong to a name, a date or a pointer
NAMES_WITH_DIGITS = (
    r"\b\d{4}-\d\d-\d\d\b|\b(?:in|since) (?:19|20)\d\d\b"
    r"|\b(?:[Ss]ec(?:tion|\.)?|[Rr]un|[Pp]eriod|[Ee]ra|[Tt]able|[Ff]ig(?:ure|\.)?|[Ee]q\.?|[Pp]age|[Vv]ersion) ?\d+\b"
    r"|\b[Pp]hase ?\d+\b(?!\.\d| ?(?:m?rad|deg))"
    r"|\(g ?[-−] ?2\)/2\b|\bg ?[-−] ?2\b|\bT_?1/2\b|\b[A-Za-z]+_?\{\d/\d\}"                                             # g-2, T_1/2, tau_{1/2}
    r"|(?<![\w.+−-])[02] ?(?:ν|nu|v)(?:ββ|bb|betabeta)?(?!\w)"                                       # 0vbb, 2nubb
    rf"|(?<![\w.+−-])\d ?(?:theta|beta|phi|gamma)(?:_{_NO_HINT}\{{?[^\W_]+\}}?)?(?![A-Za-z])"                         # 2theta_13, 2 gamma
    r"|(?<![\w.])[A-Z][a-z]?-\d{1,3}m?\b(?!\.\d)|\b3 ?\+ ?[123]\b(?= (?:sterile|neutrino|flavou?r|model|scheme))"    # Xe-136, 3+1
    r"|\bat \d+(?:\.\d+)? ?TeV\b|\b\d+(?:\.\d+)? ?TeV(?= (?:data|collisions|run)\b)"                   # at 13 TeV
    r"|(?<![\w.+−-])\d[- ](?:lepton|muon|electron|photon|neutrino|pion|kaon|jet|prong|track|body|flavou?r)s?\b"
    r"|(?<![\w.+−-])(?<![=:] )\^?\{?\d{1,3}m?\}?(?!Hz|Pa)(?:[A-Z][a-z]|[HBCNOFPSK])(?![A-Za-z])"     # 76Ge, ^{136}Xe, 14C
    r"|(?<![\w.+−-])\d+(?:\.\d+)? ?[MGT]eV (?:Higgs|scalar|boson|resonance)\b")                      # 125 GeV Higgs

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_POWERS = {"hundred": 100, "thousand": 1000, "million": 10 ** 6}
_AMOUNT = {**{w: i for i, w in enumerate(_ONES)}, **{w: 10 * i for i, w in enumerate(_TENS, 2)}}
_NUMBER_WORD = "(?:" + "|".join(sorted((*_AMOUNT, *_POWERS, "half"), key=len, reverse=True)) + ")"
_SPELLED = rf"(?<![^\W\d_])(?:(?:minus|plus)[ -])?{_NUMBER_WORD}(?:[ -](?:point[ -])?{_NUMBER_WORD})*(?![^\W\d_])"
_DIGITS = r"(?:(?<![\w)])[+−-] ?)?(?:0x[0-9a-fA-F]+|(?:\d+(?:[.,]\d+)?|\.\d+)(?:[eE][+−-]?\d+|(?: ?[×x] ?10)?\^\{?[+−-]?\d+\}?|/\d+)?)"
_CHINESE = "[零〇一二两兩三四五六七八九十百千]+(?:[点點][零〇一二三四五六七八九]+)?"
_UNIT = r"(?:[munpfkgt]?ev|%|‰|per ?cent|[munpfµμ]?s|[mckuµμ]?m|[mµμ]?rad|deg(?:rees?)?|°|[kmgt]?hz|[gt]v|sigma)(?![^\W\d_])"
_TOKEN = re.compile(
    r"(?P<sure>(?:隐藏|隱藏|盲化|秘密)[^\W\d_]{0,4}?(?:偏移量?|种子|種子))"
    rf"|(?P<other>{NAMES_WITH_DIGITS}|arXiv:[\w./-]+|\[\d+(?: ?[,–-] ?\d+)*\]"                                          # a citation
    rf"|(?<![^\W_])(?:[A-Za-z]|theta|delta|alpha|beta|gamma|phi|tau|sigma)_{_NO_HINT}\{{?[^\W_]+\}}?"                          # theta_13
    r"|(?<![^\W\d_])(?!(?:offset|shift|value|seed|salt)s?\d)[A-Za-z]{1,12}(?:\d{1,6}[A-Za-z]{1,12}|\(\d+[A-Za-z]*\)|\d{1,6}(?![\d.]))\d?)"  # sin2beta, X(3872)
    rf"|(?P<number>{_DIGITS}|(?i:{_SPELLED})|{_CHINESE})"
    r"|(?P<word>i\.e\.|(?:approx|ca)\.|[A-Za-zÀ-ɏͰ-Ͽ]+)"
    r"|(?P<sign>->|=>|:=|等于|等於|[^\w\s])|(?P<letter>[^\W_])")
_UNIT_AFTER = re.compile(rf"[ _-]?(?:an? )?(?P<unit>{_UNIT})", re.I)

_BLINDING = {"blind", "blinding", "blinded", "hidden", "secret"}
_QUANTITY = {"offset", "offsets", "shift", "shifts", "seed", "seeds", "value", "values"}
_SALT = {"salt", "salted"}
_SALT_AMOUNT = {"event", "events", "fraction", "number", "count", "rate"}
_SURE_LINK = {"=", ":=", ":", "->", "=>", "→", "~", "≈", "≃", "±", "等于", "等於", "namely", "i.e.", "value", "equals", "equal"}
_LINK = _SURE_LINK | {"is", "was", "are", "were", "of", "been", "be", "as", "为", "為", "是"}
_NOT_THE_OFFSET = {"applied", "up", "added", "compared", "relative", "close", "restricted", "limited", "sensitive"}  # '... to 5 GeV'
_VERB_TO = {"set", "amounts", "amounted", "equal", "corresponds", "fixed", "chosen"}  # 'set to 3', not 'applied to 3'
_FILLER = {"about", "approximately", "approx.", "ca.", "around", "roughly", "nearly", "exactly", "the", "a", "an", "to", "set",
           "chosen", "fixed", "equal", "(", "[", ",", "量"}
_OWN_NUMBER = {"error", "errors", "uncertainty", "resolution", "width", "range", "window", "luminosity", "efficiency", "toys"}
_GOES_ON = {"and", "or", "in", "on", "for", "with", "which", "but", "at", "from", "per", "times", "to", "is", "was", "added"}
_HINT = re.compile(r"blind|hidden|hide|secret|salt|隐藏|隱藏|盲化|秘密", re.I)
_BLOCK_HINT = re.compile(_HINT.pattern + r"|offset|shift|seed|value", re.I)
_BREAK = {",", "with", "and", "but", "from"}

# The numbers that are no hidden value although a detector takes them for one: name -> (pattern, words anywhere in the text that
# switch it off, because with them the same form can give the hidden quantity). _FREE: not after '=' or ':', nor directly after 'seed'.
_FREE = r"(?<![\d.,+−-])(?<![=:])(?<![=:] )(?<!seed )(?<!seed is )(?<!seed was )(?<!seed of )"
_PLAIN = r"\d{1,6}(?:\.\d{1,6})?"
_MONTH = "(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]{0,6}"
_PARTICLES = "(?:electron|positron|muon|photon|proton|neutron|pion|kaon|jet|track|ion|particle|gamma|alpha)s"
EXEMPTIONS = {
    "one of several": (rf"{_FREE}\d{{1,2}} of \d{{1,3}}\b", r"salt|fake|inject|seed|\bvalue"),             # 'is 1 of 2 methods'
    "number of kinds": (rf"{_FREE}\d{{1,2}} (?:kinds|types|classes)\b", ""),                       # 'salt events of 2 kinds'
    "pointer": (r"(?<=offset )\d{1,2} of the (?:note|document|list)\b", ""),                       # 'offset 2 of the note'
    "luminosity": (rf"\b(?:applied to|with|in|on|for) {_PLAIN} ?[fpna]b ?\^?\{{?[-−]1\}}?", ""),     # 'applied to 1.5 fb^-1 of data'
    "run energy": (r"\bof (?:0\.9|1\.8|1\.96|2\.76|5\.02|7|8|13|13\.6|14) ?TeV (?:data|collisions)\b", ""),  # 'offset of 13 TeV data'
    "particle energy": (rf"\bapplied to {_PLAIN} ?[MGT]eV {_PARTICLES}\b", ""),                    # 'applied to 5 GeV electrons'
    "particle count": (r"(?<![\w.,+−-])(?<!=)(?<!= )[2-9]-(?:lepton|jet|prong|body|track|photon) (?=[a-z])", ""),  # 'offset: 4-lepton mass'
    "confidence level": (rf"{_FREE}(?<! is )(?<! was )(?:68(?:\.3|\.27)?|90|95(?:\.4|\.45)?|99(?:\.7|\.73)?) ?% (?:CL\b|C\.L\.|confidence|credib)", ""),
    "month": (rf"{_FREE}\b{_MONTH} (?:19|20)\d\d\b", ""),                                          # 'fixed in March 2026'
    "month in digits": (rf"{_FREE}\b(?:19|20)\d\d-(?:0[1-9]|1[0-2])\b(?!-)", "seed"),              # 'note 2026-03'
    "double beta decay": (r"(?<![\w.+−-])[02]nbb\b", ""),
    "width of a distribution": (rf"\b(?:with|from) an? (?:[a-z]{{1,20}} )?(?:width|range|spread) of {_PLAIN}", r"\bvalues?\b"),  # the prior
    "p-value": (r"(?<![A-Za-z])p[ _-]values? (?:(?:of|is|=|above|below) )?0?\.0{0,6}[15]\b",         # a round threshold: 0.05, 0.01
                r"(?<![a-z])(?:blind(?:ed|ing)?|hidden|secret)[ _-](?:[a-z]{1,20}[ _-])?p[ _-]value"),
    "length of a seed": (r"(?<![\d.,])(?:8|16|32|64|128|256|512|1024)[- ]bits?\b", ""),            # 'a 128-bit number'
}
_EXEMPT = re.compile("|".join(f"(?:{pattern})" for pattern, _ in EXEMPTIONS.values()))
_EXEMPT_UNLESS = [(re.compile(pattern), re.compile(words, re.I) if words else None) for pattern, words in EXEMPTIONS.values()]

# The patterns of contracts 3.39.0 as first written: PATTERN for any text ('_' read as a blank), BLOCK_PATTERN in the blinding block.
_NAME = (r"(?:(?<![A-Za-z])(?:blind(?:ing|ed)?|hidden|secret)[ -](?:[A-Za-z0-9]+[ -]){0,2}?(?:offset|shift|seed|value)s?(?![A-Za-z])"
         r"|(?<![A-Za-z])salt(?:ed)? events?(?![A-Za-z]))")
_ANY = r"[+−-]? ?\.?\d"
_AS_VALUE = r"[+−-]? ?(?:\d+\.\d|\.\d|\d{1,30} ?(?:[munpfkMGT]?eV|%|per ?cent|[munpf]?s|[mcku]?m)(?![A-Za-z]))"
NAME_PATTERN = re.compile(_NAME, re.I)
PATTERN = re.compile(
    rf"{_NAME}(?: ?(?:(?:[=:~≈±]|of|by|is|was|are|were|equals?|about|approximately|around) ?){{1,4}}{_ANY}"
    rf"| ?[(,]? ?{_AS_VALUE}| {_ANY}\d{{0,30}}(?=$|[.,;)])"
    rf"|[^.;\d]{{0,60}}(?:=| is| was| equals) ?{_ANY}|[^.;\d]{{0,60}} (?:of|by|to) (?:about )?{_AS_VALUE})"
    r"|\d (?:(?:injected|fake|hidden|added|synthetic) )?salt(?:ed)? events?\b", re.I)
BLOCK_PATTERN = re.compile(r"(?:offset|shift|value|seed|salt)s?(?:\s*(?:=|:|\bis\b|\bof\b)\s*|\s+)[+−-]?\.?\d"
                           r"|\d\s+(?:salt|fake|injected)\s+(?:signal\s+)?events?\b", re.I)
MAX_GAP = 14


class _Token:
    __slots__ = ("kind", "text", "end", "unit", "exact")

    def __init__(self, match, text):
        self.kind, raw = match.lastgroup, match.group()
        self.text, self.end = raw.lower(), match.end()
        after = _UNIT_AFTER.match(text, self.end) if self.kind == "number" else None
        self.unit = after["unit"].lower() if after else ""
        if after:
            self.end = after.end()
        self.exact = bool(self.unit or re.search(r"^[+−-]\d|\d[.,/]\d|[.^]|0x|\de|point", self.text))  # not a mere count


_AMOUNT_IN_TEXT = re.compile(rf"{_DIGITS}|(?i:{_SPELLED})|{_CHINESE}")
_PLAIN_FORM = str.maketrans({"^": None, "{": None, "}": None, " ": None, "−": "-", ",": "."})
_UNIT_OF_AMOUNT = re.compile(rf"[\s_-]*(?:an? )?(?P<unit>{_UNIT})", re.I)


def _one_form(text: str) -> str:
    """White space collapsed, a key such as hiddenOffset cut into its words (arXiv stays one)."""
    return re.sub(r"(?<=[a-z])(?<!\bar)(?=[A-Z][a-z])", " ", re.sub(r"\s+", " ", text))


def _tokens(text: str) -> list[_Token]:
    """Tokens without the hyphens inside compounds; a unit belongs to its number."""
    out, position = [], 0
    while match := _TOKEN.search(text, position):
        hyphen = match.group() == "-" and text[match.start() - 1:match.start()].isalpha() and text[match.end():match.end() + 1].isalpha()
        token = _Token(match, text)
        position = token.end
        if not hyphen:
            out.append(token)
    return out


def _names(tokens: list[_Token], in_block: bool = False):
    """(first, after, salt) of every name of a hidden value. In the blinding block 'offset' or 'seed' alone is one."""
    for i, token in enumerate(tokens):
        word = token.text
        if token.kind == "sure":
            yield i, i + 1, False
        elif token.kind != "word":
            continue
        elif word in _BLINDING:
            for j in range(i + 1, min(i + 4, len(tokens))):
                if tokens[j].kind not in ("word", "other", "number"):
                    break
                if tokens[j].text in _QUANTITY or (j == i + 1 and tokens[j].text == "phase"):
                    again = j + 1 < len(tokens) and tokens[j + 1].text in _QUANTITY  # 'hidden offset value'
                    yield i, j + 1 + again, False
                    break
        elif word in _SALT:
            amount = i + 1 < len(tokens) and tokens[i + 1].text in _SALT_AMOUNT
            if amount or in_block:
                yield i, i + 1 + amount, True
        elif word in _QUANTITY:
            hide = next((j for j in range(i + 2, min(i + 5, len(tokens))) if tokens[j].text in ("hide", "hides")), None)
            if hide and all(t.kind == "word" for t in tokens[i:hide]):  # 'the offset that we hide'
                yield i, hide + 1, False
            elif in_block and not (i and tokens[i - 1].text == "p"):  # a p-value is none
                yield i, i + 1, False


def _counts_something(tokens: list[_Token], i: int) -> bool:
    """The number at i is a count or an amount of something else: '1 of 2', '2 custodians', 'one option'."""
    number, after = tokens[i], tokens[i + 1] if i + 1 < len(tokens) else None
    if after is None or after.kind != "word":
        return False
    if _in_words(number) and after.text == "times":  # 'about ten times the error'
        return True
    if number.exact or after.text in _GOES_ON:
        return False
    return after.text == "of" or _in_words(number) or after.text.endswith("s")


def _value_after(tokens: list[_Token], first: int, start: int, in_block: bool) -> bool:
    name = {t.text for t in tokens[first:start]}
    linked = sure = needs_exact = broken = False
    far = not (in_block and len(name) == 1 and name <= {"value", "values", "seed", "seeds"})  # 'the value of alpha_s is 0.118'
    for i in range(start, min(start + MAX_GAP, len(tokens))):
        token, before = tokens[i], tokens[i - 1].text
        if token.kind == "number":
            if "phase" in name and not token.exact:  # 'blinding phase: 2' is a stage
                return False
            if name & {"seed", "seeds"} and not _in_words(token):
                sure = True
            if linked:
                if needs_exact and not token.exact:  # 'salt events follow the procedure of 2025'
                    return False
                return sure or not (_counts_something(tokens, i) or (token.text == "one" and not token.unit))
            if i > start + 1 or (i == start + 1 and before not in ("(", "[", ",")):
                return False
            ends = sure or in_block or i + 1 == len(tokens) or tokens[i + 1].text in (".", ",", ";", ")")
            return (token.exact or (ends and before not in ("[", ","))) and (sure or not _counts_something(tokens, i))
        if token.text in (".", ";", "。", ";") or (broken and token.text in _OWN_NUMBER):
            return False
        broken = broken or token.text in _BREAK
        if token.text in _LINK or token.text == "by" or (token.text == "to" and before not in _NOT_THE_OFFSET):
            if not linked:  # 'stored by 2 custodians', 'known to 2', 'follow the procedure of 2025'
                needs_exact = (token.text in ("of", "by") and i > start and before != "shifted") or (token.text == "to" and before not in _VERB_TO)
            linked, sure = True, sure or token.text in _SURE_LINK
        elif token.text not in _FILLER or token.text == "to":
            linked = sure = False
            if not far and token.text not in ("used", "number", "no"):
                return False
    return False


def _value_before(tokens: list[_Token], first: int, salt: bool) -> bool:
    i = first - 1
    if salt:
        while i >= 0 and first - i <= 3 and tokens[i].text in ("injected", "fake", "hidden", "added", "synthetic"):
            i -= 1
        return i >= 0 and tokens[i].kind == "number" and tokens[i].text not in ("zero", "one") and not tokens[i].unit
    return i >= 0 and tokens[i].kind == "number" and bool(tokens[i].unit)


def _shifted_and_hidden(tokens: list[_Token]) -> bool:
    """'by 3.4 MeV (hidden)'."""
    return any(t.kind == "number" and t.unit and i and tokens[i - 1].text == "by"
               and [u.text for u in tokens[i + 1:i + 3]] in (["(", "hidden"], ["(", "secret"]) for i, t in enumerate(tokens))


def _one_blank(text: str) -> str:
    return re.sub(r"[\s_]+", " ", text)


def without_exempt_numbers(text: str) -> str:
    """The text with '…' in place of each number that EXEMPTIONS names. Only single blanks match, so a line break exempts nothing."""
    if _EXEMPT.search(text):
        for pattern, unless in _EXEMPT_UNLESS:
            if not (unless and unless.search(text)):
                text = pattern.sub("…", text)
    return text


def names_hidden_value(text: str) -> bool:
    """The text names a hidden value: 'hidden offset', 'blindingSeed', 'salt events'."""
    if not _HINT.search(text):
        return False
    if NAME_PATTERN.search(_one_blank(text)):
        return True
    tokens = _tokens(_one_form(text))
    return any(tokens[after - 1].text != "phase" for _, after, _ in _names(tokens))


def gives_hidden_value(text: str, in_block: bool = False) -> bool:
    """The text gives a number that is tied to the name of a hidden value, for the patterns or for the rules."""
    text = without_exempt_numbers(text)
    if BLOCK_PATTERN.search(text) if in_block else PATTERN.search(_one_blank(text)):
        return True
    if not (_BLOCK_HINT if in_block else _HINT).search(text):
        return False
    tokens = _tokens(_one_form(text))
    return _shifted_and_hidden(tokens) or any(
        _value_after(tokens, first, after, in_block) or _value_before(tokens, first, salt)
        or any(t.kind == "number" and t.unit for t in tokens[first:after])  # 'a hidden 3.1 MeV offset'
        for first, after, salt in _names(tokens, in_block))


def _in_words(token: _Token) -> bool:
    return token.kind == "number" and not re.search(r"\d", token.text)


def gives_number_in_words(text: str) -> bool:
    """A number in words with a unit ('three MeV', not 'two s quarks' or 'five sigma'), or alone in the text."""
    tokens = _tokens(_one_form(text))
    return any(_in_words(t) and ((len(t.unit) > 1 and t.unit != "sigma") or t.unit == "%" or len(tokens) == 1) for t in tokens)


def _amount(words: str) -> str:
    """The digits of an English number: 'twenty-five' is 25, 'one point five' 1.5; empty when it is not simple."""
    if len(words) > 100:
        return ""
    whole, _, decimals = re.sub(r"^(?:minus|plus) ", "", words.replace("-", " ")).partition(" point ")
    total = part = 0
    for word in whole.split():
        if word in _AMOUNT:
            part += _AMOUNT[word]
        elif word == "hundred":
            part = max(part, 1) * 100
        elif word in _POWERS:
            total, part = total + max(part, 1) * _POWERS[word], 0
        else:
            return ""
    digits = [_AMOUNT.get(word, 10) for word in decimals.split()]
    if any(d > 9 for d in digits):
        return ""
    return str(total + part) + ("." + "".join(map(str, digits)) if digits else "")


def amounts(text: str) -> list[tuple[int, set[str], str]]:
    """(position, spellings, digits) of every number with a unit, a power of ten, hexadecimal or in words ('one' alone is left
    out). 'three MeV', '3 MeV' and '3.0 MeV' share a spelling; digits is the number of a number in words or with a power of
    ten, else empty."""
    out = []
    for match in _AMOUNT_IN_TEXT.finditer(text):
        number = match.group().lower()
        digits = _amount(re.sub(r"\s+", " ", number)) if not re.search(r"\d", number) and number.isascii() else ""
        power = "^" in number
        try:
            plain = f"{float(digits or re.sub(r' ?[×x] ?10', 'e', number).translate(_PLAIN_FORM)):.6g}"
        except ValueError:  # a fraction, a hexadecimal or a Chinese number, or 3^2
            plain = ""
        after = _UNIT_OF_AMOUNT.match(text, match.end())
        if after or power or "0x" in number or (number != "one" and not re.search(r"\d", number)):
            unit = re.sub("per ?cent", "%", after["unit"].lower()) if after else ""
            out.append((match.start(), {re.sub(r"[\s_+−-]+", "", form) + unit for form in (number, plain) if form},
                        plain if power else digits))
    return out
