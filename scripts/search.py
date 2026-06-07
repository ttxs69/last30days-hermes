#!/usr/bin/env python3
"""last30days — Cross-source social signal search & synthesis.

Searches Twitter/X, Reddit, Weibo, YouTube, GitHub, Polymarket, and web
in parallel, scores by engagement, and outputs structured JSON for synthesis.

Usage:
    python3 search.py "topic" [--limit 10] [--sources twitter,reddit,weibo] [--lang zh]
    python3 search.py "topic" --json                    # raw JSON output
    python3 search.py "topic" --sources weibo,web --lang zh  # Chinese-focused
"""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
import urllib.parse
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ── Config ──────────────────────────────────────────────────────────────
PROXY = os.environ.get("HTTP_PROXY", os.environ.get("HTTPS_PROXY", ""))
VENV = os.path.expanduser("~/.agent-reach-venv/bin")
PATH_EXTRA = VENV if os.path.isdir(VENV) else ""

DEFAULT_SOURCES = ["twitter", "reddit", "weibo", "web", "github", "polymarket"]
CHINA_SOURCES = ["weibo", "web", "bilibili"]
GLOBAL_SOURCES = ["twitter", "reddit", "web", "github", "polymarket", "youtube"]


def _run(cmd: str, timeout: int = 30) -> str:
    """Run shell command, return stdout."""
    env = os.environ.copy()
    if PROXY:
        env["HTTP_PROXY"] = PROXY
        env["HTTPS_PROXY"] = PROXY
    if PATH_EXTRA:
        env["PATH"] = f"{PATH_EXTRA}:{env.get('PATH', '')}"
    try:
        r = subprocess.run(
            cmd, shell=True, capture_output=True, text=True,
            timeout=timeout, env=env
        )
        return r.stdout.strip()
    except subprocess.TimeoutExpired:
        return ""
    except Exception as e:
        return f"__ERROR__: {e}"


def _jina_read(url: str) -> str:
    """Fetch URL content via Jina Reader."""
    return _run(f'curl -s "https://r.jina.ai/{url}"', timeout=20)


# ── Source: Twitter/X ───────────────────────────────────────────────────
def search_twitter(topic: str, limit: int = 15) -> dict:
    """Search Twitter/X for topic."""
    q = topic.replace('"', '\\"')
    out = _run(f'twitter search "{q}" -n {limit} --json', timeout=30)
    if not out or out.startswith("__ERROR__"):
        return {"source": "twitter", "results": [], "error": out or "timeout"}
    try:
        data = json.loads(out)
        tweets = data if isinstance(data, list) else data.get("tweets", data.get("data", []))
        results = []
        for t in tweets[:limit]:
            metrics = t.get("metrics", t.get("public_metrics", {}))
            # Parse author — may be a dict or string
            author_raw = t.get("author", t.get("username", ""))
            if isinstance(author_raw, dict):
                author = author_raw.get("screenName", author_raw.get("name", ""))
            else:
                author = str(author_raw)
            results.append({
                "type": "tweet",
                "text": t.get("text", t.get("content", "")),
                "author": author,
                "likes": metrics.get("likes", metrics.get("like_count", 0)),
                "retweets": metrics.get("retweets", metrics.get("retweet_count", 0)),
                "replies": metrics.get("replies", metrics.get("reply_count", 0)),
                "views": metrics.get("views", metrics.get("impression_count", 0)),
                "url": t.get("url", ""),
                "engagement_score": (
                    metrics.get("likes", metrics.get("like_count", 0)) * 1.0 +
                    metrics.get("retweets", metrics.get("retweet_count", 0)) * 3.0 +
                    metrics.get("views", metrics.get("impression_count", 0)) * 0.001
                ),
            })
        return {"source": "twitter", "results": results}
    except json.JSONDecodeError:
        return {"source": "twitter", "results": [], "raw": out[:500]}


# ── Source: Reddit ──────────────────────────────────────────────────────
def search_reddit(topic: str, limit: int = 10) -> dict:
    """Search Reddit for topic."""
    q = topic.replace('"', '\\"')
    out = _run(f'rdt search "{q}" --sort top --time month --limit {limit} --json', timeout=30)
    if not out or out.startswith("__ERROR__"):
        # Fallback: try without --json
        out = _run(f'rdt search "{q}" --sort top --time month --limit {limit}', timeout=30)
        if not out:
            return {"source": "reddit", "results": [], "error": "no output"}
        # Parse text output
        results = []
        for line in out.split("\n")[:limit]:
            line = line.strip()
            if line and not line.startswith("Searching") and not line.startswith("Found"):
                results.append({"type": "reddit_post", "text": line, "engagement_score": 0})
        return {"source": "reddit", "results": results}

    try:
        data = json.loads(out)
        posts = data if isinstance(data, list) else data.get("posts", data.get("results", []))
        results = []
        for p in posts[:limit]:
            score = p.get("score", p.get("upvotes", 0))
            comments = p.get("num_comments", p.get("comment_count", 0))
            results.append({
                "type": "reddit_post",
                "title": p.get("title", ""),
                "text": p.get("selftext", p.get("body", p.get("title", "")))[:500],
                "subreddit": p.get("subreddit", ""),
                "score": score,
                "comments": comments,
                "url": p.get("url", p.get("permalink", "")),
                "engagement_score": score * 1.0 + comments * 2.0,
            })
        return {"source": "reddit", "results": results}
    except json.JSONDecodeError:
        return {"source": "reddit", "results": [], "raw": out[:500]}


# ── Source: Weibo ───────────────────────────────────────────────────────
def search_weibo(topic: str, limit: int = 15) -> dict:
    """Search Weibo content."""
    q = topic.replace("'", "\\'")
    out = _run(
        f'mcporter call \'weibo.search_content(keyword: "{q}", limit: {limit})\'',
        timeout=30
    )
    if not out or out.startswith("__ERROR__"):
        return {"source": "weibo", "results": [], "error": out or "timeout"}

    try:
        # mcporter wraps output in {"result": [...]}
        data = json.loads(out)
        items = data.get("result", data if isinstance(data, list) else [])
        results = []
        for item in items[:limit]:
            results.append({
                "type": "weibo_post",
                "text": item.get("text", item.get("content", ""))[:500],
                "author": item.get("user", {}).get("screen_name", "") if isinstance(item.get("user"), dict) else "",
                "reposts": item.get("reposts_count", 0),
                "comments_count": item.get("comments_count", 0),
                "likes": item.get("attitudes_count", item.get("likes_count", 0)),
                "url": item.get("scheme", item.get("url", "")),
                "engagement_score": (
                    item.get("attitudes_count", item.get("likes_count", 0)) * 1.0 +
                    item.get("reposts_count", 0) * 3.0 +
                    item.get("comments_count", 0) * 1.5
                ),
            })
        return {"source": "weibo", "results": results}
    except json.JSONDecodeError:
        return {"source": "weibo", "results": [], "raw": out[:500]}


# ── Source: Weibo Trending ─────────────────────────────────────────────
def get_weibo_trending(topic: str = "", limit: int = 10) -> dict:
    """Get Weibo hot search topics."""
    out = _run(f"mcporter call 'weibo.get_trendings(limit: {limit})'", timeout=20)
    if not out or out.startswith("__ERROR__"):
        return {"source": "weibo_trending", "results": []}
    try:
        data = json.loads(out)
        items = data.get("result", [])
        results = []
        for item in items[:limit]:
            results.append({
                "type": "weibo_trending",
                "text": item.get("description", ""),
                "heat": item.get("trending", 0),
                "url": item.get("url", ""),
                "engagement_score": item.get("trending", 0),
            })
        return {"source": "weibo_trending", "results": results}
    except json.JSONDecodeError:
        return {"source": "weibo_trending", "results": [], "raw": out[:500]}


# ── Source: Web Search ──────────────────────────────────────────────────
def search_web(topic: str, limit: int = 10) -> dict:
    """Web search via DuckDuckGo HTML."""
    q = urllib.parse.quote_plus(topic)
    results = []

    # Try DDG HTML search
    try:
        url = f"https://html.duckduckgo.com/html/?q={q}"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        })
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="replace")

        # Parse DDG HTML results
        # Results are in <a class="result__a"> for titles and <a class="result__snippet"> for snippets
        title_matches = re.findall(r'class="result__a"[^>]*>(.*?)</a>', html, re.DOTALL)
        snippet_matches = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', html, re.DOTALL)

        for title, snippet in zip(title_matches[:limit], snippet_matches[:limit]):
            results.append({
                "type": "web_article",
                "title": re.sub(r'<[^>]+>', '', title).strip(),
                "text": re.sub(r'<[^>]+>', '', snippet).strip()[:500],
                "engagement_score": 0,
            })
    except Exception:
        pass

    # Fallback: try DDG Lite if HTML parsing got nothing
    if not results:
        try:
            url = f"https://lite.duckduckgo.com/lite/?q={q}"
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
            })
            with urllib.request.urlopen(req, timeout=15) as resp:
                html = resp.read().decode("utf-8", errors="replace")

            snippets = re.findall(r'class="result-snippet"[^>]*>(.*?)</td>', html, re.DOTALL)
            titles = re.findall(r'class="result-link"[^>]*>.*?<a[^>]*>(.*?)</a>', html, re.DOTALL)
            for title, snippet in zip(titles[:limit], snippets[:limit]):
                results.append({
                    "type": "web_article",
                    "title": re.sub(r'<[^>]+>', '', title).strip(),
                    "text": re.sub(r'<[^>]+>', '', snippet).strip()[:500],
                    "engagement_score": 0,
                })
        except Exception:
            pass

    return {"source": "web", "results": results}


# ── Source: GitHub ──────────────────────────────────────────────────────
def search_github(topic: str, limit: int = 10) -> dict:
    """Search GitHub repos and issues."""
    q = topic.replace('"', '\\"')
    # Search repos
    out_repos = _run(f'gh search repos "{q}" --sort stars --limit {limit} --json name,owner,description,stargazersCount,updatedAt,url 2>&1', timeout=20)
    # Search issues/discussions
    out_issues = _run(f'gh search issues "{q}" --sort reactions --limit 5 --json title,repository, reactions,comments,url 2>&1', timeout=20)

    results = []
    try:
        repos = json.loads(out_repos) if out_repos and not out_repos.startswith("__ERROR__") else []
        for r in repos[:limit]:
            stars = r.get("stargazersCount", 0)
            results.append({
                "type": "github_repo",
                "title": f"{r.get('owner', {}).get('login', '')}/{r.get('name', '')}",
                "text": r.get("description", ""),
                "stars": stars,
                "url": r.get("url", ""),
                "engagement_score": stars * 0.1,
            })
    except json.JSONDecodeError:
        pass

    try:
        issues = json.loads(out_issues) if out_issues and not out_issues.startswith("__ERROR__") else []
        for i in issues[:5]:
            reactions = i.get("reactions", {})
            total = reactions.get("totalCount", 0) if isinstance(reactions, dict) else 0
            results.append({
                "type": "github_issue",
                "title": i.get("title", ""),
                "text": "",
                "reactions": total,
                "comments": i.get("comments", 0),
                "url": i.get("url", ""),
                "engagement_score": total * 2.0,
            })
    except json.JSONDecodeError:
        pass

    return {"source": "github", "results": results}


# ── Source: Polymarket ──────────────────────────────────────────────────
def search_polymarket(topic: str, limit: int = 5) -> dict:
    """Search Polymarket prediction markets."""
    q = urllib.parse.quote(topic)
    url = f"https://gamma-api.polymarket.com/public-search?q={q}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "hermes-agent/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
    except Exception as e:
        return {"source": "polymarket", "results": [], "error": str(e)}

    results = []
    events = data.get("events", [])[:limit]
    for evt in events:
        markets = evt.get("markets", [])
        for m in markets[:3]:
            prices_raw = m.get("outcomePrices", "[]")
            try:
                prices = json.loads(prices_raw) if isinstance(prices_raw, str) else prices_raw
            except json.JSONDecodeError:
                prices = []
            outcomes_raw = m.get("outcomes", "[]")
            try:
                outcomes = json.loads(outcomes_raw) if isinstance(outcomes_raw, str) else outcomes_raw
            except json.JSONDecodeError:
                outcomes = ["Yes", "No"]
            vol = float(evt.get("volume", 0))
            price_str = " / ".join(
                f"{outcomes[i]}: {float(prices[i])*100:.1f}%"
                for i in range(min(len(prices), len(outcomes)))
            ) if prices else "N/A"
            results.append({
                "type": "prediction_market",
                "title": m.get("question", ""),
                "text": f"{price_str} | Volume: ${vol:,.0f}",
                "volume": vol,
                "prices": prices,
                "outcomes": outcomes,
                "engagement_score": vol * 0.001,
            })
    return {"source": "polymarket", "results": results}


# ── Source: YouTube ─────────────────────────────────────────────────────
def search_youtube(topic: str, limit: int = 5) -> dict:
    """Search YouTube via yt-dlp."""
    q = topic.replace('"', '\\"')
    out = _run(
        f'yt-dlp --flat-playlist --print "%(id)s|%(title)s|%(view_count)s|%(channel)s|%(duration)s" '
        f'"ytsearch{limit}:{q}" 2>&1',
        timeout=30
    )
    if not out:
        return {"source": "youtube", "results": [], "error": "no output"}
    results = []
    for line in out.strip().split("\n")[:limit]:
        parts = line.split("|")
        if len(parts) >= 2:
            vid_id = parts[0].strip()
            title = parts[1].strip()
            views = 0
            channel = parts[3].strip() if len(parts) > 3 else ""
            try:
                views = int(parts[2].strip()) if len(parts) > 2 and parts[2].strip() != "NA" else 0
            except ValueError:
                pass
            results.append({
                "type": "youtube_video",
                "title": title,
                "text": f"Channel: {channel}",
                "views": views,
                "url": f"https://youtube.com/watch?v={vid_id}",
                "engagement_score": views * 0.01,
            })
    return {"source": "youtube", "results": results}


# ── Source: Bilibili ────────────────────────────────────────────────────
def search_bilibili(topic: str, limit: int = 10) -> dict:
    """Search Bilibili videos."""
    q = topic.replace('"', '\\"')
    # Use Bilibili search API
    url = f"https://api.bilibili.com/x/web-interface/search/all/v2?keyword={urllib.parse.quote(topic)}&page=1&page_size={limit}"
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Referer": "https://www.bilibili.com"
        })
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
    except Exception as e:
        return {"source": "bilibili", "results": [], "error": str(e)}

    results = []
    for group in data.get("data", {}).get("result", []):
        if group.get("result_type") == "video":
            for v in group.get("data", [])[:limit]:
                play = v.get("play", 0)
                results.append({
                    "type": "bilibili_video",
                    "title": v.get("title", "").replace('<em class="keyword">', '').replace('</em>', ''),
                    "text": v.get("description", "")[:300],
                    "author": v.get("author", ""),
                    "plays": play,
                    "likes": v.get("like", 0),
                    "url": f"https://www.bilibili.com/video/{v.get('bvid', '')}",
                    "engagement_score": play * 0.01 + v.get("like", 0) * 0.5,
                })
    return {"source": "bilibili", "results": results}


# ── Orchestration ───────────────────────────────────────────────────────
SOURCE_MAP = {
    "twitter": search_twitter,
    "reddit": search_reddit,
    "weibo": search_weibo,
    "weibo_trending": get_weibo_trending,
    "web": search_web,
    "github": search_github,
    "polymarket": search_polymarket,
    "youtube": search_youtube,
    "bilibili": search_bilibili,
}


def run_search(topic: str, sources: list[str], limit: int) -> dict:
    """Run parallel search across all sources."""
    results = {"topic": topic, "timestamp": datetime.now(timezone.utc).isoformat(), "sources": {}}

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {}
        for src in sources:
            if src in SOURCE_MAP:
                futures[pool.submit(SOURCE_MAP[src], topic, limit)] = src
        for future in as_completed(futures, timeout=120):
            src = futures[future]
            try:
                results["sources"][src] = future.result()
            except Exception as e:
                results["sources"][src] = {"source": src, "results": [], "error": str(e)}

    # Compute total engagement for ranking
    all_items = []
    for src_name, src_data in results["sources"].items():
        for item in src_data.get("results", []):
            item["_source"] = src_name
            all_items.append(item)

    # Sort by engagement score descending
    all_items.sort(key=lambda x: x.get("engagement_score", 0), reverse=True)
    results["ranked"] = all_items[:50]
    results["stats"] = {
        "total_results": sum(len(s.get("results", [])) for s in results["sources"].values()),
        "sources_queried": len(sources),
        "sources_ok": sum(1 for s in results["sources"].values() if not s.get("error")),
    }
    return results


def format_brief(results: dict, lang: str = "zh") -> str:
    """Format search results into a structured markdown brief for synthesis."""
    topic = results["topic"]
    stats = results.get("stats", {})
    lines = []
    lines.append(f"# last30days 搜索结果: {topic}")
    lines.append(f"")
    lines.append(f"**搜索时间:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    lines.append(f"**数据源:** {stats.get('sources_ok', 0)}/{stats.get('sources_queried', 0)} 成功 | 共 {stats.get('total_results', 0)} 条结果")
    lines.append(f"")

    for src_name, src_data in results["sources"].items():
        items = src_data.get("results", [])
        if not items:
            if src_data.get("error"):
                lines.append(f"## {src_name.upper()} ❌ ({src_data['error'][:80]})")
                lines.append("")
            continue

        emoji = {
            "twitter": "🐦", "reddit": "🔥", "weibo": "📱", "weibo_trending": "🔥📱",
            "web": "🌐", "github": "🐙", "polymarket": "💰", "youtube": "🎬", "bilibili": "📺"
        }.get(src_name, "📊")

        lines.append(f"## {emoji} {src_name.upper()} ({len(items)} 条)")
        lines.append("")

        for i, item in enumerate(items[:15], 1):
            score = item.get("engagement_score", 0)
            if item["type"] in ("tweet",):
                lines.append(f"{i}. **@{item.get('author', '?')}** (❤️{item.get('likes',0):,} 🔁{item.get('retweets',0):,} 👁{item.get('views',0):,})")
                lines.append(f"   > {item.get('text', '')[:200]}")
            elif item["type"] == "reddit_post":
                lines.append(f"{i}. r/{item.get('subreddit', '?')} (⬆️{item.get('score',0):,} 💬{item.get('comments',0):,})")
                lines.append(f"   > **{item.get('title', '')}**")
            elif item["type"] in ("weibo_post",):
                lines.append(f"{i}. **{item.get('author', '?')}** (❤️{item.get('likes',0):,} 🔁{item.get('reposts',0):,} 💬{item.get('comments_count',0):,})")
                lines.append(f"   > {item.get('text', '')[:200]}")
            elif item["type"] == "weibo_trending":
                lines.append(f"{i}. {item.get('text', '')} (🔥{item.get('heat',0):,})")
            elif item["type"] == "web_article":
                lines.append(f"{i}. **{item.get('title', '')}**")
                lines.append(f"   > {item.get('text', '')[:200]}")
            elif item["type"] == "github_repo":
                lines.append(f"{i}. **{item.get('title', '')}** ⭐{item.get('stars',0):,}")
                lines.append(f"   > {item.get('text', '')[:200]}")
            elif item["type"] == "github_issue":
                lines.append(f"{i}. {item.get('title', '')} (👍{item.get('reactions',0)} 💬{item.get('comments',0)})")
            elif item["type"] == "prediction_market":
                lines.append(f"{i}. **{item.get('title', '')}**")
                lines.append(f"   > {item.get('text', '')}")
            elif item["type"] == "youtube_video":
                lines.append(f"{i}. **{item.get('title', '')}** ({item.get('author', item.get('text', ''))})")
                lines.append(f"   > 👁{item.get('views',0):,}")
            elif item["type"] == "bilibili_video":
                lines.append(f"{i}. **{item.get('title', '')}** UP:{item.get('author', '?')}")
                lines.append(f"   > ▶️{item.get('plays',0):,} ❤️{item.get('likes',0):,}")
            lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="last30days cross-source search")
    parser.add_argument("topic", help="Topic to search")
    parser.add_argument("--limit", type=int, default=10, help="Results per source")
    parser.add_argument("--sources", default=None, help="Comma-separated sources")
    parser.add_argument("--lang", default="zh", choices=["zh", "en"], help="Language bias")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    parser.add_argument("--add-trending", action="store_true", help="Include Weibo trending")
    args = parser.parse_args()

    # Determine sources
    if args.sources:
        sources = [s.strip() for s in args.sources.split(",")]
    elif args.lang == "zh":
        sources = CHINA_SOURCES + ["twitter", "reddit", "polymarket"]
    else:
        sources = GLOBAL_SOURCES

    if args.add_trending and "weibo_trending" not in sources:
        sources.append("weibo_trending")

    # Run search
    results = run_search(args.topic, sources, args.limit)

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        brief = format_brief(results, args.lang)
        print(brief)


if __name__ == "__main__":
    main()
