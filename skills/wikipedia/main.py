import json
import sys
import urllib.parse
import urllib.request


API = "https://en.wikipedia.org/w/api.php"


def fetch_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "Sudarshan/1.0"})
    with urllib.request.urlopen(request, timeout=12) as response:
        return json.loads(response.read().decode("utf-8", errors="replace"))


def main() -> None:
    data = json.load(sys.stdin)
    args = data.get("args", {})
    query = args.get("query")
    if not query:
        print(json.dumps({"status": "error", "error": "Missing required argument: query"}))
        return

    max_results = max(1, min(int(args.get("max_results", 3)), 8))
    params = {
        "action": "query",
        "list": "search",
        "srsearch": query,
        "format": "json",
        "srlimit": max_results,
    }

    try:
        search = fetch_json(API + "?" + urllib.parse.urlencode(params))
        results = []
        for item in search.get("query", {}).get("search", []):
            title = item["title"]
            page_url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
            summary = item.get("snippet", "").replace("<span class=\"searchmatch\">", "").replace("</span>", "")
            results.append({"title": title, "url": page_url, "snippet": summary})
    except Exception as exc:
        print(json.dumps({"status": "error", "error": f"Wikipedia lookup failed: {exc}"}))
        return

    print(json.dumps({"status": "ok", "query": query, "output": results}, ensure_ascii=False))


if __name__ == "__main__":
    main()
