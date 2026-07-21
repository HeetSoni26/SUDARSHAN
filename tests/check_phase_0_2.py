"""Local smoke checks for Phases 0-2."""

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sudarshan.config import load_config
from sudarshan.skill_manager import get_tool_definitions, load_skills
from sudarshan.skill_runner import run_skill


def main() -> None:
    config = load_config()
    assert config["llm"]["provider"] in {"gemini", "ollama"}

    skills, _ = load_skills()
    skill_names = {skill["name"] for skill in skills}
    assert "hello_world" in skill_names

    tools = get_tool_definitions(skills)
    assert any(tool["function"]["name"] == "hello_world" for tool in tools)

    result = run_skill("hello_world", {"name": "Sudarshan"})
    assert result == {"status": "ok", "output": "Hello, Sudarshan!"}
    print("Phase 0-2 checks passed.")


if __name__ == "__main__":
    main()
