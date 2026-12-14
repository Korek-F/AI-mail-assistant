# Agent graph

Generated with `uv run python -m agent_project.graph`.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	agent(agent)
	tools(tools)
	review(review)
	retrieve(retrieve)
	assess(assess)
	__end__([<p>__end__</p>]):::last
	__start__ --> agent;
	agent -.-> __end__;
	agent -.-> tools;
	assess -.-> __end__;
	assess -.-> agent;
	assess -.-> retrieve;
	retrieve --> assess;
	review -.-> __end__;
	review -.-> agent;
	tools -.-> __end__;
	tools -.-> agent;
	tools -.-> retrieve;
	tools -.-> review;
	agent -.-> agent;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```
