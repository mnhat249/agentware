# Agentware – AI News Digest (Vietnamese)

A Windows background agent that collects AI news from many sources, merges duplicate stories, drops junk, and writes a short summary in **Vietnamese**. Built for one user, at zero cost.

> Agentware 2026 hackathon submission. Track: Research & Study.

## What it does

1. **Trigger**: runs on a schedule in the background (Windows tray app / Task Scheduler).
2. **Collect**: pulls new items from configured sources (RSS feeds, blogs, arXiv, Hacker News, GitHub releases…).
3. **Deduplicate**: groups items that cover the same story into one cluster.
4. **Filter junk**: removes ads, clickbait, off-topic and low-quality items.
5. **Summarize**: writes a Vietnamese digest with links to the original sources.
6. **Deliver**: saves the digest locally and notifies the user.

Every run writes a trace to `traces/`: what it fetched, what it merged or dropped and why, which tools it called, and what came back.

## Cost

Free to run: public sources only, free-tier or local models, no paid services.

## Run it

_Setup steps will be added during the build (target: under 15 minutes)._

1. Clone the repo.
2. Copy `.env.example` to `.env` and fill in the keys.
3. Install and start the agent (instructions coming).

## Honest limits

_To be filled in._

## Licence

MIT, see [LICENSE](LICENSE).
