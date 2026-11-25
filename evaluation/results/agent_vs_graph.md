# Single agent versus investigation graph

Model of the agent arm: none (graph only). Hypotheses were written before the first run: `evaluation/experiment_targets.py`.

| Dataset | Explained alerts | Graph accuracy |
|---|---|---|
| dev | 15 | 100% |
| heldout | 16 | 100% |

Graph arm only: no AI was used. Run without --graph-only to compare it with an agent.

Limits: one model, a small sample, a single run of each alert. A language model is not repeatable, so a gap of a few points is noise.
