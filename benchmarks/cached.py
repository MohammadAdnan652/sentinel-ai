"""Run a benchmark with the local model outputs recorded to, or replayed from, a cache file.

    python -m benchmarks.cached record CACHE.json.gz benchmarks.platform.run development2
    python -m benchmarks.cached replay CACHE.json.gz benchmarks.platform.run development2

Recording needs the models. Replaying does not: every model output comes from the cache, so a
change to the scoring logic can be tried in seconds. The cache changes no score. A replay that
asks for an input the cache lacks stops and lists how many were missing; record again then.
"""

# ruff: noqa: T201
from __future__ import annotations

import atexit
import base64
import gzip
import hashlib
import json
import runpy
import sys
from pathlib import Path
from typing import Any

import numpy as np


def _key(*parts: str) -> str:
    return hashlib.sha1("\x1f".join(parts).encode(), usedforsecurity=False).hexdigest()


class Cache:
    def __init__(self, path: Path, mode: str) -> None:
        self.path, self.mode = path, mode
        self.data: dict[str, Any] = {}
        if path.exists():
            with gzip.open(path, "rt", encoding="utf-8") as f:
                self.data = json.load(f)
        self.missing = 0

    def get(self, key: str, compute: Any) -> Any:
        if key in self.data:
            return self.data[key]
        if self.mode == "replay":
            self.missing += 1
            raise KeyError(f"model input not in the cache ({self.missing} so far): record again")
        value = compute()
        self.data[key] = value
        return value

    def save(self) -> None:
        if self.mode == "record":
            with gzip.open(self.path, "wt", encoding="utf-8") as f:
                json.dump(self.data, f)


def install(cache: Cache) -> None:
    from sentinel.engine import local_models as lm

    real_embed, real_relevance, real_nli = lm.embed, lm.relevance, lm.nli

    def embed(texts: list[str], *, is_query: bool = False) -> np.ndarray:
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)
        rows = []
        todo = [t for t in texts if _key("e", str(is_query), t) not in cache.data]
        if todo and cache.mode == "record":
            for text, vector in zip(todo, real_embed(todo, is_query=is_query), strict=True):
                packed = np.asarray(vector, dtype=np.float16).tobytes()
                cache.data[_key("e", str(is_query), text)] = base64.b64encode(packed).decode()
        for t in texts:
            packed = base64.b64decode(cache.get(_key("e", str(is_query), t), lambda: None))
            rows.append(np.frombuffer(packed, dtype=np.float16).astype(np.float32))
        return np.asarray(rows, dtype=np.float32)

    def relevance(pairs: list[tuple[str, str]]) -> list[float]:
        todo = [p for p in pairs if _key("r", *p) not in cache.data]
        if todo and cache.mode == "record":
            for pair, score in zip(todo, real_relevance(todo), strict=True):
                cache.data[_key("r", *pair)] = float(score)
        return [float(cache.get(_key("r", *p), lambda: None)) for p in pairs]

    def nli(pairs: list[tuple[str, str]]) -> np.ndarray:
        if not pairs:
            return np.zeros((0, 3))
        todo = [p for p in pairs if _key("n", *p) not in cache.data]
        if todo and cache.mode == "record":
            for pair, row in zip(todo, real_nli(todo), strict=True):
                cache.data[_key("n", *pair)] = [round(float(x), 6) for x in row]
        return np.asarray([cache.get(_key("n", *p), lambda: None) for p in pairs])

    lm.embed, lm.relevance, lm.nli = embed, relevance, nli
    if cache.mode == "replay":
        lm.is_installed = lambda key: True  # type: ignore[assignment]
        lm.installed_status = lambda: dict.fromkeys(lm.SPECS, True)  # type: ignore[assignment]


def main() -> None:
    mode, path, module, *rest = sys.argv[1:]
    if mode not in ("record", "replay"):
        sys.exit("mode must be record or replay")
    cache = Cache(Path(path), mode)
    install(cache)
    atexit.register(cache.save)
    sys.argv = [module, *rest]
    try:
        runpy.run_module(module, run_name="__main__", alter_sys=True)
    finally:
        if cache.missing:
            print(f"{cache.missing} model inputs were not in the cache", file=sys.stderr)


if __name__ == "__main__":
    main()
