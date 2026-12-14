"""Which surface forms are specific enough to identify an entity.

LLM extraction lists the ways an article refers to an entity, including bare descriptions
such as "the company" or "the club". SelfGraph's default resolver matches entities on those
aliases too, so unrelated companies that are each called "the company" somewhere can end up
as one node. We therefore trust a name or alias only when it carries a proper word: one that
is capitalised (or numeric) and is not a generic noun.
"""

from __future__ import annotations

import re

_WORD = re.compile(r"[A-Za-z0-9][\w'’.&-]*")
GENERIC = frozenset(
    """the a an company companies agency club team group platform firm case lawsuit trial government court league
    app service model site game show film book city country state bank startup organization organisation university
    department ministry board committee report study deal agreement conflict war election event conference product
    device phone laptop car plan program programme project bill law act administration association authority
    council commission corporation inc ltd llc co season series tournament championship match fight race
    president ceo minister judge coach player players fans users customers
    he she him her his hers they them their it its we our you your location friend""".split()
)


def is_proper(name: str) -> bool:
    """True when the name holds a capitalised or numeric word that is not a generic noun."""
    name = name.strip()
    if len(name) < 3:
        return False
    return any((w[0].isupper() or w[0].isdigit()) and w.lower().strip(".") not in GENERIC for w in _WORD.findall(name))


def occurrences(text: str, names: list[str]) -> int:
    """How often any of the proper names occurs in the text as whole words, case-sensitively."""
    total = 0
    for name in dict.fromkeys(n.strip() for n in names):
        if is_proper(name):
            total += len(re.findall(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", text))
    return total
