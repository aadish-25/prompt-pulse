"""
How the answers of a tracking cycle are spread over time.

One switch, PARALLEL_ENGINES, read from the environment on every dispatch:

- OFF (default): nothing changes. Inline answers run one at a time
  (config.CONCURRENT_WORKERS), in the order they were planned, and QStash keeps
  its own QSTASH_PARALLELISM. Right while every engine shares the same
  OpenRouter free keys, where parallel calls just trade answers for 429s.
- ON: each engine is a "lane". Lanes run side by side (ChatGPT, Gemini and
  Perplexity at once), but inside a lane answers still go one at a time, so no
  single provider key gets more than one call in flight from a cycle. At most
  PARALLEL_MAX_WORKERS lanes run at once (default 3).

Rate-limit handling (retries, key rotation, cooldowns in core/model_health)
happens per call, so it is the same in both modes.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import zip_longest
from typing import Callable, Sequence

from app.config import CONCURRENT_WORKERS
from app.logger import logger

MODE_ENV = "PARALLEL_ENGINES"
MAX_WORKERS_ENV = "PARALLEL_MAX_WORKERS"
DEFAULT_MAX_WORKERS = 3
_ON = {"on", "true", "1", "yes"}


def enabled() -> bool:
    return os.environ.get(MODE_ENV, "OFF").strip().lower() in _ON


def max_workers() -> int:
    try:
        return max(1, int(os.environ.get(MAX_WORKERS_ENV, DEFAULT_MAX_WORKERS)))
    except ValueError:
        return DEFAULT_MAX_WORKERS


@dataclass(frozen=True)
class Schedule:
    """`lanes` run side by side, at most `workers` at once; each lane runs in order."""

    lanes: tuple[tuple[int, ...], ...]
    workers: int
    parallel: bool

    @property
    def order(self) -> list[int]:
        """Every answer in the order to hand it to a queue: round-robin over the
        lanes, so the first `workers` answers delivered are different engines."""
        return [eid for row in zip_longest(*self.lanes) for eid in row if eid is not None]


def plan(execution_ids: Sequence[int], lanes: Sequence[Sequence[int]] | None = None) -> Schedule:
    """Builds the schedule for one dispatch.

    `lanes` groups the ids by engine (one list per engine). Without it, or with
    the switch OFF, everything is a single lane in the given order.
    """
    ids = tuple(execution_ids)
    if not enabled() or not lanes:
        return Schedule(lanes=(ids,) if ids else (), workers=max(CONCURRENT_WORKERS, 1), parallel=False)
    wanted = set(ids)
    grouped = tuple(t for t in (tuple(e for e in lane if e in wanted) for lane in lanes) if t)
    covered = {e for lane in grouped for e in lane}
    rest = tuple(e for e in ids if e not in covered)  # ids no lane named still run
    if rest:
        grouped += (rest,)
    return Schedule(lanes=grouped, workers=max(1, min(max_workers(), len(grouped))), parallel=True)


def run(schedule: Schedule, fn: Callable[[int], object]) -> None:
    """Runs `fn(id)` for every answer: each lane in order, up to `workers` lanes at once."""
    if not schedule.parallel:
        # The original behaviour: one pool over the flat list.
        with ThreadPoolExecutor(max_workers=schedule.workers) as pool:
            list(pool.map(fn, schedule.order))
        return

    def run_lane(lane: tuple[int, ...]) -> None:
        for eid in lane:
            try:
                fn(eid)
            except Exception as exc:  # noqa: BLE001 - one failed answer must not stop its engine's lane
                logger.error(f"[PARALLEL] Answer #{eid} raised {exc!r}; continuing its lane", exc_info=True)

    with ThreadPoolExecutor(max_workers=schedule.workers) as pool:
        list(pool.map(run_lane, schedule.lanes))
