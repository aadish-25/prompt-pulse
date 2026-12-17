"""One rule for which rival names in answers are the same rival.

Answers spell a rival many ways: "TVS", "TVS Motor", "TVS Motor Company",
"TVS iQube ST". These all count as one rival when

* they differ only by a company suffix ("Motor", "Motors", "Co.", "Company",
  "Inc", "Ltd" ...), or
* they name another project the same owner tracks: the project's brand name or
  one of its aliases, or a longer name that contains that project's brand name
  as whole words ("TVS iQube ST" contains "iQube"). That project's brand name is
  then how the rival is shown, so aliases added on one project merge rivals on
  the others.

Within one project's own rival list, a name also joins a longer name that starts
with all of its words: "Bajaj", "Bajaj Auto" and "Bajaj Chetak" are one rival,
and so are "Ola" and "Ola Electric". The row is shown under a tracked project's
name if one is in it, otherwise under the spelling answers used most. This
needs no project for the rival (see cluster()).

A name that is the project's own brand or one of its aliases, by the same rule,
is not a rival at all; nor is a name that is the start of the brand's name
("Bajaj" on the Bajaj Chetak project). There are no brand lists in here: everything comes from
the projects' own names and aliases.
"""
from __future__ import annotations

import os
import re
from typing import Iterable

# Company words that don't change which brand a name is. Only stripped from the end.
_SUFFIXES = {
    "motor", "motors", "co", "company", "corp", "corporation", "inc", "incorporated",
    "ltd", "limited", "pvt", "private", "llc", "plc", "gmbh",
}
# Containment needs a name this long, so a short alias can't swallow other names.
_MIN_CONTAIN_LEN = 3


def _words(name: str) -> list[str]:
    return re.sub(r"[^\w]+", " ", (name or "").casefold()).split()


def name_key(name: str) -> str:
    """Case, spacing and punctuation folded, trailing company suffixes dropped.
    "TVS Motor Co." -> "tvs"; "Motor" alone stays "motor"."""
    words = _words(name)
    while len(words) > 1 and words[-1] in _SUFFIXES:
        words.pop()
    return " ".join(words)


def _starts_with(longer: str, stem: str) -> bool:
    """True when longer begins with all of stem's words and has more."""
    return len(stem.replace(" ", "")) >= _MIN_CONTAIN_LEN and longer.startswith(stem + " ")


def _contains(haystack: str, needle: str) -> bool:
    """Whole-word containment of one key in another."""
    return len(needle.replace(" ", "")) >= _MIN_CONTAIN_LEN and f" {needle} " in f" {haystack} "


class RivalGrouper:
    """Decides, for a rival name in an answer, which rival it is.

    own_names: the project's brand name first, then its aliases.
    tracked: other projects of the same owner, as (brand name, aliases) pairs.
    """

    def __init__(self, own_names: Iterable[str] = (), tracked: Iterable[tuple[str, Iterable[str]]] = ()):
        own = [n for n in own_names if n and n.strip()]
        self._own_keys = {name_key(n) for n in own} - {""}
        self._own_brand = name_key(own[0]) if own else ""
        self._exact: dict[str, str] = {}  # name key -> group key
        self._brands: list[tuple[str, str]] = []  # (brand key, group key), longest first
        self._display: dict[str, str] = {}  # group key -> shown name
        for brand, aliases in tracked:
            group = name_key(brand)
            if not group or group in self._own_keys:
                continue
            self._display.setdefault(group, brand.strip())
            self._brands.append((group, group))
            for n in [brand, *(aliases or [])]:
                k = name_key(n) if isinstance(n, str) else ""
                if k and k not in self._own_keys:
                    self._exact.setdefault(k, group)
        self._brands.sort(key=lambda b: -len(b[0]))
        self._merge: dict[str, str] = {}  # group key -> cluster key, from cluster()

    def is_own(self, name: str) -> bool:
        k = name_key(name)
        if not k or not self._own_brand:
            return bool(k) and k in self._own_keys
        return k in self._own_keys or _contains(k, self._own_brand) or _starts_with(self._own_brand, k)

    def cluster(self, answer_rivals: Iterable[Iterable[str]], learned: dict | None = None) -> "RivalGrouper":
        """Join the names of one project's rival list that are the same rival.

        learned is what the model decided for this project ({"names": [...],
        "groups": [[...], ...]}, all name keys, see refresh_learned_groups). Names it
        has seen are grouped as it said. Names it hasn't seen (or all names, when
        there is nothing learned) use the code rule: a name joins the longest
        other name whose words it starts with ("bajaj auto" -> "bajaj").
        A group never joins two tracked projects. It is keyed by its tracked
        project if it has one, else by its shortest name. Returns self."""
        self._merge = {}
        keys = sorted(
            {self._base(n) for names in answer_rivals for n in (names or [])} - {None},
            key=lambda k: (len(k.split()), k),
        )
        parent = {k: k for k in keys}

        def find(k):
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        def union(x, y):
            rx, ry = find(x), find(y)
            if rx != ry:
                parent[max(rx, ry, key=lambda k: (len(k.split()), k))] = min(rx, ry, key=lambda k: (len(k.split()), k))

        seen = set((learned or {}).get("names") or [])
        present = set(keys)
        for grp in (learned or {}).get("groups") or []:
            members = [k for k in grp if k in present]
            for k in members[1:]:
                union(members[0], k)
        for k in keys:
            if k in seen:
                continue
            # The longest name it starts with: "hero electric optima" joins "hero electric",
            # which the model may have kept apart from "hero".
            stem = next((r for r in reversed(keys) if r != k and _starts_with(k, r)), None)
            if stem:
                union(stem, k)

        members: dict[str, list[str]] = {}
        for k in keys:
            members.setdefault(find(k), []).append(k)
        for r, ks in members.items():
            tracked = [k for k in ks if k in self._display]
            if len(tracked) > 1:
                continue  # two tracked projects stay apart
            target = tracked[0] if tracked else r
            for k in ks:
                self._merge[k] = target
        return self

    def base_keys(self, answer_rivals: Iterable[Iterable[str]]) -> dict[str, dict[str, int]]:
        """Group key before clustering -> spellings and how often answers used them."""
        out: dict[str, dict[str, int]] = {}
        for names in answer_rivals:
            for n in names or []:
                k = self._base(n)
                if k:
                    out.setdefault(k, {})
                    out[k][n.strip()] = out[k].get(n.strip(), 0) + 1
        return out

    def _base(self, name: str) -> str | None:
        """Group key before clustering."""
        if not isinstance(name, str):
            return None
        k = name_key(name)
        if not k or self.is_own(name):
            return None
        if k in self._exact:
            return self._exact[k]
        for brand, group in self._brands:
            if _contains(k, brand):
                return group
        return k

    def group(self, name: str) -> str | None:
        """The rival's group key, or None when the name is the project itself or empty."""
        k = self._base(name)
        return self._merge.get(k, k) if k else None

    def tracked_display(self, group: str) -> str | None:
        """The tracked project's brand name when the group is one, else None."""
        return self._display.get(group)


def count_answers(answer_rivals: Iterable[Iterable[str]], grouper: RivalGrouper) -> dict[str, int]:
    """Answers naming each rival group; an answer counts once per group."""
    counts: dict[str, int] = {}
    for names in answer_rivals:
        for g in {grouper.group(n) for n in (names or [])} - {None}:
            counts[g] = counts.get(g, 0) + 1
    return counts


def display_names(answer_rivals: Iterable[Iterable[str]], grouper: RivalGrouper, preferred: Iterable[str] = ()) -> dict[str, str]:
    """Group key -> how to show it: a tracked project's brand name, else a spelling the
    project itself lists (preferred), else the spelling the answers used most."""
    seen: dict[str, dict[str, int]] = {}
    for names in answer_rivals:
        for n in names or []:
            g = grouper.group(n)
            if g:
                spellings = seen.setdefault(g, {})
                spellings[n.strip()] = spellings.get(n.strip(), 0) + 1
    shown = {g: max(v.items(), key=lambda kv: (kv[1], -len(kv[0])))[0] for g, v in seen.items()}
    for n in preferred or []:
        g = grouper.group(n) if isinstance(n, str) else None
        if g:
            shown[g] = n.strip()
    for g in shown:
        tracked = grouper.tracked_display(g)
        if tracked:
            shown[g] = tracked
    return shown


def grouper_for(db, project) -> RivalGrouper:
    """The grouper for a project: its own names, and every other project of its owner."""
    from app import models  # local import: keeps this module free of the DB for tests

    own = [project.brand_name, *(project.aliases or [])]
    tracked: list[tuple[str, list[str]]] = []
    if project.owner_id is not None:
        for brand, aliases in (
            db.query(models.Project.brand_name, models.Project.aliases)
            .filter(models.Project.owner_id == project.owner_id, models.Project.id != project.id)
            .all()
        ):
            if brand:
                tracked.append((brand, [a for a in (aliases or []) if isinstance(a, str)]))
    return RivalGrouper(own, tracked)


# ── Learned groups ───────────────────────────────────────────────────────────
# A model reads a project's distinct rival names once and groups the ones that are
# the same company or its products ("Vida" with "Hero Vida", "Jupiter" with
# "TVS Jupiter") while keeping different companies apart. This runs after a
# tracking cycle finishes, only when names it hasn't seen appear, and never on a
# page load. Its result is stored per project; when it is missing or the call
# fails, the code rule above is used alone.

LEARNED_KEY = "rival_groups:{project_id}"
MAX_NAMES = 150

# Not the answer-analysis model: grouping must not spend the daily allowance that
# every answer's analysis needs. Falls back to the free pool when spent.
GROUPING_MODEL = os.environ.get("RIVAL_GROUPING_MODEL", "GM: gemini-3-flash-preview")

GROUPING_PROMPT = (
    "These are names an AI answer gave as competitors of {brand}. For each name, give "
    "the company that makes it or that it is.\n"
    "- A product, model or sub-brand belongs to its maker, even when its name doesn't "
    "show the maker.\n"
    "- Names that start with the same word are not the same company by default. Many "
    "unrelated companies share a word: Hero Electric and Hero MotoCorp are two "
    "different companies. Join two names only when you know they are the same company.\n"
    "- A short name that could mean more than one company belongs to the one it most "
    "likely means in answers about {brand}.\n"
    "- Write each company name the same way every time. Use the names exactly as given. "
    "Answer from what you know; don't explain.\n"
    "Reply as JSON, one entry per company: "
    "{{\"companies\": [{{\"company\": company, \"names\": [name, ...]}}, ...]}}"
)


def project_rival_lists(db, project) -> list[list[str]]:
    """Every done answer's rival list for a project."""
    from app import models

    rows = (
        db.query(models.ExecutionAnalysis.other_brands)
        .join(models.PromptExecution, models.PromptExecution.id == models.ExecutionAnalysis.execution_id)
        .join(models.Prompt, models.Prompt.id == models.PromptExecution.prompt_id)
        .filter(models.Prompt.project_id == project.id, models.PromptExecution.status == "done")
        .all()
    )
    return [[c for c in (others or []) if isinstance(c, str)] for (others,) in rows]


def load_learned(db, project_id: int) -> dict | None:
    from app import models

    row = db.get(models.SystemState, LEARNED_KEY.format(project_id=project_id))
    return row.value if row and isinstance(row.value, dict) else None


def ask_model(brand: str, names: list[str], *, model: str | None = None, prompt: str | None = None, trace: list | None = None) -> list[list[str]]:
    """The given names grouped by the company the model says each one is.
    Names it leaves out are not in any group. Raises when every model fails.
    trace, if given, gets the model's (name, company) pairs."""
    from pydantic import BaseModel

    from app.config import resolve_llm, server_key_pool

    from app.core.model_health import call_with_fallback
    from app.services.structured_output import structured_completion

    class Company(BaseModel):
        company: str
        names: list[str]

    class Companies(BaseModel):
        companies: list[Company]

    model = model or GROUPING_MODEL
    client, _clean = resolve_llm(model)
    if not (client.api_key or server_key_pool(model)):
        raise RuntimeError("no server key for the grouping model")
    messages = [
        {"role": "system", "content": (prompt or GROUPING_PROMPT).format(brand=brand)},
        {"role": "user", "content": "\n".join(names)},
    ]
    result, used = call_with_fallback(
        model,
        None,
        lambda candidate, client, clean_model: structured_completion(
            client=client, model=clean_model, messages=messages, response_model=Companies,
            max_tokens=8000, raw_model=candidate,
        ),
    )
    if trace is not None:
        trace.append(used)
        trace.extend((n, c.company) for c in result.companies for n in c.names)
    by_company: dict[str, list[str]] = {}
    for c in result.companies:
        if name_key(c.company):
            by_company.setdefault(name_key(c.company), []).extend(n for n in c.names if n.strip())
    return list(by_company.values())


def refresh_learned_groups(db, project, *, force: bool = False, ask=None, store: bool = True):
    """Ask the model to group the project's rival names if it hasn't seen them all.
    Returns True when new groups were stored (with store=False: the groups it
    would store, unsaved). Never raises."""
    from datetime import datetime, timezone

    from app import models
    from app.logger import logger

    try:
        grouper = grouper_for(db, project)
        spellings = grouper.base_keys(project_rival_lists(db, project))
        if len(spellings) < 2:
            return False
        stored = load_learned(db, project.id) or {}
        if not force and set(spellings) <= set(stored.get("asked") or []):
            return False
        # Most-mentioned first; each key shown by its tracked name or its commonest spelling.
        keys = sorted(spellings, key=lambda k: -sum(spellings[k].values()))[:MAX_NAMES]
        shown = {
            k: grouper.tracked_display(k) or max(spellings[k].items(), key=lambda kv: kv[1])[0]
            for k in keys
        }
        by_name = {name_key(v): k for k, v in shown.items()}
        raw = (ask or ask_model)(project.brand_name, [shown[k] for k in keys])
        groups, used = [], set()
        for grp in raw or []:
            ks = []
            for n in grp if isinstance(grp, list) else []:
                k = by_name.get(name_key(n)) if isinstance(n, str) else None
                if k and k not in used:
                    ks.append(k)
                    used.add(k)
            groups.append(ks)
        # "names" are those the model placed; the rest keep the code rule.
        value = {"asked": sorted(spellings), "names": sorted(used), "groups": [g for g in groups if len(g) > 1], "at": datetime.now(timezone.utc).isoformat()}
        if not store:
            return value
        key = LEARNED_KEY.format(project_id=project.id)
        row = db.get(models.SystemState, key)
        if row is None:
            db.add(models.SystemState(key=key, value=value))
        else:
            row.value = value
        db.commit()
        logger.info(f"[RIVALS] Project #{project.id}: {len(value['groups'])} groups, {len(used)} of {len(keys)} names placed")
        return True
    except Exception as exc:  # noqa: BLE001 - grouping must never break a run
        db.rollback()
        logger.warning(f"[RIVALS] Project #{project.id}: grouping skipped ({type(exc).__name__}: {str(exc)[:200]})")
        return False


def for_project(db, project, answer_rivals: list[list[str]]) -> RivalGrouper:
    """The grouper a page uses: the project's names, tracked projects, learned groups."""
    return grouper_for(db, project).cluster(answer_rivals, load_learned(db, project.id))
