"""Openbox 2 offline subtitle tools."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import tempfile

from .runtime import options, running
from .project import Project, MAX_WIRE, encode, strict_json, transform
from .segments import guard
from .metrics_compare import compare_bytes


def read(path, cap=MAX_WIRE):
    guard(not path.is_symlink() and path.is_file() and 0<path.stat().st_size<=cap, "choose a regular input within the size limit")
    with path.open("rb") as f:
        raw=f.read(cap+1)
    guard(0<len(raw)<=cap,"input size")
    return raw


def write_new(path, content):
    """Publish a complete copy without replacing an existing file."""
    path=path.absolute()
    guard(path.parent.is_dir() and not path.is_symlink() and not path.exists(),"choose a new output file")
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".ob2-")as temp:
        temp.write(content)
        temp.flush()
        os.fsync(temp.fileno())
        os.link(temp.name,path)


def receipt(p):
    rows=p.rows
    return dict(stamp=p.stamp,source=p.src,target=p.dst,segments=len(rows),
                translated=sum(r["target"]is not None for r in rows),reviewed=sum(r["checked"]for r in rows),
                issues=[{"seg":r["event"]["seg"],"codes":r["issues"]}for r in rows if r["issues"]])


def serve_mcp(engine):
    import asyncio
    from .stdio_tools import serve
    asyncio.run(serve(engine))


def main(argv=None):
    parser=argparse.ArgumentParser(prog="openbox-translate")
    sub=parser.add_subparsers(dest="command",required=True)
    for cmd in ("inspect","translate","export","action","mcp","compare-metrics"):
        opt=sub.add_parser(cmd)
        if cmd in ("translate","action","mcp"):
            options(opt)
        if cmd not in ("mcp","compare-metrics"):
            opt.add_argument("input",type=Path)
        if cmd=="compare-metrics":
            opt.add_argument("first",type=Path)
            opt.add_argument("reuse",type=Path)
        if cmd in ("inspect","translate"):
            opt.add_argument("--src",choices=("ko","en"),required=True)
            opt.add_argument("--terms",type=Path,help="UTF-8 JSON object")
        if cmd in ("translate","export"):
            opt.add_argument("--out",type=Path,required=True)
            opt.add_argument("--format",choices=(("srt","vtt","project")if cmd=="translate"else ("srt","vtt")),default="project" if cmd=="translate" else "vtt")
        if cmd=="export":
            opt.add_argument("--mode",choices=("draft","reviewed","source"),required=True)
    a=parser.parse_args(argv)
    try:
        if a.command=="mcp":
            with running(a)as engine:
                serve_mcp(engine)
            return 0
        if a.command=="compare-metrics":
            sys.stdout.buffer.write(encode(compare_bytes(read(a.first,32768),read(a.reuse,32768))) + b"\n")
            return 0
        if a.command=="action":
            request=strict_json(read(a.input))
            with running(a)as engine:
                output=transform(request,engine)
            sys.stdout.buffer.write(encode(output)+b"\n")
            return 0
        if a.command=="export":
            p=Project.load(strict_json(read(a.input)))
            write_new(a.out,p.export(a.format,a.mode).encode())
            mode=a.mode
        else:
            text=read(a.input,1_048_576).decode("utf8")
            terms=strict_json(read(a.terms,32768)) if a.terms else {}
            p=Project.parse(text,a.src,"ko" if a.src=="en" else "en",terms=terms)
            mode="source"
            if a.command=="translate":
                guard(not a.out.exists() and not a.out.is_symlink(),"choose a new output file")
                with running(a)as engine:
                    p=p.translate(engine)
                mode="draft"
                payload=(encode(p.json())+b"\n" if a.format=="project"else p.export(a.format,mode).encode())
                write_new(a.out,payload)
        sys.stdout.buffer.write(encode({**receipt(p),"mode":mode,"published":False})+b"\n")
        return 0
    except (ValueError,RuntimeError,OSError,ImportError,TimeoutError) as e:
        text=str(e) if type(e)is ValueError and str(e).isascii() and len(str(e))<110 else "check local input, engine and output"
        sys.stderr.buffer.write(encode({"error":text,"written":False})+b"\n")
        return 2
