# Org Atlas

A system that maps how work actually gets done across an organization into a knowledge graph, then uses that graph to say what AI can automate, at what cost, and at what risk.

**Status:** design. No code yet.

## How it works

1. **Seed** a graph of roles, tasks, systems, artifacts and decisions from existing records (event logs, access lists, org chart, SOPs).
2. **Ask** people short swipe-style questions, mostly yes or no, to confirm what the records suggest and fill the gaps. Each answer writes one thing to the graph, and the graph picks the next question.
3. **Score** every task for automation potential, cost and risk, and roll tasks up to roles.
4. **Recommend** in 1-3-1 form: one problem, three options, one recommendation.
5. **Verify** against event logs, two-sided confirmation of handoffs, and a shadow pilot before drawing conclusions.

## Reading the notes

This repository is an [Obsidian](https://obsidian.md) vault. Open the folder as a vault and start at `Home.md`. The notes are plain Markdown and also read fine on GitHub, though `[[wikilinks]]` only resolve in Obsidian.

| Folder | Contents |
| --- | --- |
| `00 Brief` | The original idea and the build prompt |
| `01 Design` | Graph model, question feed, seed data |
| `02 Analysis` | Automation scoring, cost model, risk, 1-3-1 template |
| `03 Validation` | Definition of done |
| `04 Pilot` | The first process to prove it on |
| `05 Log` | Decisions and open questions |

## Data

This repository holds only the design. No organization's records or answers are stored here.

## License

GPL-3.0. See `LICENSE`.
