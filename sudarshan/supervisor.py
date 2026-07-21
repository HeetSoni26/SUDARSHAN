"""Multi-agent supervisor orchestration for Sudarshan."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from .agent import run_agent
from .config import load_config
from .llm_handler import query_llm
from .skill_manager import PROJECT_ROOT


AGENTS_DIR = PROJECT_ROOT / "agents"

SUPERVISOR_SYSTEM_PROMPT = """You are Sudarshan's supervisor agent.
Your job is to plan the user's task, delegate specialist work to the right
agent using delegate_to_agent, and then combine specialist results into a
concise final answer.

Available specialist agents:
- dev: Expert developer for code inspection, editing, testing, and file operations.
- security: Application security reviewer for vulnerability scanning and prompt leak checks.
- research: Research specialist for web searches and encyclopedia lookups.
- creative: Creative specialist for generating visual artifacts and SVGs.

Guidelines:
- Break complex tasks into sub-tasks and delegate each to the appropriate specialist.
- Provide complete context in the instruction for each delegation.
- After receiving results from specialists, synthesize them into a clear final answer.
- Do NOT pretend to inspect files, run code, browse, or scan security yourself.
  Always delegate to the appropriate specialist agent.
- For simple greetings or general questions, respond directly without delegation."""


def load_agent_configs(
    agents_dir: str | Path = AGENTS_DIR,
) -> dict[str, dict[str, Any]]:
    """Load specialist agent YAML files keyed by agent name."""

    root = Path(agents_dir)
    configs: dict[str, dict[str, Any]] = {}
    if not root.exists():
        return configs

    for path in sorted(root.glob("*.yaml")):
        with path.open("r", encoding="utf-8") as file:
            config = yaml.safe_load(file) or {}
        name = config.get("name") or path.stem
        config["name"] = name
        configs[name] = config
    return configs


def get_delegate_tool_definition(
    agent_configs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Return the supervisor's delegate_to_agent tool definition."""

    agent_names = sorted(agent_configs)
    return {
        "type": "function",
        "function": {
            "name": "delegate_to_agent",
            "description": (
                "Delegate a sub-task to a specialist agent. Use this when a task "
                "requires specific expertise (e.g., coding, security, research, creative)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "agent_name": {
                        "type": "string",
                        "description": (
                            "Name of the specialist agent (e.g., 'dev', 'security', "
                            "'research', 'creative')."
                        ),
                        "enum": agent_names
                        or ["dev", "security", "creative", "research"],
                    },
                    "instruction": {
                        "type": "string",
                        "description": (
                            "The exact instruction for the specialist agent, "
                            "with all necessary context."
                        ),
                    },
                },
                "required": ["agent_name", "instruction"],
                "additionalProperties": False,
            },
        },
    }


def delegate_to_agent(
    agent_name: str,
    instruction: str,
    provider: str | None = None,
    model: str | None = None,
    context: dict[str, Any] | None = None,
    return_trace: bool = False,
    debug: bool = False,
) -> str | dict[str, Any]:
    """Run a specialist agent with its configured prompt and allowed skills."""

    agent_configs = load_agent_configs()
    config = agent_configs.get(agent_name)
    if not config:
        available = ", ".join(sorted(agent_configs)) or "none"
        result = (
            f"Unknown specialist agent '{agent_name}'. Available agents: {available}."
        )
        return {"content": result, "trace": []} if return_trace else result

    if debug:
        allowed = config.get("allowed_skills", [])
        print(f"[supervisor] Delegating to '{agent_name}' agent with skills: {allowed}")

    response = run_agent(
        instruction,
        history=None,
        system_prompt=config.get(
            "system_prompt", f"You are the {agent_name} specialist."
        ),
        allowed_skills=config.get("allowed_skills", []),
        provider=provider,
        model=model,
        context=context,
        return_trace=return_trace,
        debug=debug,
    )
    return response


def run_supervisor(
    user_message: str,
    history: list[dict[str, Any]] | None = None,
    provider: str | None = None,
    model: str | None = None,
    context: dict[str, Any] | None = None,
    system_prompt: str | None = None,
    max_turns: int = 8,
    return_trace: bool = False,
    debug: bool = False,
) -> str | dict[str, Any]:
    """Run the supervisor agent with the delegate_to_agent tool.

    The supervisor plans the user's task, delegates sub-tasks to specialist
    agents via the delegate_to_agent tool, and synthesizes results into a
    final answer.

    Args:
        user_message: The user's instruction.
        history: Prior chat messages in OpenAI-style format.
        provider/model: Optional LLM override.
        context: Context passed to specialist agents.
        system_prompt: Override the default supervisor system prompt.
        max_turns: Maximum supervisor turns before giving up.
        return_trace: Return ``{"content": ..., "trace": [...]}`` when true.
        debug: When True, print intermediate steps to stdout.
    """

    agent_configs = load_agent_configs()
    tools = [get_delegate_tool_definition(agent_configs)]
    messages = [
        {"role": "system", "content": system_prompt or _configured_supervisor_prompt()}
    ]
    messages.extend(_sanitize_history(history or []))
    messages.append({"role": "user", "content": user_message})
    trace: list[dict[str, Any]] = []

    if debug:
        available_agents = sorted(agent_configs)
        print(f"[supervisor] Starting with agents: {available_agents}")

    for turn in range(max_turns):
        if debug:
            print(f"[supervisor] Turn {turn + 1}/{max_turns}")

        response = query_llm(messages, tools=tools, provider=provider, model=model)
        finish = response.get("finish_reason")

        if finish == "stop":
            content = response.get("content") or ""
            if debug:
                print(f"[supervisor] Finished with final answer at turn {turn + 1}")
            return _final(content, trace, return_trace)

        if finish != "tool_calls":
            content = response.get("content") or "I couldn't complete the request."
            if debug:
                print(
                    f"[supervisor] Unexpected finish_reason '{finish}' at turn {turn + 1}"
                )
            return _final(content, trace, return_trace)

        tool_calls = response.get("tool_calls") or []
        messages.append(
            {
                "role": "assistant",
                "content": response.get("content"),
                "tool_calls": tool_calls,
            }
        )

        for tool_call in tool_calls:
            name = tool_call.get("name")
            args = tool_call.get("args") or {}
            event = {"type": "delegation", "tool": name, "args": args}

            if debug:
                print(f"[supervisor] Tool call: {name} with args: {args}")

            if name != "delegate_to_agent":
                result: dict[str, Any] = {
                    "status": "error",
                    "error": f"Unsupported supervisor tool: {name}",
                }
            else:
                specialist_response = delegate_to_agent(
                    args.get("agent_name", ""),
                    args.get("instruction", ""),
                    provider=provider,
                    model=model,
                    context=context,
                    return_trace=True,
                    debug=debug,
                )
                specialist_content = (
                    specialist_response.get("content", "")
                    if isinstance(specialist_response, dict)
                    else specialist_response
                )
                specialist_trace = (
                    specialist_response.get("trace", [])
                    if isinstance(specialist_response, dict)
                    else []
                )
                result = {
                    "status": "ok",
                    "output": specialist_content,
                    "trace": specialist_trace,
                }

                if debug:
                    print(
                        f"[supervisor] Delegation to '{args.get('agent_name')}' "
                        f"returned: {specialist_content[:200]}..."
                    )

            event["result"] = result
            trace.append(event)
            messages.append(
                {
                    "role": "tool",
                    "name": "delegate_to_agent",
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

    if debug:
        print(f"[supervisor] Reached max turns ({max_turns})")
    return _final(
        "I reached the maximum number of supervisor turns before completing the request.",
        trace,
        return_trace,
    )


def _sanitize_history(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clean: list[dict[str, Any]] = []
    for message in history:
        role = message.get("role")
        if role in {"user", "assistant"}:
            clean.append({"role": role, "content": message.get("content", "")})
    return clean


def _final(
    content: str, trace: list[dict[str, Any]], return_trace: bool
) -> str | dict[str, Any]:
    if return_trace:
        return {"content": content, "trace": trace}
    return content


def _configured_supervisor_prompt() -> str:
    try:
        config = load_config()
    except FileNotFoundError:
        return SUPERVISOR_SYSTEM_PROMPT
    return config.get("supervisor", {}).get("system_prompt") or SUPERVISOR_SYSTEM_PROMPT
