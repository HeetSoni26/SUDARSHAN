"""JSON-over-stdin/stdout skill subprocess runner."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

from .skill_manager import DEFAULT_SKILLS_DIR, PROJECT_ROOT, load_skills


class SkillExecutionError(RuntimeError):
    """Raised when a skill cannot be executed successfully."""


def run_skill(
    skill_name: str,
    args: dict[str, Any],
    context: dict[str, Any] | None = None,
    skills_dir: str | Path = DEFAULT_SKILLS_DIR,
    timeout: int = 30,
) -> dict[str, Any]:
    """Run a skill subprocess using the Sudarshan JSON protocol."""

    skills, skill_paths = load_skills(skills_dir)
    skill_dir = skill_paths.get(skill_name)
    if skill_dir is None:
        available = ", ".join(skill["name"] for skill in skills) or "none"
        raise SkillExecutionError(f"Unknown skill '{skill_name}'. Available skills: {available}")

    manifest_path = skill_dir / "skill.yaml"
    with manifest_path.open("r", encoding="utf-8") as file:
        manifest = yaml.safe_load(file) or {}

    entrypoint = skill_dir / manifest.get("entrypoint", "")
    if not entrypoint.exists():
        raise SkillExecutionError(f"Skill entrypoint not found: {entrypoint}")

    safe_context = {
        "project_root": str(PROJECT_ROOT),
        "skills_dir": str(Path(skills_dir).resolve()),
    }
    if context:
        safe_context.update(context)

    payload = {
        "command": manifest.get("default_command", "run"),
        "args": args or {},
        "context": safe_context,
    }

    try:
        completed = subprocess.run(
            [sys.executable, str(entrypoint)],
            input=json.dumps(payload),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(skill_dir),
            env=_safe_subprocess_env(),
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise SkillExecutionError(f"Skill '{skill_name}' timed out after {timeout} seconds.") from exc

    stdout = completed.stdout.strip()
    stderr = completed.stderr.strip()

    if completed.returncode != 0:
        raise SkillExecutionError(
            f"Skill '{skill_name}' exited with code {completed.returncode}. "
            f"stderr: {stderr or '<empty>'}"
        )
    if not stdout:
        raise SkillExecutionError(f"Skill '{skill_name}' produced no stdout.")

    try:
        result = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise SkillExecutionError(
            f"Skill '{skill_name}' returned invalid JSON: {stdout[:500]}"
        ) from exc

    if not isinstance(result, dict):
        raise SkillExecutionError(f"Skill '{skill_name}' must return a JSON object.")

    return result


def _safe_subprocess_env() -> dict[str, str]:
    """Build a minimal environment for skill subprocesses.

    Skills do not need API keys or application secrets. Keeping only PATH-like
    values lets helper commands such as git run without exposing credentials to
    skill code.
    """

    env = {
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
    }
    for key in ("PATH", "SystemRoot", "WINDIR"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env
