"""Rival spellings grouped into one rival, from the projects' own names and aliases."""
from fastapi.testclient import TestClient

from app.core.cache import app_cache
from app.main import app
from app.services.rivals import RivalGrouper, count_answers, display_names, name_key
from app.services.extraction import EXTRACTION_SYSTEM_PROMPT
from tests.test_visibility_score import _seed, _user

client = TestClient(app)

TVS_SPELLINGS = ["TVS", "TVS Motor", "TVS Motor Co.", "TVS Motor Company", "TVS iQube", "TVS iQube ST"]


def chetak():
    return RivalGrouper(
        ["Bajaj Chetak", "Chetak", "Bajaj Auto"],
        [("TVS iQube", ["iQube", "TVS", "TVS Motor"]), ("Ather", ["Ather Energy"])],
    )


class TestNameKey:
    def test_suffixes_and_punctuation_fold(self):
        assert name_key("TVS Motor Co.") == name_key("TVS Motor Company") == name_key(" tvs ") == "tvs"
        assert name_key("Hero MotoCorp Ltd") == "hero motocorp"

    def test_a_suffix_alone_is_kept(self):
        assert name_key("Motor") == "motor"
        assert name_key("Company") == "company"


class TestGrouping:
    def test_every_tvs_spelling_is_one_rival(self):
        g = chetak()
        assert {g.group(n) for n in TVS_SPELLINGS} == {"tvs iqube"}

    def test_own_brand_and_aliases_are_not_rivals(self):
        g = chetak()
        for n in ["Bajaj Chetak", "chetak", "Bajaj Auto Ltd", "Bajaj Chetak Premium"]:
            assert g.group(n) is None, n

    def test_other_names_of_a_tracked_brand_stay_apart(self):
        # "TVS Jupiter" is neither an alias of the iQube project nor contains "iQube".
        assert chetak().group("TVS Jupiter") == "tvs jupiter"

    def test_without_tracked_projects_only_suffixes_merge(self):
        g = RivalGrouper(["Bajaj Chetak"])
        assert g.group("TVS Motor Co.") == g.group("TVS") == "tvs"
        assert g.group("TVS iQube") == "tvs iqube"

    def test_alias_on_one_project_merges_rivals_on_another(self):
        before = RivalGrouper(["Chetak"], [("TVS iQube", [])])
        after = RivalGrouper(["Chetak"], [("TVS iQube", ["TVS"])])
        assert before.group("TVS Motor") == "tvs"
        assert after.group("TVS Motor") == "tvs iqube"

    def test_own_project_is_not_a_rival_of_itself(self):
        g = RivalGrouper(["TVS iQube", "TVS"], [("Bajaj Chetak", ["Chetak"])])
        assert g.group("TVS Motor Company") is None
        assert g.group("Chetak") == "bajaj chetak"

    def test_short_brand_names_do_not_swallow_others(self):
        g = RivalGrouper(["Acme"], [("LG", []), ("Ola", [])])
        assert g.group("LG Electronics") == "lg electronics"  # 2 letters: exact match only
        assert g.group("LG") == "lg"
        assert g.group("Ola Electric") == "ola"


class TestCounting:
    def test_an_answer_counts_once_per_rival(self):
        g = chetak()
        answers = [TVS_SPELLINGS, ["TVS Motor", "Ather"], ["Ather Energy", "Bajaj Chetak"], []]
        assert count_answers(answers, g) == {"tvs iqube": 2, "ather": 2}

    def test_tracked_project_name_is_shown(self):
        g = chetak()
        answers = [["TVS Motor"], ["TVS"], ["Ather Energy"], ["Ola Electric"], ["Ola Electric Mobility Ltd"]]
        shown = display_names(answers, g)
        assert shown["tvs iqube"] == "TVS iQube"
        assert shown["ather"] == "Ather"
        assert shown["ola electric mobility"] == "Ola Electric Mobility Ltd"
        assert shown["ola electric"] == "Ola Electric"


class TestClusterWithinProject:
    def answers(self):
        return [
            ["Bajaj", "Ola", "Hero"], ["Bajaj", "Ola Electric"], ["Bajaj Auto", "Hero MotoCorp"],
            ["Bajaj Chetak", "Ather Energy"], ["Ather", "Ather Rizta"], ["TVS Jupiter", "TVS"],
        ]

    def test_names_sharing_a_stem_are_one_rival_without_tracked_projects(self):
        g = RivalGrouper(["TVS iQube", "iQube"]).cluster(self.answers())
        counts = count_answers(self.answers(), g)
        assert counts == {"bajaj": 4, "ola": 2, "hero": 2, "ather": 2, "tvs jupiter": 1}  # "TVS" is the brand itself
        assert display_names(self.answers(), g)["bajaj"] == "Bajaj"

    def test_tracked_project_names_the_cluster(self):
        g = RivalGrouper(["Ather"], [("Bajaj Chetak", ["Chetak"]), ("TVS iQube", ["TVS"])]).cluster(self.answers())
        assert g.group("Bajaj") == g.group("Bajaj Auto") == "bajaj chetak"
        assert display_names(self.answers(), g)["bajaj chetak"] == "Bajaj Chetak"
        # "TVS" is the iQube project, so it isn't a stem that pulls in "TVS Jupiter".
        assert g.group("TVS") == "tvs iqube" and g.group("TVS Jupiter") == "tvs jupiter"

    def test_start_of_own_name_is_not_a_rival(self):
        g = RivalGrouper(["Bajaj Chetak"]).cluster(self.answers())
        assert g.group("Bajaj") is None
        assert g.group("Bajaj Auto") == "bajaj auto"

    def test_a_stem_does_not_join_two_tracked_projects(self):
        g = RivalGrouper(["Ather"], [("Hero Electric", []), ("Hero MotoCorp", [])])
        g.cluster([["Hero"], ["Hero Electric"], ["Hero MotoCorp"]])
        assert {g.group("Hero"), g.group("Hero Electric"), g.group("Hero MotoCorp")} == {"hero", "hero electric", "hero motocorp"}


def test_extraction_prompt_asks_for_short_names():
    text = EXTRACTION_SYSTEM_PROMPT.format(target_brand="Chetak")
    assert "Company" in text and "Co." in text


def test_competitors_page_groups_rivals_by_tracked_projects():
    headers = _user("rivals")
    mk = lambda body: client.post("/api/projects", json={"domain": [], "competitors": [], **body}, headers=headers).json()["id"]
    pid = mk({"brand_name": "Bajaj Chetak", "aliases": ["Chetak"]})
    mk({"brand_name": "TVS iQube", "aliases": ["iQube", "TVS", "TVS Motor"]})
    _seed(pid, [
        {"days_ago": 1, "mentioned": True, "rivals": ["TVS", "TVS iQube ST", "Ather"]},
        {"days_ago": 1, "mentioned": True, "rivals": ["TVS Motor Company"]},
        {"days_ago": 1, "mentioned": False, "rivals": ["TVS Motor Co.", "Chetak"]},
        {"days_ago": 1, "mentioned": False, "rivals": ["Ather Energy"]},
    ])
    app_cache.invalidate_prefix(f"project:{pid}")
    rows = client.get(f"/api/projects/{pid}/summary", headers=headers).json()["top_competitors"]
    assert [(r["brand"], r["count"]) for r in rows] == [("TVS iQube", 3), ("Ather", 2)]

    score = client.get(f"/api/projects/{pid}/visibility-score", headers=headers).json()
    assert [c["brand"] for c in score["competitors"]][:1] == ["TVS iQube"]


class TestLearnedGroups:
    names = [["Hero", "Hero Vida", "Vida"], ["Hero Electric", "Jupiter"], ["TVS Jupiter", "Simple One", "Simple Energy"]]

    def test_learned_groups_replace_the_code_rule_for_names_they_cover(self):
        learned = {
            "names": ["hero", "hero vida", "vida", "hero electric", "jupiter", "tvs jupiter", "simple one", "simple energy"],
            "groups": [["hero", "hero vida", "vida"], ["jupiter", "tvs jupiter"], ["simple one", "simple energy"]],
        }
        g = RivalGrouper(["Ather"]).cluster(self.names, learned)
        assert g.group("Vida") == g.group("Hero") == g.group("Hero Vida")
        assert g.group("Hero Electric") not in {g.group("Hero"), None}
        assert g.group("Jupiter") == g.group("TVS Jupiter")
        assert g.group("Simple One") == g.group("Simple Energy")

    def test_new_names_fall_back_to_the_code_rule(self):
        learned = {"names": ["hero", "hero electric"], "groups": []}
        g = RivalGrouper(["Ather"]).cluster([["Hero"], ["Hero Electric"], ["Hero Vida"]], learned)
        assert g.group("Hero Vida") == g.group("Hero")  # unseen: joins its stem
        assert g.group("Hero Electric") != g.group("Hero")  # seen and kept apart

    def test_learned_groups_never_join_two_tracked_projects(self):
        learned = {"names": ["tvs iqube", "bajaj chetak"], "groups": [["tvs iqube", "bajaj chetak"]]}
        g = RivalGrouper(["Ather"], [("TVS iQube", []), ("Bajaj Chetak", [])])
        g.cluster([["TVS iQube", "Bajaj Chetak"]], learned)
        assert g.group("TVS iQube") != g.group("Bajaj Chetak")


def _rival_project(rows):
    headers = _user("learn")
    pid = client.post("/api/projects", json={"brand_name": "Ather", "domain": [], "aliases": [], "competitors": []}, headers=headers).json()["id"]
    _seed(pid, rows)
    return pid, headers


def test_refresh_stores_groups_once_and_the_page_uses_them():
    from app import models
    from app.db import SessionLocal
    from app.services import rivals

    pid, headers = _rival_project([
        {"days_ago": 1, "mentioned": True, "rivals": ["Hero", "Vida"]},
        {"days_ago": 1, "mentioned": True, "rivals": ["Hero Electric", "Hero Vida"]},
    ])
    calls = []

    def fake(brand, names):
        calls.append(names)
        return [["Hero", "Vida", "Hero Vida", "Not given"], ["Hero Electric"]]

    db = SessionLocal()
    try:
        project = db.get(models.Project, pid)
        assert rivals.refresh_learned_groups(db, project, ask=fake) is True
        assert rivals.refresh_learned_groups(db, project, ask=fake) is False  # nothing new
        assert len(calls) == 1 and calls[0][0] == "Hero"
        assert rivals.load_learned(db, pid)["groups"] == [["hero", "vida", "hero vida"]]
    finally:
        db.close()
    app_cache.invalidate_prefix(f"project:{pid}")
    rows = client.get(f"/api/projects/{pid}/summary", headers=headers).json()["top_competitors"]
    assert sorted((r["brand"], r["count"]) for r in rows) == [("Hero", 2), ("Hero Electric", 1)]


def test_a_failed_model_call_keeps_the_code_rule():
    from app import models
    from app.db import SessionLocal
    from app.services import rivals

    pid, headers = _rival_project([{"days_ago": 1, "mentioned": True, "rivals": ["Hero", "Hero Electric", "Vida"]}])

    def broken(brand, names):
        raise TimeoutError("model down")

    db = SessionLocal()
    try:
        assert rivals.refresh_learned_groups(db, db.get(models.Project, pid), ask=broken) is False
        assert rivals.load_learned(db, pid) is None
    finally:
        db.close()
    app_cache.invalidate_prefix(f"project:{pid}")
    rows = client.get(f"/api/projects/{pid}/summary", headers=headers).json()["top_competitors"]
    assert sorted((r["brand"], r["count"]) for r in rows) == [("Hero", 1), ("Vida", 1)]
