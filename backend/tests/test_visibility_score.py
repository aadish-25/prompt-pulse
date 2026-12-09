"""GEO visibility score: the formula, the weekly trend, overtake alerts and the API."""
import uuid
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import models
from app.core.cache import app_cache
from app.db import SessionLocal
from app.main import app
from app.services import visibility_score as vs
from app.services.visibility_score import AnswerFacts, find_overtakes, position_value, score_window

client = TestClient(app)
NOW = datetime(2026, 12, 9, 12, 0, 0)


def fact(mentioned=True, rank=None, sentiment="neutral", cited=False, competitors=(), days_ago=1):
    return AnswerFacts(
        created_at=NOW - timedelta(days=days_ago),
        mentioned=mentioned,
        rank=rank,
        sentiment=sentiment if mentioned else "not_mentioned",
        own_cited=cited,
        competitors=list(competitors),
    )


# ── Formula ──────────────────────────────────────────────────────────────────

class TestFormula:
    def test_position_values(self):
        assert position_value(1) == 1.0
        assert position_value(2) == pytest.approx(0.8)
        assert position_value(4) == pytest.approx(0.4)
        assert position_value(9) == pytest.approx(0.2)
        assert position_value(None) == 0.5

    def test_perfect_brand_scores_100(self):
        answers = [fact(rank=1, sentiment="positive", cited=True) for _ in range(4)]
        assert score_window(answers, has_domain=True)["score"] == 100.0

    def test_never_mentioned_scores_0(self):
        answers = [fact(mentioned=False, competitors=["Rival"]) for _ in range(4)]
        out = score_window(answers, has_domain=True)
        assert out["score"] == 0.0
        assert out["components"]["position"] is None
        assert out["components"]["sentiment"] is None

    def test_empty_window_has_no_score(self):
        assert score_window([], has_domain=True)["score"] is None

    def test_worked_example(self):
        # 4 answers, 2 mention the brand (rank 1 positive, rank 3 negative), one cites
        # the own domain, competitor "Rival" appears in 2 answers.
        answers = [
            fact(rank=1, sentiment="positive", cited=True, competitors=["Rival"]),
            fact(rank=3, sentiment="negative"),
            fact(mentioned=False, competitors=["Rival"]),
            fact(mentioned=False),
        ]
        out = score_window(answers, has_domain=True)
        m, p, s, c, v = 0.5, (1.0 + 0.6) / 2, 0.5, 0.25, 2 / 4
        expected = 100 * (0.35 * m + 0.20 * m * p + 0.15 * m * s + 0.15 * c + 0.15 * v)
        assert out["score"] == pytest.approx(round(expected, 1))
        assert out["components"] == {
            "mention_rate": 0.5, "position": 0.8, "sentiment": 0.5, "citations": 0.25, "share_of_voice": 0.5,
        }
        assert sum(out["points"].values()) == pytest.approx(out["score"], abs=0.2)

    def test_no_domain_drops_citations_and_rescales(self):
        answers = [fact(rank=1, sentiment="positive") for _ in range(3)]
        out = score_window(answers, has_domain=False)
        assert out["score"] == 100.0
        assert out["components"]["citations"] is None
        assert out["points"]["citations"] is None

    def test_one_good_placement_cannot_carry_a_rarely_seen_brand(self):
        answers = [fact(rank=1, sentiment="positive")] + [fact(mentioned=False, competitors=["Rival"]) for _ in range(19)]
        assert score_window(answers, has_domain=False)["score"] < 15

    def test_brand_aliases_are_not_competitors(self):
        answers = [fact(competitors=["acme", "Rival"]), fact(competitors=["ACME  Inc"])]
        out = score_window(answers, has_domain=False, brand_keys={"acme", "acme inc"})
        assert out["components"]["share_of_voice"] == pytest.approx(2 / 3, abs=1e-4)


class TestOvertakes:
    def test_competitor_that_passes_the_brand_is_flagged(self):
        previous = [fact(competitors=[]) for _ in range(3)] + [fact(mentioned=False, competitors=["Rival"])]
        current = [fact(mentioned=False, competitors=["rival"]) for _ in range(3)] + [fact(competitors=["Rival"])]
        alerts = find_overtakes(current, previous, {"acme"})
        assert len(alerts) == 1
        assert alerts[0]["competitor_key"] == "rival"
        assert alerts[0]["competitor_rate"] == 1.0
        assert alerts[0]["brand_rate"] == 0.25

    def test_competitor_already_ahead_is_not_flagged_again(self):
        both = [fact(mentioned=False, competitors=["Rival"]) for _ in range(4)]
        assert find_overtakes(both, both, {"acme"}) == []

    def test_too_few_answers_raise_no_alert(self):
        current = [fact(mentioned=False, competitors=["Rival"])]
        previous = [fact() for _ in range(5)]
        assert find_overtakes(current, previous, {"acme"}) == []


# ── API and notifications ────────────────────────────────────────────────────

def _user(prefix="vis"):
    name = f"{prefix}_{uuid.uuid4().hex[:8]}"
    res = client.post("/api/auth/register", json={"username": name, "email": f"{name}@testpulse.io", "password": "Password@2026!"})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _seed(project_id: int, rows: list[dict]):
    """rows: {days_ago, mentioned, rank_line, sentiment, rivals, cited_domain}"""
    db = SessionLocal()
    try:
        prompt = models.Prompt(project_id=project_id, text="best tools", active=True)
        db.add(prompt)
        db.flush()
        for r in rows:
            answer = "\n".join(r.get("lines", ["Some answer."]))
            ex = models.PromptExecution(
                prompt_id=prompt.id, status="done", raw_answer=answer,
                created_at=vs._utcnow() - timedelta(days=r["days_ago"], hours=1),
            )
            db.add(ex)
            db.flush()
            if r.get("mentioned"):
                db.add(models.BrandMention(execution_id=ex.id, sentence="Acme", matched_as="Acme"))
            db.add(models.ExecutionAnalysis(
                execution_id=ex.id, other_brands=r.get("rivals", []),
                target_sentiment=r.get("sentiment", "neutral" if r.get("mentioned") else "not_mentioned"),
                target_remark="",
            ))
            if r.get("cited_domain"):
                db.add(models.WebSearchResult(execution_id=ex.id, url=f"https://{r['cited_domain']}/a", domain=r["cited_domain"], cited=True))
        db.commit()
    finally:
        db.close()


def _project(headers, **extra):
    res = client.post("/api/projects", json={"brand_name": "Acme", "domain": ["acme.io"], "aliases": [], "competitors": ["Rival"], **extra}, headers=headers)
    assert res.status_code == 200
    return res.json()["id"]


class TestVisibilityScoreApi:
    def test_score_trend_and_overtake(self):
        headers = _user()
        pid = _project(headers)
        last_week = [{"days_ago": 9, "mentioned": True, "lines": ["1. Acme", "2. Rival"], "sentiment": "positive", "rivals": []}] * 3
        this_week = (
            [{"days_ago": 2, "mentioned": True, "lines": ["1. Rival", "2. Acme"], "rivals": ["Rival"], "cited_domain": "www.acme.io"}]
            + [{"days_ago": 1, "mentioned": False, "rivals": ["rival"]}] * 3
        )
        _seed(pid, last_week + this_week)
        app_cache.invalidate_prefix(f"project:{pid}")

        res = client.get(f"/api/projects/{pid}/visibility-score?weeks=4", headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert data["answers"] == 4 and data["mentioned"] == 1
        assert data["components"]["mention_rate"] == 0.25
        assert data["components"]["position"] == 0.8
        assert data["components"]["citations"] == 0.25
        # Last week: always mentioned, first, positive, no rivals, own site never cited.
        assert data["previous_score"] == 85.0
        assert data["score"] < data["previous_score"]
        assert data["delta"] == pytest.approx(data["score"] - data["previous_score"], abs=0.1)
        assert [w["answers"] for w in data["trend"]] == [0, 0, 3, 4]
        assert data["trend"][0]["score"] is None
        assert data["alerts"][0]["competitor"] == "Rival"
        assert data["competitors"][0] == {"brand": "Rival", "mention_rate": 1.0, "previous_mention_rate": 0.0}

    def test_other_users_cannot_read_the_score(self):
        pid = _project(_user("owner"))
        assert client.get(f"/api/projects/{pid}/visibility-score", headers=_user("other")).status_code in (403, 404)

    def test_notify_overtakes_once_per_week_and_respects_switch(self):
        headers = _user("notify")
        pid = _project(headers)
        _seed(pid, [{"days_ago": 9, "mentioned": True}] * 3 + [{"days_ago": 1, "mentioned": False, "rivals": ["Rival"]}] * 3)
        db = SessionLocal()
        try:
            project = db.get(models.Project, pid)
            assert vs.notify_overtakes(db, project) == 1
            assert vs.notify_overtakes(db, project) == 0  # same week: no repeat
            notes = db.query(models.Notification).filter_by(user_id=project.owner_id, category="visibility").all()
            assert len(notes) == 1 and notes[0].title == "Rival overtook Acme in AI answers"
        finally:
            db.close()

        headers2 = _user("quiet")
        assert client.put("/api/notification-preferences", json={"visibility_change": False}, headers=headers2).status_code == 200
        pid2 = _project(headers2)
        _seed(pid2, [{"days_ago": 9, "mentioned": True}] * 3 + [{"days_ago": 1, "mentioned": False, "rivals": ["Rival"]}] * 3)
        db = SessionLocal()
        try:
            assert vs.notify_overtakes(db, db.get(models.Project, pid2)) == 0
        finally:
            db.close()
