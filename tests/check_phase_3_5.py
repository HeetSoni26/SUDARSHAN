"""Local smoke checks for Phases 3-5 without live LLM calls."""

from pathlib import Path
import shutil
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sudarshan.skill_manager import get_tool_definitions, load_skills
from sudarshan.skill_runner import run_skill
from sudarshan.supervisor import get_delegate_tool_definition, load_agent_configs


def main() -> None:
    skills, _ = load_skills()
    names = {skill["name"] for skill in skills}
    required = {
        "hello_world",
        "list_dir",
        "read_file",
        "write_file",
        "run_code",
        "git_diff",
        "web_search",
        "wikipedia",
        "strix_scan",
        "prompt_leak_check",
        "generate_svg",
    }
    assert required.issubset(names), names

    tools = get_tool_definitions(skills, allowed_skill_names={"read_file", "write_file"})
    assert {tool["function"]["name"] for tool in tools} == {"read_file", "write_file"}

    agents = load_agent_configs()
    assert {"dev", "security", "research", "creative"}.issubset(agents)
    delegate_tool = get_delegate_tool_definition(agents)
    assert delegate_tool["function"]["name"] == "delegate_to_agent"

    tmp = Path("/tmp/sudarshan_phase_3_5_check")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    (tmp / "README.md").write_text("# Test\n", encoding="utf-8")
    (tmp / "unsafe.py").write_text("password = 'supersecret123'\neval('2+2')\n", encoding="utf-8")

    context = {"project_root": str(tmp)}
    assert run_skill("list_dir", {"path": "."}, context=context)["status"] == "ok"
    assert run_skill("read_file", {"path": "README.md"}, context=context)["output"] == "# Test\n"
    assert run_skill("write_file", {"path": "notes/out.txt", "content": "ok"}, context=context)["status"] == "ok"
    assert (tmp / "notes/out.txt").read_text(encoding="utf-8") == "ok"
    assert run_skill("run_code", {"code": "print(2 + 2)"}, context=context)["stdout"].strip() == "4"
    assert run_skill("prompt_leak_check", {"prompt": "API_KEY=abcdef1234567890"})["risk"] == "high"
    findings = run_skill("strix_scan", {"path": "unsafe.py"}, context=context)["findings"]
    assert findings
    svg = run_skill("generate_svg", {"description": "ocean dashboard"})["output"]
    assert svg.startswith("<svg")

    print("Phase 3-5 checks passed.")


if __name__ == "__main__":
    main()
