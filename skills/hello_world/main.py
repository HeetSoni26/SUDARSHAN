import json
import sys


def main() -> None:
    data = json.load(sys.stdin)
    args = data.get("args", {})
    name = args.get("name")

    if not name:
        print(json.dumps({"status": "error", "error": "Missing required argument: name"}))
        return

    print(json.dumps({"status": "ok", "output": f"Hello, {name}!"}))


if __name__ == "__main__":
    main()
