"""Local, explainable subtitle checks. A missing warning is never an approval."""
from __future__ import annotations

from collections import Counter
import re
import unicodedata as u

from .segments import check_text, guard
from .bounds import warnings as bound_warnings
from .quantities import warnings as quantity_warnings

NUM = re.compile(r"[+\-−]?[0-9]+(?:[.:,/][0-9]+)*")
PLACE = re.compile(r"\{\{[^{}\n]{1,80}\}\}|\$\{[^{}\n]{1,80}\}|\{[^{}\n]{1,80}\}|%(?:\d+\$)?[sdfi]|https?://[^\s<>{}]+")
LATIN = re.compile(r"(?<![A-Za-z0-9_])[A-Z][A-Za-z0-9_-]{1,63}(?![A-Za-z0-9_])")
SAFE_FIRST = set("""Add Allow Arrange Ask Attend Audience Begin Bring Call Choose Click Continue Copy Create Cut
Dear Disable Display Double Drag Drop Edit Enter Everyone Export File First Follow Friday Give Go Guests Help Hold
Import Install Invite January February March April May June July August September October November December
Join Leave Let Limit Load Look Make Monday Move Next Now Open Participants Paste Pick Play Present Press Put
Raise Read Record Remember Render Repeat Run Saturday Search Session Share Slide Speak Speakers Stop Sunday
Tap Thank Thanks Thursday Toggle Try Tuesday Type Understand Upload Use Users Verify View Visitors Watch Wednesday
Welcome A An About After Also Always And Apply Are As At Before But Can Change Check Click Close Compare
Copy Create Do Does Download Each Edit Enable Enter Export First For From Go Hello Here Hi How I If In It It's
Keep Leave Make Never Next No Not Now On Only Open Our Please Press Read Remove Remember Save See Select Send Set
Show Start Stop Take Test That The Then There These They This Those To Today Tomorrow Turn Until Update Use Wait
We What When Where Which Will With Without Write You Your""".split())
UNITS = {
    "%": r"%|\bpercent\b|퍼센트",
    "USD": r"(?<![A-Za-z])USD(?![A-Za-z])|\$|달러|(?<![A-Za-z])dollars?\b",
    "EUR": r"(?<![A-Za-z])EUR(?![A-Za-z])|€|유로|(?<![A-Za-z])euros?\b",
    "KRW": r"(?<![A-Za-z])KRW(?![A-Za-z])|₩|(?<=\d)\s*원|(?<=\d)\s*won\b",
    "s": r"(?<=\d)\s*(?:초|s\b|secs?\b|seconds?\b)",
    "min": r"(?<=\d)\s*(?:분|mins?\b|minutes?\b)",
    "h": r"(?<=\d)\s*(?:시간|hrs?\b|h\b|hours?\b)",
    "ms": r"(?<=\d)\s*(?:밀리초|ms\b|milliseconds?\b)",
    "kg": r"(?<=\d)\s*(?:킬로그램|kg\b|kilograms?\b)",
    "g": r"(?<=\d)\s*(?:그램|g\b|grams?\b)",
    "GB": r"(?<=\d)\s*(?:기가바이트|GB\b)",
    "GiB": r"(?<=\d)\s*GiB\b",
    "V": r"(?<=\d)\s*(?:볼트|V\b|volts?\b)",
    "W": r"(?<=\d)\s*(?:와트|W\b|watts?\b)",
    "°C": r"°C|섭씨",
    "°F": r"°F|화씨",
}
BOUNDARIES = {
    "lt": r"미만|보다\s*작|(?<![a-z])(?:below|under|less than|fewer than)\b|<(?![=])",
    "le": r"이하|최대|\b(?:at most|up to|no more than|or less|or fewer)\b|≤|<=",
    "gt": r"초과|보다\s*크|\b(?:above|over|more than|greater than)\b|>(?![=])",
    "ge": r"이상|최소|\b(?:at least|no less than|or more|or greater)\b|≥|>=",
}
NEG = re.compile(r"\b(?:no|not|never|without|none|cannot|unless|neither|nor|except|avoid)\b|n['’]t\b|없|않|아니|아닙|(?<![가-힣])안\s|못\s|금지|마세요|마십시오|제외|말고", re.I)
IF = re.compile(r"\b(?:if|when|unless|only if|provided|otherwise|once)\b|(?!(?:화|장|측|전|반|바탕|표|정|국|수|지|방|곡)면)[가-힣](?:면|다면|으면|일 때)(?:\s|,|$|만)|경우|조건|한해", re.I)
REL = re.compile(r"\b(?:before|after|earlier|later|instead of|respectively)\b|[가-힣]\s(?:전|후|뒤|앞)(?:[에로]|까지| |$)|이후|이전|세전|세후|순서|각각",re.I)


def normalized(text):
    return u.normalize("NFKC", text).replace("−", "-")


def glossary(mapping):
    guard(type(mapping) is dict and len(mapping) <= 100, "invalid terminology")
    seen = set()
    for key, value in mapping.items():
        for s in (key, value):
            check_text(s, 96)
            guard(s == s.strip() and "<|" not in s and "|>" not in s, "invalid term")
        k = normalized(key).casefold()
        guard(k not in seen, "ambiguous term")
        seen.add(k)
    return dict(sorted(mapping.items()))


def contains(text, value, fold=False):
    if fold:
        text, value = text.casefold(), value.casefold()
    left = r"(?<![A-Za-z0-9_])" if value[0].isascii() and value[0].isalnum() else ""
    right = r"(?![A-Za-z0-9_])" if value[-1].isascii() and value[-1].isalnum() else ""
    return bool(re.search(left + re.escape(value) + right, text))


def relevant(source, glossary_dict):
    return {k: v for k, v in glossary_dict.items() if contains(source, k, fold=True)}


def names(text):
    return list(dict.fromkeys(s for s in LATIN.findall(text)
                               if s not in SAFE_FIRST and s not in ("USD", "EUR", "KRW", "GB", "GiB")))


def hints(source, terms):
    """Explicit glossary entries first. The hints contain no expected translation of a full cue."""
    chosen = {}
    for word, target in relevant(source, terms).items():
        # Preserve actual spelling for the model's exact-substring prompt helper.
        m = re.search(re.escape(word), source, re.I)
        if m:
            chosen[m[0]] = target
    for value in names(source) + NUM.findall(source):
        if len(chosen) < 12 and not any(value in s for s in chosen):
            chosen[value] = value
    return chosen


def matches(patterns, text):
    return {k: len(m) for k, p in patterns.items() if (m := re.findall(p, text, re.I))}


CODE = re.compile(r"(?<![A-Za-z0-9])(?:[A-Za-z]+[-_]?\d+[A-Za-z0-9_-]*|\d+[A-Za-z]{1,3})(?![A-Za-z0-9])")
SCALE = re.compile(r"([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)\s*(천|만|억|조)?\s*원")
WON_EN = re.compile(r"(?:(?:KRW|₩)\s*([0-9][0-9,.]*)|([0-9][0-9,.]*)\s*(?:KRW|won)\b)",re.I)
SCOPE = re.compile(r"\bonly\b|(?<![0-9미지])만(?:\s|을|이|$)|오직|한해서|제한하여",re.I)


def ids(value):
    return Counter(match for match in CODE.findall(value) if not re.fullmatch(
            r"\d+(?:ms|kg|s|min|Hz|kHz|GB|MB|GiB|dB|fps|cm|km|V|W|g|px)",match,re.I))


def currency(value):
    from decimal import Decimal
    amounts = []
    for num, factor in SCALE.findall(value):
        amounts.append(Decimal(num.replace(",", ""))*{"" : 1,"천":1000,"만":10_000,"억":100_000_000,"조":10**12}[factor])
    for a,b in WON_EN.findall(value):
        x=(a or b).rstrip(".,")
        if re.fullmatch(r"\d+(?:,\d{3})*(?:\.\d+)?",x):
            amounts.append(Decimal(x.replace(",","")))
    return amounts


def flags(source, target, terms, *, _prior_rules=False):
    check_text(source, multiline=True)
    check_text(target, multiline=True)
    terms = relevant(source, glossary(terms))
    a, b = normalized(source).replace("\n"," "), normalized(target).replace("\n"," ")
    text = target.replace("\n", " ")
    result = []
    if a.casefold().strip() == b.casefold().strip():
        result.append("same_text")
    if NUM.findall(a) != NUM.findall(b):
        result.append("number")
    if matches(UNITS, a) != matches(UNITS, b):
        result.append("unit")
    def relation(value):
        value = re.sub(r"(?:넘지\s*않|초과하지\s*않)", "이하",value)
        if not _prior_rules or _prior_rules=="v12":
            value = re.sub(r"(?:보다\s*)?작거나\s*같(?!지)|(?:과|와)\s*같거나\s*작(?!지)", "이하",value)
            value = re.sub(r"(?:보다\s*)?크거나\s*같(?!지)|(?:과|와)\s*같거나\s*크(?!지)", "이상",value)
            value = re.sub(r"\bnot\s+exceed(?:ing)?\b","at most",value,flags=re.I)
            value = re.sub(r"\bexceed(?:ed|s|ing)?\b","more than",value,flags=re.I)
        return matches(BOUNDARIES, re.sub(r"\bno more than\b","at most", re.sub(r"\bno less than\b","at least",value,flags=re.I), flags=re.I))
    if (((NUM.search(a) or NUM.search(b)) and relation(a) != relation(b))
            or (_prior_rules is not True and bound_warnings(source, target))):
        result.append("boundary")
    if not _prior_rules or _prior_rules=="v12":
        result.extend(quantity_warnings(a,b))
    if ids(a) != ids(b):
        result.append("identifier")
    if currency(a)!=currency(b):
        result.append("amount")
    if bool(SCOPE.search(a))!=bool(SCOPE.search(b)):
        result.append("scope")
    for en,ko in ((a,b),(b,a)):
        if (re.search(r"\bexport(?:s|ing|ed)?\b",en,re.I) and "전송" in ko and "내보" not in ko
            or re.search(r"\bcaptions?\b",en,re.I) and "해설" in ko and "자막" not in ko
            or re.search(r"\bburn\b.*\bcaptions?\b",en,re.I) and "적지" in ko):
            result.append("domain")
            break
    if Counter(PLACE.findall(source)) != Counter(PLACE.findall(target)):
        result.append("placeholder")
    if any(not contains(text, word, fold=True) for word in terms.values()):
        result.append("term")
    if any(not contains(text, n) and not any(n in word for word in terms) for n in names(source)):
        result.append("name")
    def clauses(s):
        return re.sub(r"\bno (?:less|more) than\b", "", s, flags=re.I)
    def negations(value):
        value=clauses(value)
        if not _prior_rules:
            # Count one auxiliary after -지. Do not treat 잘못하다 as negated.
            value=re.sub(r"(?<=[가-힣])지\s*못(?=[하했해한할함합])","지 않",value)
        return len(NEG.findall(value))
    if negations(a) != negations(b):
        result.append("negation")
    if bool(IF.search(a))!=bool(IF.search(b)):
        result.append("condition")
    if len(REL.findall(a))!=len(REL.findall(b)):
        result.append("order")
    if any(s in target for s in ("<|", "|>", "<unk>", "-->")):
        result.append("markup")
    if "-->" in source:
        result.append("invalid_source")
    return tuple(result)
