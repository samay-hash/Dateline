# Bug: default entity resolution merges unrelated entities that share a generic alias such as "the company"

Draft of an issue for [hydra-db/selfgraph](https://github.com/hydra-db/selfgraph). Found while building
a 609-article news graph for the Prove It hackathon. SelfGraph 0.3.0, Python, `HydraDBStore`,
LLM extraction, `resolution: default`.

## What happens

An LLM asked for an entity's aliases lists every way the text refers to it, including bare
descriptions: "the company", "the club", "the case". The default resolver treats each alias as
a match key, so the second company that is ever called "the company" is merged into the first
one (`entity_merged`, alias, confidence 0.95). The node keeps the first name and collects the
others as aliases.

On MultiHop-RAG (609 news articles, 18,589 extracted entities):

- `organization:alameda-research` ended with 96 aliases, among them Uber, Boeing, Tesla, HP,
  Rogers Communications, The Epoch Times, ExpressVPN and Proton.
- `event:amazon-antitrust-lawsuit` took in 47 other lawsuits through "the case" and "the lawsuit".
- `product:13-inch-macbook-pro` took in the 14 and 16 inch models through "the laptop".
- Sports teams that share a nickname became one team: New York Giants with GWS Giants, Detroit
  Lions with Brisbane Lions, Arizona Cardinals with the Diamondbacks.

Every relation and source count of the absorbed entities moves to the wrong node, so
`neighbors`, `find_path` and `retrieve` return facts about one company for a question about
another.

## Reproduce

No real LLM is needed. This scripted client returns what a model typically returns.

```python
import asyncio
from selfgraph import HydraDBStore, SelfGraph


class Scripted:
    replies = {
        "Alameda": [{"type": "Organization", "name": "Alameda Research", "aliases": ["Alameda", "the company"]}],
        "Uber": [{"type": "Organization", "name": "Uber Technologies", "aliases": ["Uber", "the company"]}],
        "Boeing": [{"type": "Organization", "name": "Boeing", "aliases": ["the company"]}],
    }

    async def generate(self, *, system, user, output):
        field = next(iter(output.model_fields))
        if field == "entities":
            for key, reply in self.replies.items():
                if key in user:
                    return output.model_validate({"entities": reply})
        return output.model_validate({field: []})


async def main():
    store = HydraDBStore("bolt://127.0.0.1:7687", auth=("neo4j", "<token>"))
    tasks = {"preferences": {"enabled": False}, "decisions": {"enabled": False}}
    async with SelfGraph(store=store, namespace="repro", llm=Scripted(), llm_tasks=tasks) as graph:
        for source, text in [
            ("a1", "Alameda Research lost billions. The company was run by Caroline Ellison."),
            ("a2", "Uber Technologies raised prices. The company cited driver pay."),
            ("a3", "Boeing delayed deliveries. The company blamed suppliers."),
        ]:
            result = await graph.insert.text(text, source_id=source)
            print(source, [(e.id, e.name) for e in result.entities], [w.code for w in result.warnings])
        print(await graph.entities.get("organization:uber-technologies"))


asyncio.run(main())
```

Output:

```text
a1 [('organization:alameda-research', 'Alameda Research')] []
a2 [('organization:alameda-research', 'Alameda Research')] ['entity_merged']
a3 [('organization:alameda-research', 'Alameda Research')] ['entity_merged']
None
```

`organization:alameda-research` now has the aliases `Alameda`, `the company`, `Uber`,
`Uber Technologies` and `Boeing`.

## Expected

Uber and Boeing stay their own entities. An alias that is a determiner plus a common noun, or
a lone common noun, should not be enough to merge two entities.

## A possible fix

In the `default` resolution tier, do not use an alias as a match key when it has no proper
word: no capitalised or numeric token left after dropping determiners and generic nouns. Such
an alias can still be stored for display. The built-in entity prompt could also ask the model
to leave descriptions out of `aliases`.

The check we use to work around it on the read side is `dateline/names.py::is_proper` in this
repository. It is about 15 lines and has no dependencies.

Nickname collisions ("Giants") need more than this rule, for example a type-and-context check
before an alias-only merge, and are probably a separate issue.
