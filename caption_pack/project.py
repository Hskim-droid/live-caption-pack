"""Shared local review logic for subtitles, meetings, CLI, MCP and the browser.

Receipts detect stale edits. They are content hashes, never a signature or a publication permit.
"""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from dataclasses import replace
import re
from .segments import SegmentEvent, check_text, guard
from .layout import LayoutConfig, warnings
from .subtitles import parse as parse_text, dump, label_ok, MAX_CUES
from .review import flags, glossary, relevant, hints
from .local_mt import Candidate

VERSION = 2
RULES = "text-check-4"
MAX_WIRE = 6 * 1024 * 1024
HEX = re.compile("[a-f0-9]{64}")


def wire_numbers(x):
    """Keep Python and JSON clients on the same integral time and probability representation."""
    if type(x) is int:
        guard(abs(x) <= 9_007_199_254_740_991, "integer outside the exact interchange range")
    if type(x) is float and x.is_integer():
        return wire_numbers(int(x))
    if type(x) is dict:
        return {k:wire_numbers(v) for k,v in x.items()}
    if type(x) in (tuple,list):
        return [wire_numbers(v) for v in x]
    return x


def encode(x):
    return json.dumps(wire_numbers(x), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def stamp(x):
    return hashlib.sha256(encode(x)).hexdigest()


def strict_json(body):
    def unique(pairs):
        guard(len(dict(pairs)) == len(pairs), "duplicate field")
        return dict(pairs)

    def non_finite(_):
        raise ValueError("nonfinite number")

    guard(type(body) in (bytes, str) and len(body) <= MAX_WIRE, "message too large")
    try:
        data = json.loads(body.decode("utf8") if isinstance(body,bytes) else body,
                          object_pairs_hook=unique, parse_constant=non_finite)
        guard(len(encode(data)) <= MAX_WIRE, "message too large")
        return data
    except (RecursionError, OverflowError, UnicodeError, json.JSONDecodeError):
        raise ValueError("invalid JSON") from None


def shape(obj, required, optional=()):
    guard(type(obj) is dict and set(required) <= obj.keys() <= set(required) | set(optional), "invalid fields")


def pair(src, dst):
    guard((src, dst) in (("ko","en"),("en","ko")), "unsupported language pair")


def engine_for(event, engine):
    if hasattr(engine, "select"):
        engine = engine.select(event.lang)
    guard(engine is not None and getattr(engine,"privacy",None) == "local", "local engine required")
    guard(isinstance(engine.profile,dict) and engine.profile.get("engine")==engine.name, "unknown local engine")
    return engine


def screen(text, dst):
    """A line break may replace one space. Preserve every other character and original time."""
    width=16 if dst=="ko" else 38
    if len(text)<=width or "\n" in text:
        return text
    picks=[]
    for i,c in enumerate(text):
        if c != " " or not 0<i<len(text)-1 or text[i-1].isspace() or text[i+1].isspace():
            continue
        a,b=text[:i],text[i+1:]
        if max(len(a),len(b))>width:
            continue
        penalty=(0 if a.endswith((",",".","?","!","。")) else 3)
        picks.append((abs(len(a)-len(b))+penalty,i))
    if not picks:
        return text
    cut=min(picks)[1]
    return text[:cut]+"\n"+text[cut+1:]


def local_draft(ev, dst, terms, engine):
    selected = engine_for(ev, engine)
    name = check_text(selected.name, 40)
    fingerprint = stamp(selected.profile)
    if hasattr(selected, "render_pair"):
        candidate = selected.render_pair(ev.text, ev.lang, dst, hints(ev.text,terms))
    else:
        guard((selected.src, selected.dst) == (ev.lang, dst), "check model pair")
        candidate = selected.render(ev.text)
    guard(isinstance(candidate, Candidate) and candidate.text.strip(), "no complete local translation")
    guard(fingerprint == stamp(selected.profile), "engine changed during generation")
    return {"kind":name,"profile":fingerprint,"flags":list(candidate.flags)},screen(candidate.text,dst)


def foreign(ev, dst, text):
    return replace(ev,text=text,lang=dst,words=(),tr={})


def issues(ev, text, dst, terms, engine, overlap, *, _prior_rules=False):
    if text is None:
        return ["missing"]
    cfg=LayoutConfig(16 if dst=="ko" else 38,2,15 if dst=="ko" else 21)
    out=list(flags(ev.text,text,terms,_prior_rules=_prior_rules))
    out.extend(warnings(foreign(ev,dst,text),cfg))
    if len(text.splitlines()) > cfg.max_lines:
        out.append("line_count")
    if any(len(line)>cfg.chars_per_line for line in text.splitlines()):
        out.append("line_width")
    if overlap:
        out.append("overlap")
    return list(dict.fromkeys(out+engine["flags"]))


def row(ev, label, dst, terms, overlap, target=None, engine=None, approval=None, *, _prior_rules=False):
    guard(ev.is_final and ev.text.strip() and not ev.tr, "final untranslated source required")
    guard((target is None)==(engine is None), "missing translation metadata")
    if label is not None:
        label_ok(label)
    if target is not None:
        check_text(target,multiline=True)
        shape(engine, ["kind","profile","flags"])
        check_text(engine["kind"],40)
        guard(isinstance(engine["profile"],str) and HEX.fullmatch(engine["profile"]), "engine fingerprint")
        guard(type(engine["flags"]) is list and len(engine["flags"])<=12 and all(
              isinstance(x,str) and re.fullmatch("[a-z_]{1,48}",x) for x in engine["flags"]), "engine flags")
    diff = issues(ev,target,dst,terms,engine,overlap,_prior_rules=_prior_rules)
    token = stamp([RULES,ev.to_dict(),label,dst,relevant(ev.text,terms)])
    check = stamp([token,engine,target,diff])
    guard(approval is None or (target is not None and approval==check), "stale review")
    return dict(event=ev.to_dict(),label=label,source=token,target=target,engine=engine,issues=diff,
                receipt=check,approval=approval,checked=approval is not None)


def manual():
    return dict(kind="manual", profile=stamp("editor"), flags=[])


def overlaps(events):
    previous, hits = None,set()
    for ev in events:
        if previous is not None:
            guard(ev.t0 >= last, "out of order")
            if round(ev.t0*1000)<round(previous.t1*1000):
                hits.update([previous.seg, ev.seg])
        if previous is None or previous.t1<ev.t1:
            previous=ev
        last=ev.t0
    return hits


class Project:
    """A value, not a shared edit buffer. Each edit returns a new validated project."""
    __slots__=("_data","stamp")

    @classmethod
    def _build(cls, events, labels, dst, terms, priors=None, *, _prior_rules=False):
        guard(0<len(events)==len(labels)<=MAX_CUES, "cue count")
        sid, src=events[0].session,events[0].lang
        pair(src,dst)
        terms=glossary(terms)
        guard(len({e.seg for e in events})==len(events)
              and all((e.lang,e.session)==(src,sid) for e in events), "mixed or duplicate cues")
        used=[v for v in labels if v is not None]
        guard(all(isinstance(v,str) for v in used) and len(set(used))==len(used),"invalid label")
        over=overlaps(events)
        rows=[]
        for ev,label in zip(events,labels,strict=True):
            old=(priors or {}).get(ev.seg)
            args=(ev,label,dst,terms,ev.seg in over)
            if old is None:
                out=row(*args)
            else:
                out=row(*args,old["target"],old["engine"],old["approval"],_prior_rules=_prior_rules)
            rows.append(out)
        obj=cls()
        obj._data=dict(version=VERSION,dst=dst,glossary=terms,rows=rows)
        guard(len(encode(obj._data))<=MAX_WIRE-65536,"split this project")
        obj.stamp=stamp(obj._data)
        return obj

    @classmethod
    def parse(cls, raw, src, dst, session="file", terms=None):
        pair(src,dst)
        events,labels=parse_text(raw,session,src)
        return cls._build(events,labels,dst,{} if terms is None else terms)

    @classmethod
    def load(cls, data):
        shape(data,["version","dst","glossary","rows","stamp"])
        guard(type(data["version"]) is int and data["version"]==VERSION,"project version")
        rows=data["rows"]
        guard(type(rows) is list and 0<len(rows)<=MAX_CUES,"cue count")
        events=[];labels=[];prior={}
        for r in rows:
            shape(r,["event","label","source","target","engine","issues","receipt","approval","checked"])
            ev=SegmentEvent.from_dict(r["event"])
            events.append(ev);labels.append(r["label"])
            prior[ev.seg]=deepcopy(r)
        args = (events, labels, data["dst"], data["glossary"])
        wire = encode(data)
        try:
            current = cls._build(*args, prior)
            guard(encode(current.json()) == wire, "project revision mismatch")
            return current
        except ValueError as first_error:
            # Accept a complete, reproducible old file only. Never mix rows
            # validated against different historical rule sets in a single file.
            for rules in ("v12", "v05", True):
                try:
                    legacy = cls._build(*args, prior, _prior_rules=rules)
                    guard(encode(legacy.json()) == wire, "project revision mismatch")
                    break
                except ValueError:
                    continue
            else:
                raise first_error from None
            fresh = cls._build(*args, {i: dict(r,approval=None) for i,r in prior.items()})
            checked = {}
            for updated in fresh.rows:
                i = updated["event"]["seg"]
                old = prior[i]
                if updated["receipt"] == old["receipt"]:
                    checked[i] = old
                else:
                    guard((set(updated["issues"]) ^ set(old["issues"])) <= {"boundary", "quantity_role", "status", "negation"},
                          "unexpected revision change")
                    checked[i] = updated
            return cls._build(*args, checked)

    def json(self):
        return dict(deepcopy(self._data),stamp=self.stamp)

    @property
    def rows(self):
        return deepcopy(self._data["rows"])

    @property
    def dst(self):
        return self._data["dst"]

    @property
    def src(self):
        return self._data["rows"][0]["event"]["lang"]

    @property
    def events(self):
        return [SegmentEvent.from_dict(r["event"]) for r in self._data["rows"]]

    @property
    def labels(self):
        return [r["label"] for r in self._data["rows"]]

    def locate(self,seg):
        guard(type(seg) is int, "segment number")
        for i,r in enumerate(self._data["rows"]):
            if r["event"]["seg"]==seg:
                return i
        raise ValueError("unknown segment")

    def _revise(self,events,changes,terms=None):
        before=self._data["glossary"]
        after=before if terms is None else glossary(terms)
        prior={}
        for ev,old in zip(events,self._data["rows"],strict=True):
            if ev.seg in changes:
                prior[ev.seg]=changes[ev.seg]
            elif relevant(ev.text,before)==relevant(ev.text,after):
                prior[ev.seg]=old
        return self._build(events,self.labels,self.dst,after,prior)

    def edit(self,seg,*,source=None,target=None):
        guard((source is None)!=(target is None),"edit one side")
        i=self.locate(seg);events=self.events;ev=events[i]
        if source is not None:
            check_text(source,multiline=True)
            if source==ev.text:
                return self
            events[i]=replace(ev,text=source,state="edited",rev=ev.rev+1,words=(),tr={})
            return self._revise(events,{seg:None})
        check_text(target,multiline=True)
        if target == self._data["rows"][i]["target"]:
            return self
        return self._revise(events,{seg:dict(target=target,engine=manual(),approval=None)})

    def terms(self,mapping):
        return self._revise(self.events,{},mapping)

    def translate(self,engine,seg=None,*,segments=None,overwrite=False):
        events=self.events
        guard(type(overwrite)is bool,"overwrite must be a boolean")
        if segments is not None:
            guard(seg is None and type(segments)is list and 1<=len(segments)<=8 and
                  all(type(x)is int for x in segments) and len(set(segments))==len(segments),
                  "choose one to eight unique segments")
            indexes=[self.locate(x)for x in segments]
            guard(overwrite or all(self._data["rows"][i]["target"]is None for i in indexes),
                  "an existing translation needs confirmation")
            selected=[events[i]for i in indexes]
        else:
            guard(not overwrite,"unexpected overwrite option")
            selected=[events[self.locate(seg)]] if seg is not None else [
                e for e,r in zip(events,self._data["rows"],strict=True) if r["target"] is None]
        guard(selected,"no missing translation")
        changes={}
        for ev in selected:
            profile,text=local_draft(ev,self.dst,self._data["glossary"],engine)
            changes[ev.seg]=dict(target=text,engine=profile,approval=None)
        return self._revise(events,changes)

    def check(self,seg,acknowledge=False):
        item=self._data["rows"][self.locate(seg)]
        guard(type(acknowledge) is bool and item["target"] is not None,"translation required")
        guard(not item["issues"] or acknowledge,"review warnings first")
        guard(not {"markup","invalid_source"}.intersection(item["issues"]),"correct markup before review")
        return self._revise(self.events,{seg:dict(item,approval=item["receipt"])})

    def export(self,fmt,mode):
        guard(mode in ("reviewed","draft","source"),"export mode")
        events=self.events
        if mode!="source":
            out=[]
            for ev,r in zip(events,self._data["rows"],strict=True):
                guard(r["target"] is not None,"translation missing")
                guard(mode=="draft" or r["checked"],"review incomplete")
                out.append(foreign(ev,self.dst,r["target"]))
            events=out
        text=dump(events,self.labels,fmt)
        again,labels=parse_text(text,events[0].session,events[0].lang)
        guard(len(events)==len(again) and all(a.text==b.text and round(a.t0*1000)==round(b.t0*1000)
              and round(a.t1*1000)==round(b.t1*1000) and (label is None or label==new)
              for a,b,label,new in zip(events,again,self.labels,labels,strict=True)), "cannot round trip")
        return text


def from_events(events,dst,terms=None):
    ids = [None]*len(events) if any(e.seg == 0 for e in events) else [str(e.seg) for e in events]
    return Project._build(events,ids,dst,{} if terms is None else terms)


def transform(data, engine=None):
    """Process a single action. Input files never come from a path supplied by a client."""
    guard(isinstance(data,dict) and isinstance(data.get("op"),str),"operation required")
    op=data["op"]
    if op=="parse":
        shape(data,["op","text","src","dst"],["terms"])
        p=Project.parse(data["text"],data["src"],data["dst"],terms=data.get("terms",{}))
    elif op=="open":
        shape(data,["op","project"])
        p=Project.load(data["project"])
        if p.stamp != data["project"]["stamp"]:
            return {"project":p.json(),"updated_checks":True}
    else:
        operations={"edit":(["seg"],["source","target"]),"terms":(["terms"],[]),
                    "translate":([],["seg","segments","overwrite"]),"review":(["seg"],["acknowledge"]),"export":(["fmt","mode"],[])}
        guard(op in operations,"unsupported operation")
        required,optional=operations[op]
        shape(data,["op","project","expect",*required],optional)
        p=Project.load(data["project"])
        guard(data["expect"]==p.stamp,"project changed")
        if op=="edit":
            p=p.edit(data["seg"],source=data.get("source"),target=data.get("target"))
        elif op=="terms":
            p=p.terms(data["terms"])
        elif op=="translate":
            guard(all(k not in data or data[k]is not None for k in ("segments","seg")),"invalid segment selection")
            p=p.translate(engine,data.get("seg"),segments=data.get("segments"),overwrite=data.get("overwrite",False))
        elif op=="review":
            p=p.check(data["seg"],data.get("acknowledge",False))
        else:
            return dict(stamp=p.stamp,mode=data["mode"],fmt=data["fmt"],text=p.export(data["fmt"],data["mode"]))
    return {"project":p.json()}
