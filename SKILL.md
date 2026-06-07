---
name: last30days
description: "Cross-source social signal search & synthesis. Search Twitter/X, Reddit, Weibo, YouTube, GitHub, Polymarket, and web in parallel — score by engagement — synthesize into a briefing."
version: 1.0.0
author: community
tags: [research, social-signals, cross-source, twitter, reddit, weibo, polymarket, synthesis]
metadata:
  hermes:
    tags: [research, social-signals, cross-source, twitter, reddit, weibo, polymarket, synthesis]
prerequisites:
  commands: [twitter, rdt, mcporter, gh, yt-dlp, curl]
---

# last30days — Cross-Source Social Signal Search

Search multiple platforms in parallel, score results by real engagement (likes, upvotes, views, prediction market odds), and synthesize into a structured briefing.

Inspired by [mvanhorn/last30days-skill](https://github.com/mvanhorn/last30days-skill), rebuilt natively for Hermes Agent.

## When to Use

- User asks "what's the latest on X" or "what are people saying about Y"
- User wants a cross-platform briefing on a person, company, product, or event
- User needs research before a meeting, trip, or decision
- User asks for trend analysis or social sentiment

## How to Run

### Step 1: Run the search script

```bash
export HTTP_PROXY="http://127.0.0.1:7897" HTTPS_PROXY="http://127.0.0.1:7897"
export PATH="$HOME/.agent-reach-venv/bin:$PATH"

# Default: Chinese-focused (Weibo + Web + Bilibili + Twitter + Reddit + Polymarket)
python3 ~/.hermes/skills/research/last30days/scripts/search.py "话题"

# English-focused (Twitter + Reddit + Web + GitHub + Polymarket + YouTube)
python3 ~/.hermes/skills/research/last30days/scripts/search.py "topic" --lang en

# Custom sources
python3 ~/.hermes/skills/research/last30days/scripts/search.py "话题" --sources twitter,weibo,web

# Raw JSON output (for programmatic processing)
python3 ~/.hermes/skills/research/last30days/scripts/search.py "话题" --json

# Include Weibo trending
python3 ~/.hermes/skills/research/last30days/scripts/search.py "话题" --add-trending
```

### Step 2: Synthesize the briefing

After running the script, take the markdown output and synthesize it into a briefing for the user:

1. **Cross-source clustering** — merge the same story across platforms
2. **Ranking** — prioritize by engagement score (likes × 1 + retweets × 3 + views × 0.001)
3. **Key takeaways** — extract the 5-10 most important findings
4. **Contradictions** — note where sources disagree
5. **Best takes** — highlight the funniest or most insightful quotes

### Synthesis template

```
## 📋 Briefing: {topic}

**搜索范围:** {sources_queried} 个平台 | **结果数:** {total_results} | **时间:** {date}

### 🔥 热点 (Top 5)

1. **{story_1}** — {platforms: 🐦 Twitter, 📱 微博, 🔥 Reddit} | {engagement_summary}
2. ...

### 📊 数据概览

| 平台 | 结果数 | 最高互动 |
|------|--------|---------|
| ... | ... | ... |

### 💬 精选观点

> "{best_quote}" — @{author} ({platform}, ❤️{likes})

### 💰 预测市场 (if applicable)

{polymarket_odds}

### 📌 关键发现

1. {finding_1}
2. {finding_2}
...
```

## Available Sources

| Source | What it gives | Auth needed |
|--------|--------------|-------------|
| **Twitter/X** | Tweets, likes, retweets, views | Cookie-based (twitter-cli) |
| **Reddit** | Posts, upvotes, comments | Browser login (rdt-cli) |
| **Weibo** | Posts, reposts, comments, likes | None (public API) |
| **Weibo Trending** | Hot search topics | None |
| **Web** | Articles, blogs via Jina | None |
| **GitHub** | Repos (stars), issues (reactions) | None (gh CLI) |
| **Polymarket** | Prediction market odds | None (public API) |
| **YouTube** | Video titles, views | None (yt-dlp) |
| **Bilibili** | Video titles, plays, likes | None (public API) |

## Scoring Algorithm

```
engagement_score = likes × 1.0
                  + retweets/reposts × 3.0
                  + views/plays × 0.001
                  + upvotes × 1.0
                  + comments × 2.0
                  + github_stars × 0.1
                  + polymarket_volume × 0.001
```

## Language Bias

- `--lang zh` (default): Prioritizes Weibo, Bilibili, Web (Chinese). Also includes Twitter, Reddit, Polymarket.
- `--lang en`: Prioritizes Twitter, Reddit, GitHub, YouTube, Web. Also includes Polymarket.

## Pitfalls

1. **Twitter needs proxy**: Always set `HTTP_PROXY`/`HTTPS_PROXY` before running. Without proxy, twitter-cli hangs indefinitely.
2. **mcporter path bug on macOS**: `mcporter call` may fail if PATH doesn't include the agent-reach venv. Always `export PATH="$HOME/.agent-reach-venv/bin:$PATH"`.
3. **Rate limiting**: Twitter and Reddit may rate-limit aggressive searches. The script uses reasonable limits (10-15 per source).
4. **Weibo search is content-only**: To get trending, use `--add-trending` flag.
5. **YouTube yt-dlp search format**: yt-dlp `ytsearchN:` returns limited metadata (no description). For full transcripts, use separate yt-dlp calls.
6. **Bilibili needs Chinese headers**: The API requires a browser-like User-Agent and Referer header.
7. **Engagement scores are cross-platform**: A tweet with 1000 likes scores differently than a Reddit post with 1000 upvotes. Use scores for relative ranking within a source, not absolute comparison across sources.
