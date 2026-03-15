# FlowAgent

A YAML-driven multi-agent workflow engine — describe your automation scenario in plain YAML,
and let FlowAgent execute it with parallel DAG scheduling, conditional branching, and hot-reload.

## Features

- **YAML-driven workflows** — declare agents, steps, and dependencies in a single `workflow.yaml`
- **Multiple agent types** — `llm` (OpenAI), `rule` (safe expression evaluation), `notify` (HTTP webhook)
- **DAG parallel execution** — topological scheduling with configurable `max_concurrency`
- **Conditional branching** — skip steps at runtime via `condition:` expressions
- **Hot-reload** — edit `workflow.yaml` while `flowagent dev` is running; changes apply instantly
- **Natural language generation** — `flowagent new` scaffolds a project from a plain-text description
- **Structured observability** — every run produces a `run.jsonl` audit trail and Rich console output

## Installation

```bash
pip install flowagent
```

For development dependencies (pytest, ruff, mypy):

```bash
pip install "flowagent[dev]"
```

## Quick Start

Create a minimal `workflow.yaml`:

```yaml
name: hello_world
max_concurrency: 4

steps:
  - id: greet
    agent: llm
    prompt: "Say hello in one sentence."
    config:
      model: gpt-4o-mini
```

Run it:

```bash
flowagent run workflow.yaml
```

Expected output:

```
[✓] greet  0.85s  Hello! How can I assist you today?
```

## CLI Commands

| Command | Description |
|---------|-------------|
| `flowagent run <workflow.yaml>` | Execute a workflow; exits with code 1 if any step fails |
| `flowagent validate <workflow.yaml>` | Validate YAML schema without running agents |
| `flowagent new "<description>"` | Generate a new project scaffold from a natural-language description |
| `flowagent dev <workflow.yaml>` | Run with hot-reload — file changes trigger automatic re-execution |

### Examples

```bash
# Run the anti-scam detection example
flowagent run examples/anti_scam/workflow.yaml

# Validate without executing
flowagent validate workflow.yaml

# Generate a new project
flowagent new "summarize news articles and send a daily digest"

# Development mode with hot-reload
flowagent dev workflow.yaml
```

## Workflow YAML Reference

```yaml
name: my_workflow        # required
max_concurrency: 4       # optional, default 4
reflect: false           # optional, enable ReflectorAgent post-hook

steps:
  - id: step_a           # unique step identifier
    agent: llm           # llm | rule | notify
    depends_on: []       # list of step ids this step waits for
    condition: "True"    # optional boolean expression
    timeout_secs: 30     # optional per-step timeout
    on_failure: warn     # warn | fail (default: fail)

    # llm agent fields
    prompt: "Your prompt with {{ state.step_a.output }} templating"
    config:
      model: gpt-4o-mini

    # rule agent fields
    rules:
      - condition: "score > 0.8"
        output: "high_risk"

    # notify agent fields
    url: "https://hooks.example.com/notify"
    payload:
      text: "{{ state.step_a.output }}"
```

## License

MIT — see [LICENSE](LICENSE) for details.
