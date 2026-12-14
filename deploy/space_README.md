---
title: Dateline
emoji: 📰
colorFrom: blue
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
short_description: News answers with their path and sources, on HydraDB
---

# Dateline

Ask a question across 609 news reports and get the answer with the path it took through the
graph: publishers, reports in time order, and the people and companies that link them.

Built on [HydraDB](https://github.com/hydra-db/hydradb) with
[SelfGraph](https://github.com/hydra-db/selfgraph). Code, benchmark and stored answers:
https://github.com/samay-hash/Dateline

This Space runs a HydraDB node and the web app in one container. Set `ANTHROPIC_API_KEY` as
a Space secret.
