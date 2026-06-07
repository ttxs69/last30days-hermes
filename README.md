# last30days-hermes

**Cross-source social signal search & synthesis for Hermes Agent.**

Search Twitter/X, Reddit, Weibo, YouTube, GitHub, Polymarket, and web in parallel — score by real engagement (likes, upvotes, views, prediction market odds) — and synthesize into a structured briefing.

Inspired by [mvanhorn/last30days-skill](https://github.com/mvanhorn/last30days-skill), rebuilt natively for [Hermes Agent](https://github.com/nousresearch/hermes-agent).

## Features

- 🔍 **9 data sources in parallel** — Twitter/X, Reddit, Weibo, Weibo Trending, Bilibili, YouTube, GitHub, Polymarket, Web (DuckDuckGo)
- 📊 **Engagement-based scoring** — likes × 1 + retweets × 3 + views × 0.001 + upvotes × 1 + comments × 2
- 🇨🇳 **Chinese-first** — defaults to Weibo + Bilibili + Web, with Twitter/Reddit/Polymarket bonus
- 🌐 **English mode** — `--lang en` switches to Twitter/Reddit/GitHub/YouTube priority
- ⚡ **Parallel execution** — ThreadPoolExecutor with 6 workers, most searches return in <30s
- 💰 **Prediction markets** — Polymarket odds integration (real money signals)
- 🔥 **Weibo hot search** — optional trending topics from Weibo

## Install

### As a Hermes skill (recommended)

```bash
# Clone into your skills directory
git clone https://github.com/ttxs69/last30days-hermes.git ~/.hermes/skills/research/last30days
```

### Standalone

```bash
git clone https://github.com/ttxs69/last30days-hermes.git
cd last30days-hermes
pip install -r requirements.txt  # optional, only needs stdlib
```

## Usage

### CLI

```bash
# Set proxy (needed for Twitter/Reddit)
export HTTP_PROXY="http://127.0.0.1:7897" HTTPS_PROXY="http://127.0.0.1:7897"
export PATH="$HOME/.agent-reach-venv/bin:$PATH"

# Chinese-focused search (default)
python3 scripts/search.py "话题"

# English-focused search
python3 scripts/search.py "topic" --lang en

# Custom sources
python3 scripts/search.py "话题" --sources twitter,weibo,web

# Include Weibo trending
python3 scripts/search.py "话题" --add-trending

# Raw JSON output
python3 scripts/search.py "话题" --json
```

### With Hermes Agent

Just say: *"帮我搜一下最近关于 XX 的动态"*

The agent will automatically run the search script, collect results from all platforms, and synthesize a briefing with:
- Cross-source clustering (same story merged across platforms)
- Engagement-ranked key findings
- Best takes and quotes
- Prediction market odds (if applicable)

## Available Sources

| Source | What it gives | Auth needed |
|--------|--------------|-------------|
| **Twitter/X** | Tweets, likes, retweets, views | Cookie-based ([twitter-cli](https://github.com/trevorhobenshield/twitter-cli)) |
| **Reddit** | Posts, upvotes, comments | Browser login ([rdt-cli](https://pypi.org/project/rdt-cli/)) |
| **Weibo** | Posts, reposts, comments, likes | None (public API) |
| **Weibo Trending** | Hot search topics | None |
| **Bilibili** | Video titles, plays, likes | None (public API) |
| **YouTube** | Video titles, views | None ([yt-dlp](https://github.com/yt-dlp/yt-dlp)) |
| **GitHub** | Repos (stars), issues (reactions) | None ([gh CLI](https://cli.github.com/)) |
| **Polymarket** | Prediction market odds | None (public API) |
| **Web** | Articles via DuckDuckGo | None |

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

## Requirements

- **Python 3.10+** (stdlib only, no pip packages required)
- **External tools** (optional, each source degrades gracefully):
  - [twitter-cli](https://github.com/trevorhobenshield/twitter-cli) — Twitter/X
  - [rdt-cli](https://pypi.org/project/rdt-cli/) — Reddit
  - [mcporter](https://www.npmjs.com/package/mcporter) — Weibo (via mcp-server-weibo)
  - [yt-dlp](https://github.com/yt-dlp/yt-dlp) — YouTube & Bilibili
  - [gh CLI](https://cli.github.com/) — GitHub
- **Proxy** — recommended for China mainland (Twitter/Reddit need it)

## Language Bias

- `--lang zh` (default): Weibo, Bilibili, Web + Twitter, Reddit, Polymarket
- `--lang en`: Twitter, Reddit, GitHub, YouTube, Web + Polymarket

## Output Format

### Markdown Brief (default)

```markdown
# last30days 搜索结果: {topic}

## 🐦 TWITTER (5 条)
1. **@user** (❤️1,780 🔁484 👁170,831)
   > Tweet text...

## 📱 WEIBO (5 条)
1. **作者** (❤️377 🔁299 💬24)
   > 微博内容...

## 💰 POLYMARKET (3 条)
1. **Will X happen?**
   > Yes: 65.2% / No: 34.8% | Volume: $54,049
```

### JSON (`--json`)

```json
{
  "topic": "...",
  "timestamp": "...",
  "sources": { "twitter": { "results": [...] }, ... },
  "ranked": [...],
  "stats": { "total_results": 35, "sources_queried": 7, "sources_ok": 7 }
}
```

## License

MIT
