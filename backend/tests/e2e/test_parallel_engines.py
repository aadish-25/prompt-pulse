"""
PARALLEL_ENGINES switch (services/parallelism.py): OFF keeps answers one at a
time exactly as before; ON runs each engine as its own lane, lanes side by side.
Covers the scheduler itself, inline and QStash dispatch, and 429 key rotation
while engines run at once.
"""
import threading
import time
from types import SimpleNamespace

import httpx
import openai
import pytest

from app import models
from app.config import CHATGPT, GEMINI, PERPLEXITY
from app.core import model_health, queue, retry
from app.services import parallelism, runner

ENGINES = [CHATGPT, GEMINI, PERPLEXITY]


@pytest.fixture
def parallel_on(monkeypatch):
    monkeypatch.setenv("PARALLEL_ENGINES", "ON")
    monkeypatch.delenv("PARALLEL_MAX_WORKERS", raising=False)


@pytest.fixture
def parallel_off(monkeypatch):
    monkeypatch.delenv("PARALLEL_ENGINES", raising=False)
    monkeypatch.delenv("PARALLEL_MAX_WORKERS", raising=False)


class Recorder:
    """A stand-in for run_answer that records order and how many run at once."""

    def __init__(self, lane_of=None, hold=0.05, fail=()):
        self.lane_of = lane_of or {}
        self.hold, self.fail = hold, set(fail)
        self.lock = threading.Lock()
        self.calls, self.active, self.peak = [], set(), 0
        self.same_lane_overlap = False

    def __call__(self, eid):
        with self.lock:
            lane = self.lane_of.get(eid)
            if lane is not None and any(self.lane_of.get(a) == lane for a in self.active):
                self.same_lane_overlap = True
            self.active.add(eid)
            self.peak = max(self.peak, len(self.active))
            self.calls.append(eid)
        time.sleep(self.hold)
        with self.lock:
            self.active.discard(eid)
        if eid in self.fail:
            raise RuntimeError("boom")
        return "done"


LANES = [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
LANE_OF = {eid: i for i, lane in enumerate(LANES) for eid in lane}
FLAT = [eid for lane in LANES for eid in lane]


# ── The switch and the scheduler ───────────────────────────────────────────────

class TestSwitch:
    def test_off_by_default(self, parallel_off):
        assert parallelism.enabled() is False

    @pytest.mark.parametrize("value", ["ON", "on", "true", "1", "yes"])
    def test_on_values(self, monkeypatch, value):
        monkeypatch.setenv("PARALLEL_ENGINES", value)
        assert parallelism.enabled() is True

    @pytest.mark.parametrize("value", ["OFF", "off", "", "0", "no"])
    def test_off_values(self, monkeypatch, value):
        monkeypatch.setenv("PARALLEL_ENGINES", value)
        assert parallelism.enabled() is False

    def test_max_workers_default_and_bad_values(self, monkeypatch):
        monkeypatch.delenv("PARALLEL_MAX_WORKERS", raising=False)
        assert parallelism.max_workers() == 3
        monkeypatch.setenv("PARALLEL_MAX_WORKERS", "lots")
        assert parallelism.max_workers() == 3
        monkeypatch.setenv("PARALLEL_MAX_WORKERS", "0")
        assert parallelism.max_workers() == 1


class TestOff:
    def test_plan_ignores_lanes_and_keeps_one_worker(self, parallel_off):
        schedule = parallelism.plan(FLAT, LANES)
        assert schedule.parallel is False
        assert schedule.workers == 1
        assert schedule.order == FLAT

    def test_runs_one_at_a_time_in_planned_order(self, parallel_off):
        rec = Recorder(LANE_OF, hold=0.01)
        parallelism.run(parallelism.plan(FLAT, LANES), rec)
        assert rec.calls == FLAT
        assert rec.peak == 1


class TestOn:
    def test_plan_has_one_lane_per_engine_and_interleaves(self, parallel_on):
        schedule = parallelism.plan(FLAT, LANES)
        assert schedule.parallel is True
        assert schedule.workers == 3
        assert schedule.lanes == tuple(tuple(lane) for lane in LANES)
        assert schedule.order == [1, 4, 7, 2, 5, 8, 3, 6, 9]

    def test_engines_run_side_by_side_each_engine_one_at_a_time(self, parallel_on):
        rec = Recorder(LANE_OF)
        started = time.time()
        parallelism.run(parallelism.plan(FLAT, LANES), rec)
        assert sorted(rec.calls) == FLAT
        assert rec.peak == 3
        assert rec.same_lane_overlap is False
        for lane in LANES:  # each engine keeps its own order
            assert [e for e in rec.calls if e in lane] == lane
        # 3 answers per lane x 0.05s, lanes in parallel: well under the 0.45s sequential time.
        assert time.time() - started < 0.35

    def test_max_workers_caps_lanes_at_once(self, parallel_on, monkeypatch):
        monkeypatch.setenv("PARALLEL_MAX_WORKERS", "2")
        rec = Recorder(LANE_OF, hold=0.02)
        schedule = parallelism.plan(FLAT, LANES)
        assert schedule.workers == 2
        parallelism.run(schedule, rec)
        assert rec.peak == 2 and sorted(rec.calls) == FLAT

    def test_one_engine_stays_sequential(self, parallel_on):
        schedule = parallelism.plan([1, 2, 3], [[1, 2, 3]])
        assert schedule.workers == 1

    def test_without_lanes_nothing_changes(self, parallel_on):
        schedule = parallelism.plan(FLAT)
        assert schedule.parallel is False and schedule.workers == 1

    def test_ids_missing_from_lanes_still_run(self, parallel_on):
        schedule = parallelism.plan([1, 2, 3, 99], [[1, 2], [3]])
        assert sorted(schedule.order) == [1, 2, 3, 99]

    def test_a_failed_answer_does_not_stop_its_engine(self, parallel_on):
        rec = Recorder(LANE_OF, hold=0.0, fail={1})
        parallelism.run(parallelism.plan(FLAT, LANES), rec)
        assert sorted(rec.calls) == FLAT


# ── Dispatch through QStash and inline ─────────────────────────────────────────

@pytest.fixture
def qstash(monkeypatch):
    monkeypatch.setenv("QSTASH_TOKEN", "qstash-test-token")
    monkeypatch.setenv("QSTASH_CURRENT_SIGNING_KEY", "sig_test_current_signing_key_0123456789abcdef")
    monkeypatch.setenv("PUBLIC_API_URL", "https://pp.example.com")
    # Groq (ChatGPT) answers get a paced queue of their own; TestPacedProviders covers that.
    monkeypatch.setattr(queue, "PACED_PROVIDERS", {})
    sent = []
    monkeypatch.setattr(queue, "_publish_batch", lambda messages: sent.extend(messages))
    return sent


@pytest.fixture(autouse=True)
def three_trial_engines(monkeypatch):
    # The free trial normally allows two engines per run; these tests use three.
    monkeypatch.setattr("app.trial.TRIAL_ENGINES_PER_RUN", 3)


def _start_cycle(client, user_factory, project_factory, engines, prompts=2):
    user = user_factory()
    project = project_factory(user["headers"])
    client.post(
        f"/api/projects/{project['id']}/prompts/bulk",
        json={"texts": [f"best analytics tool, take {i}" for i in range(prompts)]},
        headers=user["headers"],
    )
    res = client.post(f"/api/projects/{project['id']}/runs/multi-model", json={"models": engines}, headers=user["headers"])
    assert res.status_code == 200, res.text
    return user, res.json()["id"]


def _engine_of(test_db, body):
    import json

    eid = json.loads(body)["execution_id"]
    return test_db.get(models.PromptExecution, eid).model


class TestQStash:
    def test_off_keeps_planned_order_and_qstash_parallelism(self, client, user_factory, project_factory, test_db, qstash, parallel_off):
        _, cycle_id = _start_cycle(client, user_factory, project_factory, ENGINES)
        assert len(qstash) == 6
        assert {m["headers"]["Upstash-Flow-Control-Value"] for m in qstash} == {"parallelism=3"}
        assert [_engine_of(test_db, m["body"]) for m in qstash] == [e for e in ENGINES for _ in range(2)]

    def test_off_still_honours_qstash_parallelism_env(self, client, user_factory, project_factory, qstash, parallel_off, monkeypatch):
        monkeypatch.setenv("QSTASH_PARALLELISM", "1")
        _start_cycle(client, user_factory, project_factory, ENGINES)
        assert {m["headers"]["Upstash-Flow-Control-Value"] for m in qstash} == {"parallelism=1"}

    def test_on_interleaves_engines_and_runs_one_slot_per_engine(
        self, client, user_factory, project_factory, test_db, qstash, parallel_on, mock_external_ai
    ):
        user, cycle_id = _start_cycle(client, user_factory, project_factory, ENGINES)
        assert len(qstash) == 6
        assert {m["headers"]["Upstash-Flow-Control-Value"] for m in qstash} == {"parallelism=3"}
        assert {m["headers"]["Upstash-Flow-Control-Key"] for m in qstash} == {f"cycle-{cycle_id}"}
        assert [_engine_of(test_db, m["body"]) for m in qstash] == ENGINES * 2

        from tests.e2e.test_queue_and_schedules import _deliver

        for message in qstash:
            assert _deliver(client, message).json()["status"] == "done"
        cycle = client.get(f"/api/cycles/{cycle_id}", headers=user["headers"]).json()
        assert cycle["status"] == "completed" and cycle["completed_runs"] == 6
        test_db.expire_all()
        assert test_db.query(models.Notification).filter_by(user_id=user["id"]).count() == 1

    def test_on_parallelism_is_capped_by_max_workers(self, client, user_factory, project_factory, qstash, parallel_on, monkeypatch):
        monkeypatch.setenv("PARALLEL_MAX_WORKERS", "2")
        _start_cycle(client, user_factory, project_factory, ENGINES)
        assert {m["headers"]["Upstash-Flow-Control-Value"] for m in qstash} == {"parallelism=2"}


class TestPacedProviders:
    def test_paced_engine_gets_its_own_queue_others_keep_the_cycle(
        self, client, user_factory, project_factory, test_db, qstash, parallel_on, monkeypatch
    ):
        prefix = CHATGPT.split(":", 1)[0].strip().upper()
        assert all(e.split(":", 1)[0].strip().upper() != prefix for e in ENGINES if e != CHATGPT)
        monkeypatch.setattr(queue, "PACED_PROVIDERS", {prefix: ("paced-test", "parallelism=1, rate=1, period=60s")})
        _, cycle_id = _start_cycle(client, user_factory, project_factory, ENGINES)
        assert len(qstash) == 6
        for m in qstash:
            pair = (m["headers"]["Upstash-Flow-Control-Key"], m["headers"]["Upstash-Flow-Control-Value"])
            if _engine_of(test_db, m["body"]) == CHATGPT:
                assert pair == ("paced-test", "parallelism=1, rate=1, period=60s")
            else:
                assert pair == (f"cycle-{cycle_id}", "parallelism=3")

    def test_unreadable_models_queue_everything_unpaced(
        self, client, user_factory, project_factory, qstash, parallel_on, monkeypatch
    ):
        prefix = CHATGPT.split(":", 1)[0].strip().upper()
        monkeypatch.setattr(queue, "PACED_PROVIDERS", {prefix: ("paced-test", "parallelism=1, rate=1, period=60s")})
        _, cycle_id = _start_cycle(client, user_factory, project_factory, ENGINES)
        import json

        ids = [json.loads(m["body"])["execution_id"] for m in qstash]
        qstash.clear()

        def broken():
            raise RuntimeError("db down")

        monkeypatch.setattr("app.db.SessionLocal", broken)
        queue.dispatch(ids, {}, SimpleNamespace(add_task=lambda *a, **k: None), f"cycle-{cycle_id}")
        assert len(qstash) == 6
        assert {m["headers"]["Upstash-Flow-Control-Key"] for m in qstash} == {f"cycle-{cycle_id}"}


class TestInline:
    def test_off_runs_answers_one_at_a_time(self, client, user_factory, project_factory, test_db, parallel_off, monkeypatch):
        rec = Recorder()
        monkeypatch.setattr(runner, "run_answer", lambda eid, keys=None: rec(eid))
        _start_cycle(client, user_factory, project_factory, ENGINES)
        assert len(rec.calls) == 6 and rec.peak == 1
        assert [test_db.get(models.PromptExecution, e).model for e in rec.calls] == [e for e in ENGINES for _ in range(2)]

    def test_on_runs_engines_side_by_side(self, client, user_factory, project_factory, test_db, parallel_on, monkeypatch):
        holder = {}

        def fake(eid, keys=None):
            return holder["rec"](eid)

        monkeypatch.setattr(runner, "run_answer", fake)
        rows = []
        orig_plan = runner.plan_batch

        def spy(db, batch, prompt_ids, rounds):
            ids = orig_plan(db, batch, prompt_ids, rounds)
            rows.append(ids)
            return ids

        monkeypatch.setattr(runner, "plan_batch", spy)
        lane_of = {}
        holder["rec"] = rec = Recorder(lane_of)
        # lane_of is filled as batches are planned, before any answer runs.
        orig_dispatch = queue.dispatch

        def dispatch(execution_ids, keys, background_tasks, group, lanes=None):
            lane_of.update({e: i for i, lane in enumerate(lanes or []) for e in lane})
            return orig_dispatch(execution_ids, keys, background_tasks, group, lanes)

        monkeypatch.setattr(queue, "dispatch", dispatch)
        _start_cycle(client, user_factory, project_factory, ENGINES)
        assert len(rows) == 3 and sorted(rec.calls) == sorted(e for r in rows for e in r)
        assert rec.peak == 3 and rec.same_lane_overlap is False

    def test_on_real_cycle_completes_and_closes_once(self, client, user_factory, project_factory, test_db, parallel_on, mock_external_ai, monkeypatch):
        # Serialise the shared in-memory test database; the answers still overlap in their threads.
        lock = threading.RLock()
        real = runner.run_answer
        monkeypatch.setattr(runner, "run_answer", lambda eid, keys=None: _locked(lock, real, eid, keys))
        user, cycle_id = _start_cycle(client, user_factory, project_factory, ENGINES, prompts=3)
        cycle = client.get(f"/api/cycles/{cycle_id}", headers=user["headers"]).json()
        assert cycle["status"] == "completed" and cycle["completed_runs"] == 9
        test_db.expire_all()
        assert test_db.query(models.Notification).filter_by(user_id=user["id"]).count() == 1


def _locked(lock, fn, eid, keys):
    with lock:
        return fn(eid, keys)


# ── 429 key rotation and cooldowns while engines run at once ───────────────────

def _rate_limited():
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    return openai.RateLimitError(message="error 429", response=httpx.Response(429, request=request, json={}), body={})


class TestRateLimitsInParallel:
    def test_each_engine_rotates_keys_and_falls_back_on_its_own(self, parallel_on, monkeypatch):
        limited = {("gpt-oss-120b", "key-a")}  # ChatGPT's first key is rate-limited
        log, lock = [], threading.Lock()

        def make_client(key):
            client = SimpleNamespace(api_key=key)
            client.with_options = lambda api_key: make_client(api_key)
            return client

        def fake_resolve(model_name=None, user_keys=None):
            return make_client("key-a"), model_name.split(":", 1)[1].strip().split("/")[-1]

        monkeypatch.setattr("app.config.resolve_llm", fake_resolve)
        monkeypatch.setattr("app.config.server_key_pool", lambda model: ["key-a", "key-b"])
        monkeypatch.setattr(model_health, "_session", lambda: None)  # cooldowns in memory only
        monkeypatch.setattr(retry.time, "sleep", lambda s: None)
        model_health._local.clear()

        def call(candidate, client, clean):
            with lock:
                log.append((clean, client.api_key))
            time.sleep(0.02)
            if (clean, client.api_key) in limited:
                raise _rate_limited()
            return f"{clean} via {client.api_key}"

        results = {}
        lanes = [[0], [1], [2]]

        def run_one(i):
            results[ENGINES[i]] = model_health.call_with_fallback(ENGINES[i], None, call)

        parallelism.run(parallelism.plan([0, 1, 2], lanes), run_one)

        # ChatGPT moved to its second key; the other engines were untouched by its 429.
        assert results[CHATGPT] == ("gpt-oss-120b via key-b", CHATGPT)
        assert results[GEMINI][0].endswith("via key-a")
        assert results[PERPLEXITY][0].endswith("via key-a")
        assert model_health.cooling_until(CHATGPT, "key-a") is not None
        assert model_health.cooling_until(GEMINI, "key-a") is None
        model_health._local.clear()
