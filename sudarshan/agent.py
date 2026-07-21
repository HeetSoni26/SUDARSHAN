"""Core single-agent tool-calling loop for Sudarshan."""

from __future__ import annotations

import json
from typing import Any, Callable

from .llm_handler import query_llm
from .skill_manager import get_tool_definitions, load_skills
from .skill_runner import SkillExecutionError, run_skill


DEFAULT_SYSTEM_PROMPT = """You are Sudarshan, a helpful AI assistant.
Use available skills when they are useful. If a skill fails, explain the issue
and continue with the best answer you can provide. Do not claim to have used a
skill unless you actually called it."""

TraceCallback = Callable[[dict[str, Any]], None]


def run_agent(
    user_message: str,
    history: list[dict[str, Any]] | None = None,
    system_prompt: str = DEFAULT_SYSTEM_PROMPT,
    allowed_skills: list[str] | set[str] | None = None,
    provider: str | None = None,
    model: str | None = None,
    context: dict[str, Any] | None = None,
    max_iterations: int = 15,
    return_trace: bool = False,
    trace_callback: TraceCallback | None = None,
    debug: bool = False,
    tools: list[dict[str, Any]] | None = None,
) -> str | dict[str, Any]:
    """Run one agent until it returns final text or reaches ``max_iterations``.

    Args:
        user_message: New user instruction.
        history: Prior chat messages in OpenAI-style ``role/content`` format.
        system_prompt: Agent-specific system prompt.
        allowed_skills: Optional allow-list of skill names (used only when
            ``tools`` is not provided explicitly).
        provider/model: Optional LLM override.
        context: Context passed to skills.
        max_iterations: Maximum tool-calling iterations before giving up.
        return_trace: Return ``{"content": ..., "trace": [...]}`` when true.
        trace_callback: Optional callback invoked for every skill call event.
        debug: When True, print intermediate steps to stdout.
        tools: Explicit tool definitions. When provided, skill loading is
            skipped and these tools are used directly.
    """

    trace: list[dict[str, Any]] = []
    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(_sanitize_history(history or []))
    messages.append({"role": "user", "content": user_message})

    # Use explicitly provided tools, or load from skill registry
    if tools is not None:
        final_tools = tools
    else:
        skills, _ = load_skills()
        final_tools = get_tool_definitions(skills, allowed_skills)

    if debug:
        available_tools = [t.get("function", {}).get("name") for t in final_tools]
        print(f"[agent] Starting agent loop with tools: {available_tools}")

    iteration = 0
    for _ in range(max_iterations):
        iteration += 1

        if debug:
            print(f"[agent] Iteration {iteration}/{max_iterations}")

        response = query_llm(
            messages, tools=final_tools, provider=provider, model=model
        )
        finish = response.get("finish_reason")

        if finish == "stop":
            content = response.get("content") or ""
            if debug:
                print(f"[agent] Finished with final answer at iteration {iteration}")
            return _final(content, trace, return_trace)

        if finish != "tool_calls":
            content = response.get("content") or "I couldn't complete the request."
            if debug:
                print(
                    f"[agent] Unexpected finish_reason '{finish}' at iteration {iteration}"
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
            skill_name = tool_call.get("name")
            args = tool_call.get("args") or {}
            event = {"type": "skill_call", "skill": skill_name, "args": args}

            if debug:
                print(f"[agent] Calling skill: {skill_name} with args: {args}")

            try:
                if not skill_name:
                    raise SkillExecutionError("Tool call missing skill name.")
                result = run_skill(skill_name, args, context=context)
            except Exception as exc:  # Keep agent loop alive on tool failures.
                result = {"status": "error", "error": str(exc)}
                if debug:
                    print(f"[agent] Skill '{skill_name}' failed: {exc}")

            event["result"] = result
            trace.append(event)
            if trace_callback:
                trace_callback(event)

            messages.append(
                {
                    "role": "tool",
                    "name": skill_name or "unknown_tool",
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

    # Exhausted all iterations without a final answer
    if debug:
        print(f"[agent] Reached max iterations ({max_iterations})")
    return _final(
        "I'm sorry, I needed too many steps to complete this request. Please try again.",
        trace,
        return_trace,
    )


def _sanitize_history(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep only chat history roles that should be sent back to the LLM."""

    clean: list[dict[str, Any]] = []
    for message in history:
        role = message.get("role")
        if role not in {"user", "assistant"}:
            continue
        clean.append({"role": role, "content": message.get("content", "")})
    return clean


def _final(
    content: str, trace: list[dict[str, Any]], return_trace: bool
) -> str | dict[str, Any]:
    if return_trace:
        return {"content": content, "trace": trace}
    return content
