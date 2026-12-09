"""
The focused run endpoints that replaced GET /projects/{id}/results: a paged list,
counts, per-prompt rollups, the daily trend, per-page sources and one run's detail.
"""
import datetime as dt

from app import models

DAY = dt.datetime(2026, 12, 1, 12, 0)


def _seed(db, project_id, *, prompts=2, per_prompt=3, mentioned_every=2):
    """Adds prompts with runs spread over days; every `mentioned_every`-th run mentions the brand."""
    made = []
    n = 0
    for p in range(prompts):
        prompt = models.Prompt(project_id=project_id, text=f"question number {p}")
        db.add(prompt)
        db.flush()
        for r in range(per_prompt):
            ex = models.PromptExecution(
                prompt_id=prompt.id,
                status="failed" if r == per_prompt - 1 and p == 0 else "done",
                model="OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free" if r % 2 == 0 else "GROQ: openai/gpt-oss-120b",
                created_at=DAY + dt.timedelta(days=r, minutes=p),
            )
            db.add(ex)
            db.flush()
            if n % mentioned_every == 0:
                db.add(models.BrandMention(execution_id=ex.id, sentence="PulseMetrics is great", matched_as="PulseMetrics"))
            db.add(models.WebSearchResult(execution_id=ex.id, url="https://a.com/x", domain="a.com", title="A", cited=r == 0))
            db.add(models.WebSearchResult(execution_id=ex.id, url=f"https://b.com/{r}", domain="b.com", title="B"))
            made.append(ex)
            n += 1
    db.commit()
    return made


def test_pages_cover_every_run_exactly_once(client, user_factory, project_factory, test_db):
    user = user_factory()
    project = project_factory(user["headers"])
    # Same timestamp for several runs: the id tie-break must keep paging exact.
    prompt = models.Prompt(project_id=project["id"], text="tie")
    test_db.add(prompt)
    test_db.flush()
    test_db.add_all([models.PromptExecution(prompt_id=prompt.id, status="done", created_at=DAY) for _ in range(7)])
    test_db.commit()
    made = _seed(test_db, project["id"], prompts=3, per_prompt=4)

    seen, cursor, pages = [], None, 0
    while True:
        url = f"/api/projects/{project['id']}/runs?limit=4" + (f"&cursor={cursor}" if cursor else "")
        page = client.get(url, headers=user["headers"]).json()
        seen += [r["id"] for r in page["items"]]
        pages += 1
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert len(seen) == len(set(seen)) == len(made) + 7
    assert pages == 5
    stamps = [r["created_at"] for r in client.get(f"/api/projects/{project['id']}/runs?limit=200", headers=user["headers"]).json()["items"]]
    assert stamps == sorted(stamps, reverse=True)


def test_new_runs_do_not_shift_later_pages(client, user_factory, project_factory, test_db):
    user = user_factory()
    project = project_factory(user["headers"])
    _seed(test_db, project["id"], prompts=2, per_prompt=3)
    first = client.get(f"/api/projects/{project['id']}/runs?limit=3", headers=user["headers"]).json()
    prompt_id = first["items"][0]["prompt_id"]
    test_db.add(models.PromptExecution(prompt_id=prompt_id, status="done", created_at=DAY + dt.timedelta(days=30)))
    test_db.commit()
    second = client.get(f"/api/projects/{project['id']}/runs?limit=3&cursor={first['next_cursor']}", headers=user["headers"]).json()
    assert not {r["id"] for r in first["items"]} & {r["id"] for r in second["items"]}
    assert len(first["items"]) + len(second["items"]) == 6


def test_filters_and_light_rows(client, user_factory, project_factory, test_db):
    user = user_factory()
    project = project_factory(user["headers"])
    made = _seed(test_db, project["id"])
    base = f"/api/projects/{project['id']}/runs"
    h = user["headers"]

    failed = client.get(f"{base}?status=failed", headers=h).json()["items"]
    assert [r["status"] for r in failed] == ["failed"]
    groq = client.get(f"{base}?model=GROQ: openai/gpt-oss-120b", headers=h).json()["items"]
    assert groq and all(r["model"].startswith("GROQ") for r in groq)
    one_prompt = client.get(f"{base}?prompt_id={made[0].prompt_id}", headers=h).json()["items"]
    assert len(one_prompt) == 3
    searched = client.get(f"{base}?q=number 1", headers=h).json()["items"]
    assert searched and all(r["prompt_text"] == "question number 1" for r in searched)

    one_day = client.get(f"{base}?date_from=2026-12-02&date_to=2026-12-02", headers=h).json()["items"]
    assert len(one_day) == 2 and all(r["created_at"].startswith("2026-12-02") for r in one_day)

    row = client.get(base, headers=h).json()["items"][0]
    assert set(row) >= {"id", "prompt_text", "status", "model", "mentioned"}
    assert "web_search_results" not in row and "raw_answer" not in row
    assert client.get(f"{base}?cursor=garbage", headers=h).status_code == 422


def test_stats_by_prompt_trend_and_sources(client, user_factory, project_factory, test_db):
    user = user_factory()
    project = project_factory(user["headers"])
    _seed(test_db, project["id"], prompts=2, per_prompt=3, mentioned_every=2)
    h = user["headers"]
    pid = project["id"]

    stats = client.get(f"/api/projects/{pid}/runs/stats", headers=h).json()
    assert stats["total"] == 6
    assert stats["by_status"] == {"done": 5, "failed": 1}
    assert stats["by_model"] == {"OR: nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free": 4, "GROQ: openai/gpt-oss-120b": 2}

    by_prompt = client.get(f"/api/projects/{pid}/runs/by-prompt", headers=h).json()
    assert [p["text"] for p in by_prompt] == ["question number 1", "question number 0"]
    assert by_prompt[1] == {**by_prompt[1], "runs": 3, "done": 2}
    # Runs 0..5 mention on even n: prompt 0 has n=0,2 (n=2 failed), prompt 1 has n=4
    assert by_prompt[1]["mentioned"] == 1 and by_prompt[0]["mentioned"] == 1

    trend = client.get(f"/api/projects/{pid}/visibility-trend", headers=h).json()
    assert [t["date"] for t in trend] == ["2026-12-01", "2026-12-02", "2026-12-03"]
    assert [t["total"] for t in trend] == [2, 2, 1]
    assert sum(t["mentioned"] for t in trend) == 2

    sources = client.get(f"/api/projects/{pid}/sources", headers=h).json()
    top = sources[0]
    assert top["url"] == "https://a.com/x" and top["retrieved"] == 6 and top["cited"] == 2
    assert len(sources) == 4


def test_execution_detail_and_isolation(client, user_factory, project_factory, test_db):
    owner, other = user_factory(), user_factory()
    project = project_factory(owner["headers"])
    made = _seed(test_db, project["id"], prompts=1, per_prompt=1)
    url = f"/api/executions/{made[0].id}"
    detail = client.get(url, headers=owner["headers"]).json()
    assert detail["prompt_text"] == "question number 0"
    assert len(detail["web_search_results"]) == 2
    assert client.get(url, headers=other["headers"]).status_code == 404
    assert client.get(f"/api/projects/{project['id']}/runs", headers=other["headers"]).status_code == 404
    assert client.get("/api/executions/999999", headers=owner["headers"]).status_code == 404


def test_old_results_endpoint_is_gone(client, user_factory, project_factory):
    user = user_factory()
    project = project_factory(user["headers"])
    assert client.get(f"/api/projects/{project['id']}/results", headers=user["headers"]).status_code == 405


def test_failed_answer_keeps_its_engine(client, user_factory, project_factory, monkeypatch):
    """The engine used to be saved only on success, so failed rows showed no engine."""
    import app.services.runner as runner

    def broken(*args, **kwargs):
        raise RuntimeError("provider down")

    monkeypatch.setattr(runner, "run_prompt", broken)
    user = user_factory()
    project = project_factory(user["headers"])
    prompt = client.post(f"/api/projects/{project['id']}/prompts", json={"text": "best crm"}, headers=user["headers"]).json()
    client.post(f"/api/prompts/{prompt['id']}/run-once?model=GM: gemini-flash-lite-latest", headers=user["headers"])
    rows = client.get(f"/api/projects/{project['id']}/runs", headers=user["headers"]).json()["items"]
    assert rows and rows[0]["status"] == "failed"
    assert rows[0]["model"] == "GM: gemini-flash-lite-latest"
