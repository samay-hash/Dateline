"""The news graph: its ontology and the SelfGraph handle on HydraDB.

Shape of the graph
    (Article)-[PUBLISHED_BY]->(Publisher)
    (Article)-[PUBLISHED_ON]->(Day)
    (Article)-[MENTIONS]->(Person | Organization | Team | Product | Event | Place | Work)
    (entity)-[any extracted relation]->(entity)          e.g. Sam Altman -[CEO_OF]-> OpenAI
and, written by SelfGraph for every article it reads,
    (Source)-[HAS_VERSION]->(SourceVersion)-[HAS_CHUNK]->(Chunk)   the quotable passages

The publisher, day and article nodes come from the corpus metadata. Everything else is
extracted from the article text by SelfGraph.
"""

from __future__ import annotations

from selfgraph import HydraDBStore, LLMConfig, SelfGraph

from . import config

SCHEMA = {
    "entities": [
        {"name": "Publisher", "synonyms": ["outlet", "publication", "news site", "newspaper"]},
        {"name": "Article", "synonyms": ["report", "story", "piece", "coverage"]},
        {"name": "Day", "synonyms": ["date"]},
        {"name": "Person"},
        {"name": "Organization", "aliases": ["Company"], "synonyms": ["firm", "startup", "agency", "league", "court"]},
        {"name": "Team", "synonyms": ["club", "franchise", "squad"]},
        {"name": "Product", "synonyms": ["device", "app", "service", "model", "platform", "game"]},
        {"name": "Event", "synonyms": ["trial", "match", "launch", "lawsuit", "tournament", "deal"]},
        {"name": "Place", "aliases": ["Location"]},
        {"name": "Work", "synonyms": ["film", "show", "album", "book", "series"]},
    ],
    "relations": [
        {"type": "PUBLISHED_BY", "from": {"types": ["Article"], "max_count": 1}, "to": {"types": ["Publisher"]}},
        {"type": "PUBLISHED_ON", "from": {"types": ["Article"], "max_count": 1}, "to": {"types": ["Day"]}},
        {"type": "MENTIONS", "from": {"types": ["Article"]}},
    ],
}

INSTRUCTIONS = {
    "entities": (
        "The text is a news article. Extract the named people, organizations (companies, agencies, courts, "
        "leagues), sports teams, products (devices, apps, services, AI models, games), events (trials, matches, "
        "launches, lawsuits, deals), places, and creative works it is about. Use each entity's full canonical "
        "name as `name` (for example 'Sam Bankman-Fried', not 'Bankman-Fried' or 'SBF') and list the shorter "
        "forms the text uses as `aliases`. Use only these types: Person, Organization, Team, Product, Event, "
        "Place, Work. Skip generic nouns, dates, amounts and job titles."
    ),
    "relations": (
        "State the concrete facts the article reports between the extracted entities, with a short "
        "UPPER_SNAKE_CASE verb as the type (for example CEO_OF, FOUNDED, ACQUIRED, SUED, CHARGED_WITH, "
        "PLAYS_FOR, DEFEATED, LAUNCHED, INVESTED_IN, PARTNERED_WITH, COMPETES_WITH). Use the entities' full "
        "canonical names as endpoints."
    ),
}

# SelfGraph can also extract agent "preferences" and "decisions". News text has neither.
LLM_TASKS = {"preferences": {"enabled": False}, "decisions": {"enabled": False}}


def open_graph(*, llm: bool = False, namespace: str | None = None, concurrency: int = 4) -> SelfGraph:
    """A SelfGraph over the self-hosted HydraDB node. Use as `async with open_graph() as graph:`."""
    store = HydraDBStore(config.HYDRADB_URI, auth=("neo4j", config.hydradb_token()))
    kwargs: dict = {"namespace": namespace or config.NAMESPACE, "schema": SCHEMA}
    if llm:
        kwargs.update(
            llm=LLMConfig(provider="anthropic", model=config.MODEL, concurrency=concurrency),
            llm_tasks=LLM_TASKS,
            instructions=INSTRUCTIONS,
        )
    else:
        kwargs["extraction"] = "regex"
    return SelfGraph(store=store, **kwargs)
