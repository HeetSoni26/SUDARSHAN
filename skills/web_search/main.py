import html
import json
import re
import sys
import urllib.parse
import urllib.request


def main() -> None:
    data = json.load(sys.stdin)
    args = data.get("args", {})
    query = args.get("query")
    if not query:
        print(json.dumps({"status": "error", "error": "Missing required argument: query"}))
        return

    max_results = max(1, min(int(args.get("max_results", 5)), 10))
    url = "https://duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
    request = urllib.request.Request(url, headers={"User-Agent": "Sudarshan/1.0"})

    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            page = response.read().decode("utf-8", errors="replace")
    except Exception as exc:
        print(json.dumps({"status": "error", "error": f"Search failed: {exc}"}))
        return

    results = []
    blocks = re.findall(r'<div class="result__body">(.*?)</div>\s*</div>', page, flags=re.S)
    for block in blocks:
        link_match = re.search(r'<a rel="nofollow" class="result__a" href="(.*?)">(.*?)</a>', block, re.S)
        snippet_match = re.search(r'<a class="result__snippet".*?>(.*?)</a>', block, re.S)
        if not link_match:
            continue
        raw_url = html.unescape(re.sub(r"<.*?>", "", link_match.group(1)))
        title = html.unescape(re.sub(r"<.*?>", "", link_match.group(2))).strip()
        snippet = ""
        if snippet_match:
            snippet = html.unescape(re.sub(r"<.*?>", "", snippet_match.group(1))).strip()
        results.append({"title": title, "url": raw_url, "snippet": snippet})
        if len(results) >= max_results:
            break

    print(json.dumps({"status": "ok", "query": query, "output": results}, ensure_ascii=False))


if __name__ == "__main__":
    main()
