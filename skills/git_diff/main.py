import json
import subprocess
import sys
from pathlib import Path


def safe_path(root: Path, user_path: str | None) -> str | None:
    if not user_path:
        return None
    if any(part.startswith(".") and part != "." for part in Path(user_path).parts):
        raise ValueError("Hidden paths are not accessible.")
    target = (root / user_path).resolve()
    if root != target and root not in target.parents:
        raise ValueError("Path escapes the project root.")
    return str(target.relative_to(root))


def main() -> None:
    data = json.load(sys.stdin)
    args = data.get("args", {})
    root = Path(data.get("context", {}).get("project_root", ".")).resolve()
    max_chars = int(args.get("max_chars", 20000))

    try:
        rel_path = safe_path(root, args.get("path"))
        cmd = ["git", "diff", "--"]
        if rel_path:
            cmd.append(rel_path)
        completed = subprocess.run(
            cmd,
            cwd=str(root),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
            check=False,
        )
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return

    output = completed.stdout[:max_chars]
    print(
        json.dumps(
            {
                "status": "ok" if completed.returncode == 0 else "error",
                "output": output,
                "stderr": completed.stderr,
                "truncated": len(completed.stdout) > max_chars,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
