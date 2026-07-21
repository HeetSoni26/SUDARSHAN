import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> None:
    data = json.load(sys.stdin)
    args = data.get("args", {})
    code = args.get("code")
    if not code:
        print(json.dumps({"status": "error", "error": "Missing required argument: code"}))
        return

    root = Path(data.get("context", {}).get("project_root", ".")).resolve()
    timeout = max(1, min(int(args.get("timeout", 10)), 20))

    with tempfile.TemporaryDirectory(prefix="sudarshan_run_") as tmp:
        script = Path(tmp) / "snippet.py"
        script.write_text(str(code), encoding="utf-8")
        try:
            completed = subprocess.run(
                [sys.executable, str(script)],
                cwd=str(root),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            print(json.dumps({"status": "error", "error": f"Code timed out after {timeout} seconds."}))
            return

    print(
        json.dumps(
            {
                "status": "ok",
                "exit_code": completed.returncode,
                "stdout": completed.stdout[-20000:],
                "stderr": completed.stderr[-20000:],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
