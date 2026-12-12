"""
A backup model is never another engine in the same tracking cycle, so two
engines in one run are never the same model (model_health.excluding and
runner._other_engines).
"""
from types import SimpleNamespace

from app import config, models
from app.core import model_health
from app.core.model_health import excluding, fallbacks_for
from app.services import runner

ENGINE = "GM: gemini-3-flash-preview"


def test_excluded_engine_is_dropped_and_returns_after_the_block():
    full = fallbacks_for(ENGINE)
    pool = model_health.FREE_POOL
    with excluding([pool[0]]):
        assert fallbacks_for(ENGINE) == [m for m in full if m != pool[0]]
    assert fallbacks_for(ENGINE) == full


def test_retired_names_are_followed_to_the_current_model(monkeypatch):
    banned = model_health.FREE_POOL[1]
    monkeypatch.setitem(config.RETIRED_MODELS, "OR: some/old-model", banned)
    with excluding(["OR: some/old-model"]):
        assert banned not in fallbacks_for(ENGINE)


class _Db:
    def get(self, model, _id):
        if model is models.TrackingBatch:
            return SimpleNamespace(cycle_id=7)
        return SimpleNamespace(engines=["A: one", "B: two", "C: three"])


class _BrokenDb:
    def get(self, model, _id):
        raise RuntimeError("db down")


def test_other_engines_are_the_rest_of_the_cycle():
    execution = SimpleNamespace(id=1, batch_id=3, model="B: two")
    assert runner._other_engines(_Db(), execution) == ["A: one", "C: three"]


def test_unreadable_cycle_excludes_nothing():
    assert runner._other_engines(_BrokenDb(), SimpleNamespace(id=1, batch_id=3, model="B: two")) == []
    assert runner._other_engines(_BrokenDb(), SimpleNamespace(id=1, batch_id=None, model="B: two")) == []
