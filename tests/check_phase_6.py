"""Local smoke checks for Phase 6 polish features."""

from pathlib import Path
import shutil
import sys
import tempfile

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sudarshan.config import load_config, save_config
from sudarshan.skill_manager import (
    create_skill_skeleton,
    load_skills,
    remove_skill,
    set_skill_enabled,
    summarize_skills,
)
from sudarshan.supervisor import _configured_supervisor_prompt


def main() -> None:
    config = load_config()
    assert config.get("supervisor", {}).get("system_prompt")
    assert "show_trace" in config.get("ui", {})
    assert config.get("skills", {}).get("enabled") == ["*"]

    summaries = summarize_skills(load_skills(include_disabled=True)[0])
    assert summaries and {"name", "category", "description", "enabled"}.issubset(summaries[0])
    assert "supervisor agent" in _configured_supervisor_prompt()

    with tempfile.TemporaryDirectory(prefix="sudarshan_phase6_") as tmp:
        tmp_path = Path(tmp)
        skills_dir = tmp_path / "skills"
        config_path = tmp_path / "config.yaml"
        save_config({"skills": {"enabled": ["*"], "disabled": []}}, config_path)

        created = create_skill_skeleton("demo_skill", "Demo skill", skills_dir=skills_dir)
        assert (created / "skill.yaml").exists()
        assert (created / "main.py").exists()

        with (created / "skill.yaml").open("r", encoding="utf-8") as file:
            manifest = yaml.safe_load(file)
        assert manifest["name"] == "demo_skill"

        local_config = load_config(config_path)
        skills, _ = load_skills(skills_dir=skills_dir, config=local_config)
        assert [skill["name"] for skill in skills] == ["demo_skill"]

        set_skill_enabled("demo_skill", enabled=False, config_path=config_path)
        local_config = load_config(config_path)
        skills, _ = load_skills(skills_dir=skills_dir, config=local_config)
        assert skills == []

        remove_skill("demo_skill", skills_dir=skills_dir, delete_files=True, config_path=config_path)
        assert not created.exists()

    print("Phase 6 checks passed.")


if __name__ == "__main__":
    main()
