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

A name that is the project's own brand or one of its aliases, by the same rule,
is not a rival at all. There are no brand lists in here: everything comes from
the projects' own names and aliases.
"""
from __future__ import annotations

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

    def is_own(self, name: str) -> bool:
        k = name_key(name)
        return bool(k) and (k in self._own_keys or (bool(self._own_brand) and _contains(k, self._own_brand)))

    def group(self, name: str) -> str | None:
        """The rival's group key, or None when the name is the project itself or empty."""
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
