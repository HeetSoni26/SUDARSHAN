"""Unified LLM provider interface for Sudarshan.

Supported MVP providers:
- Gemini via ``google-generativeai``
- Ollama via ``ollama``

The public function ``query_llm`` returns one normalized response shape:

{
    "role": "assistant",
    "content": "text or None",
    "tool_calls": [{"name": "...", "args": {...}}],
    "finish_reason": "stop" | "tool_calls"
}
"""

from __future__ import annotations

import json
import os
from typing import Any

from .config import load_config


UnifiedResponse = dict[str, Any]


def query_llm(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    provider: str | None = None,
    model: str | None = None,
) -> UnifiedResponse:
    """Query the configured LLM provider and normalize its response."""

    config = load_config()
    llm_config = config.get("llm", {})
    provider = provider or llm_config.get("provider")
    model = model or llm_config.get("model")

    if not provider:
        raise ValueError("No LLM provider configured.")
    if not model:
        raise ValueError("No LLM model configured.")

    provider = provider.lower()
    if provider == "gemini":
        return _query_gemini(messages, tools, model)
    if provider == "ollama":
        return _query_ollama(messages, tools, model)
    raise ValueError(f"Unsupported provider: {provider}")


# ---------------------------------------------------------------------------
# Gemini provider
# ---------------------------------------------------------------------------


def _query_gemini(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    model: str,
) -> UnifiedResponse:
    """Query Gemini and normalize text/function-call responses.

    Handles multi-turn conversations with function calling by properly
    converting OpenAI-style messages to Gemini's Content/Part format,
    including function_call and function_response parts.
    """

    try:
        import google.generativeai as genai
        from google.ai import generativelanguage as glm
    except ImportError as exc:
        raise ImportError(
            "google-generativeai is required for the Gemini provider. "
            "Install dependencies with: pip install -r requirements.txt"
        ) from exc

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("Set GEMINI_API_KEY or GOOGLE_API_KEY before using Gemini.")
    genai.configure(api_key=api_key)

    system_instruction, contents = _messages_to_gemini_contents(messages, glm)
    generation_tools = _openai_tools_to_gemini_tools(tools)

    gemini_model = genai.GenerativeModel(
        model_name=model,
        system_instruction=system_instruction or None,
        tools=generation_tools or None,
    )
    response = gemini_model.generate_content(contents)

    # Parse response for function calls and text
    tool_calls: list[dict[str, Any]] = []
    text_parts: list[str] = []

    for candidate in getattr(response, "candidates", []) or []:
        content_obj = getattr(candidate, "content", None)
        for part in getattr(content_obj, "parts", []) or []:
            function_call = getattr(part, "function_call", None)
            if function_call and getattr(function_call, "name", None):
                tool_calls.append(
                    {
                        "name": function_call.name,
                        "args": _gemini_args_to_dict(function_call.args),
                    }
                )
                continue
            text = getattr(part, "text", None)
            if text:
                text_parts.append(text)

    if tool_calls:
        return {
            "role": "assistant",
            "content": "\n".join(text_parts) or None,
            "tool_calls": tool_calls,
            "finish_reason": "tool_calls",
        }

    content = "\n".join(text_parts).strip()
    if not content:
        try:
            content = response.text or ""
        except Exception:
            content = ""

    return {
        "role": "assistant",
        "content": content,
        "tool_calls": [],
        "finish_reason": "stop",
    }


def _messages_to_gemini_contents(
    messages: list[dict[str, Any]],
    glm: Any = None,
) -> tuple[str, list[Any]]:
    """Convert OpenAI-style messages into Gemini Content objects.

    Properly handles multi-turn function calling by:
    - Extracting system messages into a system_instruction string.
    - Converting ``assistant`` messages with ``tool_calls`` into model-role
      Content objects containing FunctionCall parts.
    - Grouping consecutive ``tool`` messages into a single user-role Content
      object containing FunctionResponse parts.

    Args:
        messages: OpenAI-style message list with roles system/user/assistant/tool.
        glm: The ``google.ai.generativelanguage`` module. If not provided,
             it will be imported internally.

    Returns:
        A tuple of ``(system_instruction, contents)`` where ``contents`` is a
        list of ``glm.Content`` objects.
    """

    if glm is None:
        try:
            from google.ai import generativelanguage as glm
        except ImportError:
            raise ImportError(
                "google-generativeai is required for Gemini function calling. "
                "Install with: pip install google-generativeai"
            )

    system_parts: list[str] = []
    contents: list[Any] = []
    i = 0

    while i < len(messages):
        msg = messages[i]
        role = msg.get("role")
        content = msg.get("content")

        # --- System messages → system_instruction ---
        if role == "system":
            if content:
                system_parts.append(str(content))
            i += 1
            continue

        # --- User messages → user Content with text Part ---
        if role == "user":
            contents.append(
                glm.Content(
                    role="user",
                    parts=[glm.Part(text=str(content or ""))],
                )
            )
            i += 1
            continue

        # --- Assistant messages → model Content ---
        if role == "assistant":
            tool_calls = msg.get("tool_calls") or []
            parts: list[Any] = []

            if tool_calls:
                # Build FunctionCall parts for each tool call
                for tc in tool_calls:
                    fc_name = tc.get("name", "")
                    fc_args = tc.get("args") or {}
                    if not isinstance(fc_args, dict):
                        fc_args = {}
                    parts.append(
                        glm.Part(
                            function_call=glm.FunctionCall(
                                name=fc_name,
                                args=fc_args,
                            )
                        )
                    )
            else:
                # Plain text response from the model
                parts.append(glm.Part(text=str(content or "")))

            contents.append(glm.Content(role="model", parts=parts))
            i += 1
            continue

        # --- Tool messages → group consecutive tools into one user Content ---
        if role == "tool":
            response_parts: list[Any] = []
            while i < len(messages) and messages[i].get("role") == "tool":
                tool_msg = messages[i]
                tool_name = tool_msg.get("name", "unknown")
                tool_content = tool_msg.get("content", "")

                # Parse the JSON content from the skill execution result
                try:
                    response_dict = json.loads(tool_content) if tool_content else {}
                except (json.JSONDecodeError, TypeError):
                    response_dict = {"output": str(tool_content)}

                if not isinstance(response_dict, dict):
                    response_dict = {"output": str(response_dict)}

                response_parts.append(
                    glm.Part(
                        function_response=glm.FunctionResponse(
                            name=tool_name,
                            response=response_dict,
                        )
                    )
                )
                i += 1

            contents.append(glm.Content(role="user", parts=response_parts))
            continue

        # Unknown role – skip
        i += 1

    # Gemini requires at least one content entry
    if not contents:
        contents.append(glm.Content(role="user", parts=[glm.Part(text="")]))

    return "\n\n".join(system_parts), contents


# ---------------------------------------------------------------------------
# Ollama provider (unchanged)
# ---------------------------------------------------------------------------


def _query_ollama(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    model: str,
) -> UnifiedResponse:
    """Query Ollama and normalize text/function-call responses."""

    try:
        import ollama
    except ImportError as exc:
        raise ImportError(
            "ollama is required for the Ollama provider. "
            "Install dependencies with: pip install -r requirements.txt"
        ) from exc

    response = ollama.chat(
        model=model,
        messages=_messages_to_ollama_messages(messages),
        tools=tools or None,
    )

    message = (
        response.get("message", {}) if isinstance(response, dict) else response.message
    )
    content = _object_get(message, "content") or ""
    raw_tool_calls = _object_get(message, "tool_calls") or []

    tool_calls: list[dict[str, Any]] = []
    for raw_call in raw_tool_calls:
        function = _object_get(raw_call, "function") or raw_call
        name = _object_get(function, "name")
        args = _ensure_dict(
            _object_get(function, "arguments") or _object_get(function, "args") or {}
        )
        if name:
            tool_calls.append({"name": name, "args": args})

    if tool_calls:
        return {
            "role": "assistant",
            "content": content or None,
            "tool_calls": tool_calls,
            "finish_reason": "tool_calls",
        }

    return {
        "role": "assistant",
        "content": content,
        "tool_calls": [],
        "finish_reason": "stop",
    }


def _messages_to_ollama_messages(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Keep only fields accepted by Ollama chat."""

    ollama_messages: list[dict[str, Any]] = []
    for message in messages:
        role = message.get("role")
        content = message.get("content")
        if role in {"system", "user", "assistant", "tool"}:
            ollama_messages.append(
                {"role": role, "content": "" if content is None else str(content)}
            )
    return ollama_messages


# ---------------------------------------------------------------------------
# Tool conversion helpers
# ---------------------------------------------------------------------------


def _openai_tools_to_gemini_tools(
    tools: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Convert OpenAI-style tool definitions into Gemini function declarations."""

    if not tools:
        return []

    function_declarations: list[dict[str, Any]] = []
    for tool in tools:
        function = tool.get("function", tool)
        if not function.get("name"):
            continue
        declaration = {
            "name": function["name"],
            "description": function.get("description", ""),
            "parameters": _clean_schema_for_gemini(
                function.get("parameters", {"type": "object", "properties": {}})
            ),
        }
        function_declarations.append(declaration)

    return (
        [{"function_declarations": function_declarations}]
        if function_declarations
        else []
    )


def _gemini_args_to_dict(args: Any) -> dict[str, Any]:
    """Best-effort conversion of Gemini function-call args to a plain dict."""

    if args is None:
        return {}
    if isinstance(args, dict):
        return dict(args)
    try:
        return dict(args)
    except Exception:
        pass
    if hasattr(args, "items"):
        return {key: value for key, value in args.items()}
    return {}


def _ensure_dict(value: Any) -> dict[str, Any]:
    """Return dict values from provider argument payloads."""

    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    try:
        return dict(value)
    except Exception:
        return {}


def _clean_schema_for_gemini(schema: Any) -> Any:
    """Remove JSON Schema fields that Gemini function declarations may reject."""

    if isinstance(schema, dict):
        return {
            key: _clean_schema_for_gemini(value)
            for key, value in schema.items()
            if key not in {"additionalProperties", "$schema"}
        }
    if isinstance(schema, list):
        return [_clean_schema_for_gemini(item) for item in schema]
    return schema


def _object_get(obj: Any, key: str, default: Any = None) -> Any:
    """Read a key/attribute from dict-like or object-like provider responses."""

    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)
