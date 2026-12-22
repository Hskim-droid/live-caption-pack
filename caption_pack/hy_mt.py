"""Optional Hy-MT model on a private, short-lived llama.cpp Unix socket. No cloud client."""
from __future__ import annotations
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import tempfile
from threading import RLock
import time

from .local_mt import Candidate
from .segments import guard, check_text

# Public tencent/Hy-MT{2,3}-1.8B-GGUF weight files, independently selected by the operator.
WEIGHTS = {
    "03e246991a57d31fe01ac203331e032eabd327ffd0098e570411b811f6119af8": ("3", "Q8_0", 1908528448),
    "bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942": ("3", "Q4_K_M", 1348432160),
    "5c3fe0b1408a5ceb0143184ef247b11b579c525f4b02b060e6c851bb76fef1a4": ("2", "Q8_0", 1908528192),
    "dc5f44fcf1fa496ee7ad725982c0c8c553a4de00259b53af84c4b89fb0c06699": ("2", "Q4_K_M", 1133080448),
}


def file_id(path):
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def digest(path):
    with path.open("rb") as h:
        return hashlib.file_digest(h, "sha256").hexdigest()


def prompt(text, target, terms):
    name = {"ko": "Korean", "en": "English"}[target]
    guard(isinstance(terms, dict) and len(terms) <= 100, "invalid terminology")
    check_text(text, multiline=True)
    lines = []
    for a, b in terms.items():
        check_text(a, 96)
        check_text(b, 96)
        if a in text:
            lines.append(f"{a} translates to {b}")
    guard(len(lines) <= 12, "split the cue to reduce the number of terms")
    head = "Reference the following translations:\n" + "\n".join(lines) + "\n\n" if lines else ""
    content = (head + "Translate the following text into " + name +
               ". Output only the translation without explanation.\n\n" + text)
    guard(len(content.encode()) <= 2816 and "<|" not in content and "|>" not in content, "unsupported prompt")
    return content


class Connection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class HyEngine:
    """Launch only an executable specified at process startup. Never accept paths in an API request."""
    name = "hy-mt"
    privacy = "local"

    def __init__(self, binary, model):
        guard(hasattr(socket, "AF_UNIX") and os.name == "posix", "Unix socket support required")
        self._bin = Path(binary).expanduser().resolve(strict=True)
        self._path = Path(model).expanduser().resolve(strict=True)
        guard(self._bin.is_file() and self._bin.name == "llama-server" and os.access(self._bin, os.X_OK),
              "choose an installed llama-server")
        self._id = file_id(self._path)
        guard(self._path.is_file() and self._id[2] in {q[-1] for q in WEIGHTS.values()}, "unsupported model size")
        h = digest(self._path)
        guard(h in WEIGHTS and WEIGHTS[h][-1] == self._id[2] and self._id == file_id(self._path), "check Hy-MT weights")
        v, q, _ = WEIGHTS[h]
        self.profile = dict(engine=self.name, digest=h, generation=v, quant=q, binary=digest(self._bin),
                            temperature=0, seed=17, context=4096, parallel=1, max_tokens=384, arch=platform.machine())
        self._lock = RLock()
        self._dir = None
        self._child = None

    def call(self, url, payload=None, timeout=90):
        connection = Connection(self._socket, timeout)
        try:
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode() if payload is not None else None
            connection.request("POST" if body else "GET", url, body=body, headers={"Content-Type": "application/json"})
            r = connection.getresponse()
            data = r.read(131073)
            if r.status == 503:
                raise ConnectionError("model loading")
            guard(r.status == 200 and 0 < len(data) <= 131072, "local inference failed")
            return json.loads(data)
        finally:
            connection.close()

    def __enter__(self):
        guard(self._dir is None and self._child is None, "already active")
        guard(self._id == file_id(self._path) and digest(self._bin) == self.profile["binary"], "engine changed")
        try:
            self._dir = tempfile.TemporaryDirectory(prefix="ob2-", dir="/tmp")
            folder = self._dir.name
            self._socket = os.path.join(folder, "local.sock")
            args = [str(self._bin), "--offline", "--no-webui", "--host", self._socket,
                    "-m", str(self._path), "--alias", "ob2-local", "-c", "4096", "--parallel", "1",
                    "--threads", "3", "--threads-http", "2", "--no-cache-prompt", "--no-context-shift",
                    "--no-warmup", "--log-disable", "--jinja"]
            env = dict(HOME=folder, TMPDIR=folder+"/", PATH="/usr/bin:/bin:/usr/sbin:/sbin",
                       XDG_CACHE_HOME=folder, HF_HUB_OFFLINE="1", LANG="en_US.UTF-8")
            self._child = subprocess.Popen(args, env=env, cwd=folder, stdin=subprocess.DEVNULL,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            limit = time.monotonic() + 120
            while time.monotonic() < limit:
                guard(self._child.poll() is None, "llama-server exited during start")
                try:
                    guard(self.call("/health", timeout=2)["status"] == "ok", "unhealthy")
                    guard(self._id == file_id(self._path), "model changed")
                    return self
                except (OSError, http.client.HTTPException):
                    time.sleep(.1)
            raise TimeoutError("llama-server timed out")
        except BaseException:
            self.close()
            raise

    def close(self):
        with self._lock:
            p = self._child
            if p is not None:
                if p.poll() is None:
                    p.terminate()
                try:
                    p.wait(timeout=16)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=10)
                self._child = None
            if self._dir is not None:
                self._dir.cleanup()
                self._dir = None

    def __exit__(self, *args):
        self.close()

    def render_pair(self, text, src, dst, terms=None):
        guard((src, dst) in (("en", "ko"), ("ko", "en")), "unsupported language pair")
        content = prompt(text, dst, {} if terms is None else terms)
        with self._lock:
            guard(self._child is not None and self._child.poll() is None, "model not running")
            guard(file_id(self._path) == self._id, "model changed")
            data = self.call("/v1/chat/completions", dict(
                model="ob2-local", messages=[dict(role="user", content=content)], stream=False,
                temperature=0, seed=17, repeat_penalty=1.05, max_tokens=384, cache_prompt=False))
            guard(file_id(self._path) == self._id and self._child.poll() is None, "stale engine")
        reply, = data["choices"]
        if reply["finish_reason"] != "stop":
            return Candidate("", ("length_limit",))
        msg = reply["message"]
        if msg.get("tool_calls") or not isinstance(msg.get("content"), str):
            return Candidate("", ("invalid_translation",))
        t = msg["content"].strip()
        try:
            check_text(t, multiline=True)
        except ValueError:
            return Candidate("", ("invalid_translation",))
        return Candidate(t, ("extra_lines",) if t.count("\n") > text.count("\n") else ())
