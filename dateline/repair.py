"""Undo wrong entity merges in the saved extractions, with the article text as evidence.

SelfGraph's default resolver merges two entities that share any alias. In a news archive the
aliases an LLM returns are often shared ("the company", "Smith", "Giants"), so by the end of
the first build Uber, Boeing and Tesla were one node with Alameda Research, Andre Swift was
Taylor Swift, and so on (hydra-db/selfgraph#1467). The saved extraction of each article names
the entity each mention was merged into, not the one the article was about.

The article text still says which name was meant. For every saved entity this module works
out which of its names are really other entities, and for every article which of those the
text names:

- A name is the entity's own when it shares all its words with the canonical name, in either
  direction ("Uber", "Uber Technologies Inc." for "Uber Technologies"), or is its acronym.
- Any other name is foreign. A foreign name is another entity when it mostly appears in
  articles that never give the canonical name, or when it is a person with the same surname
  and a different first name. Otherwise it is a nickname or a description and stays.
- In an article, an entity is present only if the text gives one of its names, and a short
  name that also fits a present foreign entity ("Swift" beside "Andre Swift") does not count.

No model is called. `python -m dateline.repair` prints what the repair changes.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache

from selfgraph.ids import entity_id

from . import config
from .data import Article, load_articles
from .names import GENERIC, is_proper

EXTRACTION_DIR = config.EXTRACTION_DIR
STRUCTURAL_TYPES = {"article", "day", "thing", "publisher"}
_WORD = re.compile(r"[^\W_]+")
_STOP = frozenset("the a an of and for in on at to de la le el inc corp corporation co ltd llc plc mr mrs ms dr sir".split())


def _plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


@lru_cache(maxsize=1 << 17)
def tokens(form: str) -> frozenset[str]:
    """The words that identify a name: lowercase, no accents, no possessive, no filler or generic nouns."""
    words = (w.lower() for w in _WORD.findall(re.sub(r"['’]s\b", "", _plain(form))))
    return frozenset(w for w in words if w not in _STOP and w not in GENERIC)


@lru_cache(maxsize=1 << 17)
def compatible(form: str, name: str) -> bool:
    """True when `form` can be another way of writing `name`."""
    a, b = tokens(form), tokens(name)
    if not a or not b:
        return a == b or not a
    if a <= b or b <= a:
        return True
    letters = re.sub(r"[^A-Za-z]", "", _plain(form))
    initials = "".join(w[0] for w in _WORD.findall(_plain(name)) if w.lower() not in _STOP)
    return len(letters) >= 2 and letters.isupper() and letters == initials.upper()


def _first(form: str) -> str:
    return next((w.lower() for w in _WORD.findall(_plain(form)) if w.lower() not in _STOP and w.lower() not in GENERIC), "")


def _last(form: str) -> str:
    words = [w.lower() for w in _WORD.findall(_plain(form))]
    return words[-1] if words else ""


def _strong(kind: str, head: str, forms: list[str]) -> list[str]:
    """The names that prove an entity is meant.

    A surname or a team nickname alone ("Singer", "Giants") is shared by many people and teams,
    so for those only a full name counts. A company's short name ("Uber") is its own.
    """
    if kind.lower() in ("person", "team") and len(tokens(head)) >= 2:
        return [f for f in forms if len(tokens(f)) >= 2]
    return forms


def fold(form: str) -> str:
    return " ".join(w.lower() for w in _WORD.findall(_plain(form)))


@lru_cache(maxsize=1 << 17)
def _pattern(form: str) -> re.Pattern:
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(form) + r"(?![A-Za-z0-9])")


def occurs(form: str, text: str) -> bool:
    return form in text and _pattern(form).search(text) is not None


def _name_like(form: str) -> bool:
    """Every identifying word is capitalised, numeric or camel-cased: a name, not a description."""
    words = [w for w in _WORD.findall(_plain(form)) if w.lower() not in _STOP and w.lower() not in GENERIC]
    return bool(words) and all(w[0].isupper() or w[0].isdigit() or any(c.isupper() for c in w) for w in words)


def _clusters(kind: str, foreign: list[str]) -> dict[str, list[str]]:
    """Group the names that are not the entity's own into the entities they may be: head name -> names.

    A company, product, place, event or work is known by its short name, so "Uber" leads and
    "Uber Technologies" joins it. A person or a team is known by the full name, and a surname
    or nickname joins every full name that holds it. A description that is not itself a name
    ("what was then Twitter", "Inter Miami have") never leads; it joins the name it shares most with.
    """
    full_name = kind.lower() in ("person", "team")
    strict = kind.lower() in ("person", "team", "organization", "place")
    single = [f for f in foreign if len(tokens(f)) < 2]
    multi = [f for f in foreign if len(tokens(f)) >= 2]
    heads: dict[str, list[str]] = {}
    loose: list[str] = []
    if not full_name:
        for form in single:
            if tokens(form) and _name_like(form):
                heads.setdefault(re.sub(r"['’]s?$", "", form), []).append(form)
            else:
                loose.append(form)
    for form in multi:
        if strict and not _name_like(form):
            loose.append(form)
            continue
        home = None
        if not full_name:
            home = next((h for h in heads if len(tokens(h)) == 1 and tokens(h) <= tokens(form)), None)
        home = home or next((h for h in heads if len(tokens(h)) >= 2 and compatible(form, h)), None)
        heads.setdefault(home or form, []).append(form)
    if full_name:
        for form in single:
            homes = [h for h in heads if tokens(form) and tokens(form) <= tokens(h)]
            for home in homes or [form]:
                heads.setdefault(home, []).append(form)
    for form in loose:
        home = max(heads, key=lambda h: len(tokens(h) & tokens(form)), default=None)
        if home is not None and tokens(home) & tokens(form):
            heads[home].append(form)
    return heads


@dataclass
class Plan:
    """What one saved entity really holds: its own names, and the other entities merged into it."""

    id: str
    type: str
    name: str
    own: list[str] = field(default_factory=list)
    others: dict[str, list[str]] = field(default_factory=dict)  # the other entity's name -> its names


def _plans(saved: dict[str, dict], texts: dict[str, str]) -> dict[str, Plan]:
    final: dict[str, dict] = {}
    listed: dict[str, list[str]] = defaultdict(list)
    for article, record in saved.items():
        for entity in record["entities"]:
            if entity["type"].lower() in STRUCTURAL_TYPES:
                continue
            listed[entity["id"]].append(article)
            if entity["id"] not in final or len(entity.get("aliases", [])) > len(final[entity["id"]].get("aliases", [])):
                final[entity["id"]] = entity
    plans: dict[str, Plan] = {}
    for eid, entity in final.items():
        name, kind = entity["name"], entity["type"]
        proper = [f for f in dict.fromkeys([name, *entity.get("aliases", [])]) if is_proper(f)]
        plan = Plan(eid, kind, name, own=[f for f in proper if compatible(f, name)] or [name])
        foreign = [f for f in proper if not compatible(f, name)]
        heads = _clusters(kind, foreign)
        pages = [texts[a] for a in dict.fromkeys(listed[eid])] if heads else []
        own = list(plan.own)
        for head, forms in heads.items():
            strong = _strong(kind, head, forms)
            seen = [page for page in pages if any(occurs(f, page) for f in strong)]
            mine = [f for f in own if not (tokens(f) and tokens(f) <= tokens(head))]
            together = sum(any(occurs(f, page) for f in mine) for page in seen)
            namesake = (
                kind.lower() == "person"
                and len(tokens(head)) >= 2
                and len(tokens(name)) >= 2
                and _last(head) == _last(name)
            )
            if seen and (namesake or together / len(seen) < 0.5):
                # A person or a team is called by the full name, in the spelling the articles use most.
                pool = [f for f in strong if tokens(f) == tokens(head)] or [head]
                used = {f: sum(occurs(f, page) for page in seen) for f in pool}
                best = max(pool, key=lambda f: (used[f], not re.search(r"['’]s?$", f), f == head, f))
                plan.others[best] = forms
            elif seen:
                plan.own.extend(f for f in forms if f not in plan.own)
        plans[eid] = plan
    return plans


def repair(saved: dict[str, dict], articles: dict[str, Article]) -> dict[str, dict]:
    """The saved extractions with every entity given back its own identity.

    @param saved: article id -> {"entities": [...], "relations": [...]} as extracted.
    @param articles: article id -> Article.
    @return: the same shape. Each entity gains "forms", the names the article text gives it;
        "aliases" holds only names no other entity uses, so the graph cannot merge them again.
    """
    texts = {a: articles[a].title + "\n" + articles[a].body for a in saved}
    plans = _plans(saved, texts)
    out: dict[str, dict] = {}
    for article, record in saved.items():
        text = texts[article]
        entities: dict[str, dict] = {}
        became: dict[str, list[str]] = defaultdict(list)

        def add(eid: str, kind: str, name: str, forms: list[str], source: str) -> None:
            entity = entities.setdefault(eid, {"id": eid, "type": kind, "name": name, "forms": []})
            entity["forms"].extend(f for f in forms if f not in entity["forms"])
            if eid not in became[source]:
                became[source].append(eid)

        for entity in record["entities"]:
            if entity["type"].lower() in STRUCTURAL_TYPES:
                entities.setdefault(entity["id"], dict(entity))
                became[entity["id"]].append(entity["id"])
                continue
            plan = plans[entity["id"]]
            others = {}
            for head, forms in plan.others.items():
                found = [f for f in forms if occurs(f, text)]
                if any(f in found for f in _strong(plan.type, head, forms)):
                    others[head] = found
            own = [f for f in plan.own if occurs(f, text)]
            explained = [f for f in own if any(tokens(f) and tokens(f) <= tokens(h) for h in others)]
            if len(own) > len(explained) or (not own and not plan.others):
                add(plan.id, plan.type, plan.name, own, entity["id"])
            for head, found in others.items():
                short = [f for f in explained if tokens(f) <= tokens(head)]
                add(entity_id(plan.type, head), plan.type, head, [head, *found, *short], entity["id"])
        relations, seen = [], set()
        for relation in record["relations"]:
            ends = [became.get(relation["from_entity"], []), became.get(relation["to_entity"], [])]
            if len(ends[0]) != 1 or len(ends[1]) != 1 or ends[0] == ends[1]:
                continue  # an endpoint the text does not name, or one that stood for several entities
            fixed = {**relation, "from_entity": ends[0][0], "to_entity": ends[1][0]}
            key = (fixed["from_entity"], fixed["type"], fixed["to_entity"])
            if key not in seen:
                seen.add(key)
                relations.append(fixed)
        out[article] = {"article_id": article, "entities": list(entities.values()), "relations": relations}

    # A name two entities share would merge them again, so only unshared names are stored as aliases.
    owners: dict[str, set[str]] = defaultdict(set)
    for record in out.values():
        for entity in record["entities"]:
            for form in [entity["name"], *entity.get("forms", [])]:
                owners[fold(form)].add(entity["id"])
    for record in out.values():
        for entity in record["entities"]:
            if "forms" in entity:
                entity["forms"] = [f for f in entity["forms"] if f != entity["name"]]
                entity["aliases"] = [f for f in entity["forms"] if len(owners[fold(f)]) == 1]
    return out


def load_saved() -> dict[str, dict]:
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(EXTRACTION_DIR.glob("*.json"))}


def load_repaired() -> dict[str, dict]:
    return repair(load_saved(), {a.id: a for a in load_articles()})


def main() -> None:
    saved = load_saved()
    fixed = load_repaired()
    before = {e["id"] for r in saved.values() for e in r["entities"] if e["type"].lower() not in STRUCTURAL_TYPES}
    after = {e["id"] for r in fixed.values() for e in r["entities"] if e["type"].lower() not in STRUCTURAL_TYPES}
    moved = Counter()
    for article, record in saved.items():
        kept = {e["id"] for e in fixed[article]["entities"]}
        for entity in record["entities"]:
            if entity["type"].lower() not in STRUCTURAL_TYPES and entity["id"] not in kept:
                moved[entity["id"]] += 1
    print(f"entities: {len(before):,} before, {len(after):,} after ({len(after - before):,} given back their own node)")
    print(f"mentions moved off the entity they were merged into: {sum(moved.values()):,} in {len(moved):,} entities")
    print(f"relations: {sum(len(r['relations']) for r in saved.values()):,} before, {sum(len(r['relations']) for r in fixed.values()):,} after")
    for eid, n in moved.most_common(12):
        print(f"  {eid}: {n} mentions were another entity")


if __name__ == "__main__":
    main()
