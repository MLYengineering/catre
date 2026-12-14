"""Shared helpers for analysis tools."""
from __future__ import annotations
import json
import math
import re
import zlib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus"
WORK = ROOT / "work"

ZLIB_HEADERS = {b"\x78\x01", b"\x78\x5e", b"\x78\x9c", b"\x78\xda"}


def entropy(buf: bytes) -> float:
    if not buf:
        return 0.0
    n = len(buf)
    return -sum(c / n * math.log2(c / n) for c in Counter(buf).values())


def find_zlib_streams(data: bytes, min_out: int = 16) -> list[dict]:
    """Try zlib decompression at every plausible header. Returns non-overlapping hits."""
    hits, i = [], 0
    while i < len(data) - 2:
        if data[i:i + 2] in ZLIB_HEADERS:
            d = zlib.decompressobj()
            try:
                out = d.decompress(data[i:])
                if d.eof and len(out) >= min_out:
                    comp_len = len(data) - i - len(d.unused_data)
                    hits.append({"offset": i, "comp_len": comp_len, "decomp_len": len(out), "data": out})
                    i += comp_len
                    continue
            except zlib.error:
                pass
        i += 1
    return hits


def strings(buf: bytes, min_len: int = 4) -> list[dict]:
    res = []
    for m in re.finditer(rb"[\x20-\x7e]{%d,}" % min_len, buf):
        res.append({"offset": m.start(), "enc": "ascii", "text": m.group().decode()})
    for m in re.finditer(rb"(?:[\x20-\x7e]\x00){%d,}" % min_len, buf):
        res.append({"offset": m.start(), "enc": "utf16le", "text": m.group().decode("utf-16le")})
    return res


def load_buffers(cat_path: Path) -> list[tuple[str, bytes]]:
    """Raw file + all decompressed zlib streams."""
    raw = cat_path.read_bytes()
    bufs = [("raw", raw)]
    for h in find_zlib_streams(raw):
        bufs.append((f"z@{h['offset']}", h["data"]))
    return bufs


def dump_json(obj, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=str))
