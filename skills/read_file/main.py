import json
import sys
from pathlib import Path


def safe_path(root: Path, user_path: str) -> Path:
    if any(part.startswith(".") and part != "." for part in Path(user_path).parts):
        raise ValueError("Hidden paths are not accessible.")
    target = (root / user_path).resolve()
    if root != target and root not in target.parents:
        raise ValueError("Path escapes the project root.")
    return target


def main() -> None:
    data = json.load(sys.stdin)
    args = data.get("args", {})
    root = Path(data.get("context", {}).get("project_root", ".")).resolve()
    user_path = args.get("path")
    if not user_path:
        print(json.dumps({"status": "error", "error": "Missing required argument: path"}))
        return

    try:
        path = safe_path(root, user_path)
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return

    max_chars = int(args.get("max_chars", 20000))
    truncated = len(text) > max_chars
    print(
        json.dumps(
            {
                "status": "ok",
                "path": str(path.relative_to(root)),
                "output": text[:max_chars],
                "truncated": truncated,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
