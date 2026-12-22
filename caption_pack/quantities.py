"""Conservative bilingual review hints. Missing hints never certify equivalence."""
from collections import Counter,defaultdict
import re

# Bound both ends so that an index in a decimal, date or version cannot masquerade
# as a whole page/step count. Do not expand a range or guess spelled-out values.
NUM=r"(?<![\d.,/])(?P<num>(?:[0-9]{1,3}(?:,[0-9]{3}){1,4}|[0-9]{1,15}))(?![0-9]|[.,/][0-9])"
KO=re.compile(r"(?P<index>제\s*)?"+NUM+r"\s*(?P<ordinal>번째\s*)?(?P<unit>페이지|쪽|단계)")
EN_UNIT=r"(?P<unit>page|step|phase)"
EN_INDEX=re.compile(r"\b"+EN_UNIT+r"\s*#?\s*"+NUM+r"(?!\w)",re.I|re.ASCII)
EN_ORDINAL=re.compile(r"(?<!\w)"+NUM+r"(?:st|nd|rd|th)\s+"+EN_UNIT+r"\b",re.I|re.ASCII)
EN_COUNT=re.compile(r"(?<!\w)"+NUM+r"(?:\s+|[-‑])"+EN_UNIT+r"s?\b",re.I|re.ASCII)
LOCATOR=re.compile(r"\s*(?:에서|에(?:는|서|도|만)?(?:\s|$)|부터|까지|으로\s*(?:가|이동)|(?:을|를)?\s*(?:참조|참고|읽|펼|확인|보세요|이동))")
ZERO=re.compile(r"\b(?:(?:not|never)\s+(?:yet\s+)?(?:been\s+)?(?:merged|approved|completed|confirmed)|(?:pending|awaiting)\s+approval)\b",re.I|re.ASCII)
NEG_KO=re.compile(r"보류|미병합|미확정|미승인|미제출")
POS_EN=re.compile(r"\b(?:approved|merged|confirmed|completed|submitted|rejected|denied|cancelled|canceled|declined)\b",re.I|re.ASCII)
# Explicitly negated English action verbs should not trigger a positive-status hint.
NEG_EN=re.compile(r"\b(?:unmerged|unconfirmed|unapproved|pending|on hold|deferred|blocked|not|never|n't|no|cannot|without|awaiting)\b|n['’]t\b",re.I|re.ASCII)


def key(m):
    unit=m["unit"].lower()
    return ("page" if unit in {"쪽","페이지","page"} else "step",m["num"].replace(",",""))


def mismatch(ko,en):
    koreans=defaultdict(Counter)
    english=defaultdict(Counter)
    for m in KO.finditer(ko):
        tail=ko[m.end():m.end()+25]
        if m["index"] or m["ordinal"] or LOCATOR.match(tail):
            kind="index"
        elif re.search(r"(?:총|모두|전체)\s*$",ko[max(0,m.start()-10):m.start()]) or re.match(r"\s*(?:분량|짜리)",tail):
            kind="count"
        else:
            # Bare '5쪽' can mean page 5 or five pages. Ask if the English
            # wording selects a particular page without a location marker.
            kind="ambiguous"
        koreans[key(m)][kind]+=1
    for pat,role in ((EN_INDEX,"index"),(EN_ORDINAL,"index"),(EN_COUNT,"count")):
        for m in pat.finditer(en):
            english[key(m)][role]+=1
    for k in koreans.keys() & english.keys():
        a,b=koreans[k],english[k]
        if (b["index"]>a["index"] and (a["count"] or a["ambiguous"])) or (
                a["index"]>b["index"] and b["count"]):
            return True
    return False


def warnings(left,right):
    out=[]
    if mismatch(left,right) or mismatch(right,left):
        out.append('quantity_role')
    for ko,en in ((left,right),(right,left)):
        if NEG_KO.search(ko) and POS_EN.search(en) and not ZERO.search(en) and not NEG_EN.search(en):
            out.append("status")
            break
    return out
