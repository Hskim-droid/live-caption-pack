"""Prepare a verified Apple Silicon llama.cpp release from an operator-provided archive."""
from __future__ import annotations

import argparse
from pathlib import Path
import os
import io
import platform
import hashlib
import json
import re
import tarfile
import tempfile
from .runtime import BINARY, SERVER_SHA
from .segments import guard
from .hy_mt import digest

ARCHIVE = "3eca6041c3a4e1a42c56136c34b88c55f5dc52028b8947f3e688548de1d7b1c9"
FINGERPRINT = "f0bd2a313dd19c4b7ee04a3f1ffc164316cc80004b920efd721d26c79cb1c56c"
INCLUDE = re.compile(r"(?:LICENSE|llama-server|libllama-server-impl\.dylib|lib(?:ggml(?:-base|-blas|-cpu|-metal|-rpc)?|llama(?:-common)?|mtmd)\.1\.\d+\.\d+\.dylib)")


def contents(root):
    manifest = {}
    for p in sorted(root.iterdir()):
        guard(p.is_file() and not p.is_symlink(), "check runtime files")
        manifest[p.name] = digest(p)
    guard(manifest.get("llama-server") == SERVER_SHA, "server changed")
    return hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()


def check(root):
    guard(root.is_dir() and root.resolve()==root and contents(root)==FINGERPRINT,
          "check the local runtime archive")


def install(archive, target):
    guard(platform.system()=="Darwin" and platform.machine()=="arm64","this archive is for Apple Silicon")
    guard(archive.is_file() and archive.stat().st_size == 17066377, "check archive size")
    raw = archive.read_bytes()
    guard(hashlib.sha256(raw).hexdigest()==ARCHIVE,"check archive SHA-256")
    guard(target.resolve()==target and not target.exists(),"runtime already present or linked")
    target.parent.mkdir(exist_ok=True,parents=True,mode=0o700)
    with tempfile.TemporaryDirectory(dir=target.parent) as staging:
        folder = Path(staging)/target.name
        folder.mkdir(mode=0o700)
        with tarfile.open(fileobj=io.BytesIO(raw),mode="r:gz") as bundle:
            for obj in bundle:
                name = Path(obj.name).name
                if obj.isfile() and obj.name=="llama-b12977/"+name and INCLUDE.fullmatch(name):
                    dest=folder/re.sub(r"\.1\.\d+\.\d+\.dylib$", ".1.dylib",name)
                    with dest.open("xb") as f:
                        f.write(bundle.extractfile(obj).read())
                    dest.chmod(0o600 if name=="LICENSE" else 0o700)
        check(folder)
        guard(not target.exists() and not target.is_symlink(),"runtime exists")
        os.rename(folder,target)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("archive",type=Path,nargs="?")
    args=parser.parse_args()
    if args.archive:
        install(args.archive, BINARY.parent)
    check(BINARY.parent)
    print("llama.cpp b12977 · OK")
