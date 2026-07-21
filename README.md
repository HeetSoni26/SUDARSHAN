# Sudarshan

Sudarshan is a Streamlit multi-agent chat assistant that uses a supervisor
agent, specialist agents, and isolated JSON-over-stdin/stdout Python skills.

## Completed phases

- Phase 0: scaffold, dependencies, YAML config loader/saver.
- Phase 1: unified LLM handler for Gemini and Ollama.
- Phase 2: skill discovery, OpenAI-style tool definitions, subprocess skill runner, and `hello_world`.
- Phase 3: single-agent tool-calling loop and Streamlit chat UI.
- Phase 4: supervisor agent with specialist delegation configs.
- Phase 5: core skill set for files, code, research, security, and SVG generation.
- Phase 6: UI polish, skill management, setup script, Dockerfile, and documentation.

## Project layout

```text
app.py
config.yaml
requirements.txt
setup.sh
Dockerfile
agents/
skills/
sudarshan/
tests/
```

## Setup

```bash
sh setup.sh
```

Manual setup is also possible:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

For Gemini, set `GEMINI_API_KEY` or `GOOGLE_API_KEY`. For Ollama, run a local
Ollama server and choose an Ollama model in the UI or `config.yaml`.

## Run

```bash
streamlit run app.py
```

## Configuration

`config.yaml` controls the provider, default model, supervisor prompt, UI
debug preference, enabled/disabled skills, and configured specialist agents.

```yaml
llm:
  provider: "gemini"
  model: "gemini-1.5-flash"
supervisor:
  system_prompt: |
    You are Sudarshan's supervisor agent.
ui:
  show_trace: false
skills:
  enabled: ["*"]
  disabled: []
agents:
  - dev
  - security
  - research
  - creative
```

The sidebar can save runtime defaults, edit the supervisor prompt, disable
skills, hot-reload skills, and create custom skill skeletons.

## Built-in specialist agents

- `dev`: file inspection/editing, Python execution, git diff.
- `security`: lightweight code/prompt scanning.
- `research`: DuckDuckGo HTML search and Wikipedia lookup.
- `creative`: SVG generation and file writing.

## Built-in skills

- `hello_world`
- `list_dir`
- `read_file`
- `write_file`
- `run_code`
- `git_diff`
- `web_search`
- `wikipedia`
- `strix_scan`
- `prompt_leak_check`
- `generate_svg`

Skills are subprocesses. Sudarshan sends JSON to stdin:

```json
{"command": "run", "args": {"name": "World"}, "context": {}}
```

Skills return JSON on stdout:

```json
{"status": "ok", "output": "Hello, World!"}
```

## Add a skill

Use the sidebar's "Add skill skeleton" section, or create a folder under
`skills/` with:

```text
skills/my_skill/
  skill.yaml
  main.py
```

`skill.yaml`:

```yaml
name: my_skill
version: 1.0
description: My custom skill
category: custom
parameters:
  - name: input
    type: string
    required: false
    description: Optional input
entrypoint: main.py
```

## Safety notes

- Skills receive a minimal environment and do not receive API keys by default.
- File skills reject hidden paths and paths outside the project root.
- `run_code` uses a subprocess timeout, but it is not a full security sandbox.
- `strix_scan` and `prompt_leak_check` are heuristic checks, not replacements
  for professional security review.

## Validation

```bash
python tests/check_phase_0_2.py
python tests/check_phase_3_5.py
python tests/check_phase_6.py
python -m compileall sudarshan skills agents tests
```

## Docker

```bash
docker build -t sudarshan .
docker run --env-file .env -p 8501:8501 sudarshan
```

## Handoff

All planned phases are complete. Future work can focus on stronger sandboxing,
more LLM providers, richer skill permissions, persistent chat storage, and
production authentication.
