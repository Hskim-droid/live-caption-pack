"""Private, strict comparison of two v07 aggregate metric receipts."""
from __future__ import annotations

import re
from .project import strict_json
from .segments import guard

CODE=re.compile(r"OB2-[A-Z2-7]{10}$")
RID=re.compile(r"m-[a-f0-9]{24}$")
FIELDS={"schema","edition","record_id","kind","elapsed_seconds","timing","timer_resumes",
        "reviewed_segments","independently_found_omissions","independently_found_reversals_or_number_errors",
        "edited_segments","outcome","helpfulness","assistance","work_reopened","comparison"}
COUNT=("reviewed_segments","independently_found_omissions","independently_found_reversals_or_number_errors","edited_segments")

def _bad(message="invalid v07 metrics pair"):
    raise ValueError(message)

def valid(row):
    guard(type(row) is dict and set(row)==FIELDS, "invalid v07 metrics pair")
    guard(row["schema"]=="openbox2-anonymous-metrics-v3" and row["edition"]=="v07", "invalid v07 metrics pair")
    guard(isinstance(row["record_id"],str) and RID.fullmatch(row["record_id"]), "invalid v07 metrics pair")
    guard(row["kind"] in ("actual","synthetic","unknown"), "invalid v07 metrics pair")
    guard(row["timing"] in ("manual","timer","unreliable","unknown"), "invalid v07 metrics pair")
    guard(type(row["timer_resumes"]) is int and 0<=row["timer_resumes"]<=999999, "invalid v07 metrics pair")
    for k in COUNT:
        guard(row[k] is None or (type(row[k]) is int and 0<=row[k]<=999999), "invalid v07 metrics pair")
    elapsed=row["elapsed_seconds"]
    guard(elapsed is None or (type(elapsed) in (int,float) and 0<elapsed<=86400 and elapsed==elapsed), "invalid v07 metrics pair")
    guard((elapsed is None)==(row["timing"] in ("unreliable","unknown")), "invalid v07 metrics pair")
    reviewed=row["reviewed_segments"]
    guard(not (reviewed is None and any(row[k] is not None for k in COUNT[1:])), "invalid v07 metrics pair")
    guard(not (type(reviewed) is int and any(row[k] is not None and (reviewed==0 or row[k]>reviewed) for k in COUNT[1:])), "invalid v07 metrics pair")
    guard(row["outcome"]!="completed" or (type(reviewed) is int and reviewed>0), "invalid v07 metrics pair")
    guard(row["outcome"] in ("completed","paused","stopped"), "invalid v07 metrics pair")
    guard(row["helpfulness"] in ("unknown","yes","no") and row["assistance"] in ("unknown","none","person"), "invalid v07 metrics pair")
    guard(row["work_reopened"] in ("unknown","yes","no"), "invalid v07 metrics pair")
    c=row["comparison"]
    guard(type(c) is dict and set(c)=={"stage","code"}, "invalid v07 metrics pair")
    guard(c["stage"] in ("first","reuse_different_input","unlinked"), "invalid v07 metrics pair")
    guard((c["stage"]=="unlinked")==(c["code"] is None), "invalid v07 metrics pair")
    guard(c["code"] is None or (isinstance(c["code"],str) and CODE.fullmatch(c["code"])), "invalid v07 metrics pair")
    return row

def _value(first,reuse,key):
    a,b=first[key],reuse[key]
    return {"first":a,"reuse":b,"difference_reuse_minus_first":None if a is None or b is None else b-a,
            "comparable":a is not None and b is not None}

def compare(first,reuse):
    valid(first);valid(reuse)
    guard(first["record_id"]!=reuse["record_id"], "duplicate metric record")
    guard(first["comparison"]["stage"]=="first" and reuse["comparison"]["stage"]=="reuse_different_input", "require one first-use and one different-input reuse record")
    guard(first["comparison"]["code"]==reuse["comparison"]["code"], "comparison codes do not match")
    guard(first["kind"]==reuse["kind"], "mixed sample kinds cannot be compared")
    return {"schema":"openbox2-metrics-comparison-v1","pairing":"declared different input; identity is not verified",
            "kind":first["kind"],"comparison_code":first["comparison"]["code"],
            "records":{"first":first["record_id"],"reuse":reuse["record_id"]},
            "values":{"elapsed_seconds":_value(first,reuse,"elapsed_seconds"),
                      "reviewed_segments":_value(first,reuse,"reviewed_segments"),
                      "independently_found_omissions":_value(first,reuse,"independently_found_omissions"),
                      "independently_found_reversals_or_number_errors":_value(first,reuse,"independently_found_reversals_or_number_errors"),
                      "edited_segments":_value(first,reuse,"edited_segments")},
            "context":{"first_work_reopened":first["work_reopened"],"reuse_work_reopened":reuse["work_reopened"],
                       "first_timer_resumes":first["timer_resumes"],"reuse_timer_resumes":reuse["timer_resumes"]},
            "limits":["Different input is a human declaration, not verified file identity.","Different length and timing do not show a causal time-saving effect.","No customer count, accuracy, or unique-user claim is made."]}

def compare_bytes(first,reuse):
    return compare(strict_json(first),strict_json(reuse))
