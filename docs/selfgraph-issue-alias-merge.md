Title: Bug: default resolver merges unrelated entities that share a generic alias such as "the company"

### What happens

With the default resolver, two entities that both list a descriptive alias such as "the
company", "the case" or "the laptop" are merged as an `alias` match at confidence 0.95. LLM
extraction returns such aliases often, because the text refers to the entity that way, so the
second company ever called "the company" is folded into the first, and so is every later one.
The surviving node keeps the first name, collects the others as aliases, and takes over every
relation of the absorbed entities.

On a 609-article news graph (MultiHop-RAG, about 18,600 entities):

- `organization:alameda-research` ended with 96 aliases, among them Uber, Boeing, Tesla, HP,
  Rogers Communications and Proton.
- `event:amazon-antitrust-lawsuit` took in 47 other lawsuits through "the case" and "the lawsuit".
- `product:13-inch-macbook-pro` took in the 14 and 16 inch models through "the laptop".

Expected: Uber and Boeing stay separate entities. An alias with no proper word (a determiner
plus a common noun, or a lone common noun) should not be enough on its own to merge two
entities.

### How to reproduce

No real model is needed: this scripted client returns what a model typically returns.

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
        print("aliases:", (await graph.entities.get("organization:alameda-research")).aliases)


asyncio.run(main())
```

Output, against a local HydraDB node:

```text
a1 [('organization:alameda-research', 'Alameda Research')] []
a2 [('organization:alameda-research', 'Alameda Research')] ['entity_merged']
a3 [('organization:alameda-research', 'Alameda Research')] ['entity_merged']
None
aliases: ['Alameda', 'the company', 'Uber', 'Uber Technologies', 'Boeing']
```

### Which SDK

Python

### Version or commit

selfgraph 0.3.0 from PyPI. Not run on main. Read at main 0387561: the alias signal in
`DefaultResolver._scorer` (`src/selfgraph/resolution.py`) still fires on any shared folded form,
and the entity prompt in `src/selfgraph/extraction/prompts.py` still asks for "any entity
`aliases`" with no guidance on descriptions.

### Anything else

One possible direction: in the default tier, skip an alias as a match key when no capitalised
or numeric word is left after dropping determiners and generic nouns. It can still be stored
for display. The entity prompt could also ask the model to leave descriptions out of `aliases`.

Teams that share a nickname ("Giants" for the New York Giants and the GWS Giants) merge the
same way but need more than this rule; that is probably a separate issue.
