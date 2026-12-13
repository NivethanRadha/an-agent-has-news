import datetime
import os
import json
import time
from functools import wraps
import yaml
import requests
import feedparser
from google import genai
from google.genai import types, errors

MEMORY_FILE = "memory.json"
CONFIG_FILE = "config.yaml"

# --- PILLAR 3: --- CONFIG & MEMORY LOADERS ---

def load_config() -> dict:
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)
    
def load_memory() -> dict:
    if not os.path.exists(MEMORY_FILE):
        return {"seen_urls": [], "recent_topics": []}
    with open(MEMORY_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

# --- PILLAR 2: AGENT TOOLS ---
def get_hacker_news(min_points: int = 200) -> list[dict]:
    """Fetches top Hacker News stories from the last 24 hours."""
    yesterday = int(time.time()) - 86400
    response = requests.get(
        "https://hn.algolia.com/api/v1/search",
        params={"tags": "story", "numericFilters": f"created_at_i>{yesterday},points>={min_points}"},
        timeout=10,
    )
    response.raise_for_status()
    hits = response.json()["hits"][:20]
    stories = [
        {
            "title": h.get("title"),
            "url": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
            "points": h.get("points"),
        }
        for h in hits
    ]
    print(f"Hacker News: {len(stories)} candidates", flush=True)
    return stories

def get_github_trending(min_stars: int = 150) -> list[dict]:
    """Fetches recently created repositories ranked by total stars."""
    week_ago = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
    response = requests.get(
        "https://api.github.com/search/repositories",
        params={
            "q": f"created:>{week_ago} stars:>={min_stars}",
            "sort": "stars",
            "order": "desc",
            "per_page": 15,
        },
        headers={"Accept": "application/vnd.github+json"},
        timeout=10,
    )
    response.raise_for_status()
    repositories = [
        {
            "name": r.get("full_name"),
            "url": r.get("html_url"),
            "stars": r.get("stargazers_count"),
            "language": r.get("language"),
            "description": r.get("description"),
        }
        for r in response.json()["items"]
    ]
    print(f"GitHub: {len(repositories)} candidates", flush=True)
    return repositories

def get_rss_feed(feed_url: str) -> list[dict]:
    """Fetches the 10 most recent entries from an RSS or Atom feed URL."""
    response = requests.get(feed_url, timeout=15)
    response.raise_for_status()
    headers = {
        "content-location": response.url,
        "content-type": response.headers.get("Content-Type", "application/xml"),
    }
    feed = feedparser.parse(response.content, response_headers=headers)
    if not feed.version or (feed.bozo and not feed.entries):
        raise ValueError(f"Invalid RSS or Atom feed at {feed_url}")
    articles = [
        {"title": entry.get("title"), "url": entry.get("link")}
        for entry in feed.entries[:10]
    ]
    print(f"RSS {feed_url}: {len(articles)} candidates", flush=True)
    return articles

def discovery_tool(fetch, source_name, successful_sources):
    """Keep a single source failure from interrupting other Gemini tool calls."""
    @wraps(fetch)
    def run(*args, **kwargs):
        try:
            items = fetch(*args, **kwargs)
        except (requests.RequestException, ValueError, KeyError) as error:
            source = kwargs.get("feed_url") or source_name
            print(f"{source}: unavailable ({error})", flush=True)
            return {"status": "unavailable", "source": source}
        successful_sources.add(kwargs.get("feed_url") or source_name)
        return items

    return run


def update_memory(selected_items: list[dict]) -> str:
    """
    Saves selected articles/repos to memory to prevent duplicates and track topic diversity.
    Each item in selected_items must have keys: 'url', 'topic', and 'title'.
    """
    mem = load_memory()
    today = datetime.date.today().isoformat()

    seen = set(mem.get("seen_urls", []))
    topics = mem.get("recent_topics", [])

    for item in selected_items:
        seen.add(item["url"])
        topics.append({
            "date": today,
            "topic": item["topic"],
            "title": item["title"]
        })

    # Trim to keep memory lightweight
    mem["seen_urls"] = list(seen)[-300:]
    mem["recent_topics"] = topics[-30:]

    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(mem, f, indent=2)
    return f"Updated memory with {len(selected_items)} items."

def send_to_discord(message: str) -> str:
    """Sends the final Markdown briefing to the user's Discord channel."""
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL")
    if not webhook_url:
        return "Error: DISCORD_WEBHOOK_URL is not set."

    # Split into chunks under Discord's 2000-character limit
    chunks = [message[i:i+1900] for i in range(0, len(message), 1900)]
    for chunk in chunks:
        resp = requests.post(webhook_url, json={"content": chunk}, timeout=10)
        resp.raise_for_status()
    return "Successfully delivered briefing to Discord."

# --- PILLAR 1: GOAL & EXECUTION ---
def run_agent():
    client = genai.Client()  # Reads GEMINI_API_KEY from environment
    config = load_config()
    memory = load_memory()
    successful_sources = set()

    def require_successful_fetch():
        if not successful_sources:
            raise SystemExit("Briefing stopped: no news source was successfully retrieved.")

    def after_discovery(tool):
        @wraps(tool)
        def run(*args, **kwargs):
            require_successful_fetch()
            return tool(*args, **kwargs)

        return run

    # Inject config dynamically into the system instructions
    system_goal = f"""
    You are an elite, high-signal Tech Stack Scout.
    
    TARGET TOPICS OF INTEREST:
    {yaml.dump(config['topics_of_interest'])}

    SCORING & FILTERING CRITERIA:
    {config['scoring']['strictness_rule']}
    - Minimum HN Points threshold: {config['scoring']['min_hn_points']}
    - Minimum GitHub Stars threshold: {config['scoring']['min_github_stars_24h']}

    AVAILABLE RSS FEEDS:
    {yaml.dump(config['sources']['rss_feeds'])}

    WORKFLOW:
    1. Call `get_hacker_news`, `get_github_trending`, and `get_rss_feed` (for the configured feeds).
       If a tool reports a source as unavailable, continue checking the others.
       Mention unavailable sources in the brief and base selections on successful fetches.
    2. Strictly exclude any URL present in `seen_urls`.
    3. Check `recent_topics` in memory so you maintain variety across the user's target topics (especially AI Evals and Trending Repos).
    4. Score candidates ruthlessly against the SCORING CRITERIA. Select ONLY the top 5 (if fewer than 5 meet the high bar, send fewer rather than lowering quality).
    5. Format a crisp Discord digest (under 1,800 chars) grouped or tagged by topic:
       - **[Topic Tag] Headline / Repo Name** ([Link](url)) — *1 sharp sentence on technical impact.*
    6. Call `update_memory` with a list of dicts (`url`, `topic`, `title`) for the items you chose.
    7. Call `send_to_discord` with your formatted briefing.
    """

    try:
        chat = client.chats.create(
            model="gemini-3.5-flash-lite",
            config=types.GenerateContentConfig(
                system_instruction=system_goal,
                tools=[
                    discovery_tool(get_hacker_news, "Hacker News", successful_sources),
                    discovery_tool(get_github_trending, "GitHub", successful_sources),
                    discovery_tool(get_rss_feed, "RSS", successful_sources),
                    after_discovery(update_memory),
                    after_discovery(send_to_discord),
                ],
                temperature=0.2,
            ),
        )
        response = chat.send_message(
            f"CURRENT MEMORY:\n{json.dumps(memory)}\n\nExecute today's briefing.",
        )
    except errors.APIError as e:
        raise SystemExit(f"Gemini API error {e.code}: {e.message}") from None

    require_successful_fetch()
    print("\n=== DAILY TECH BRIEF ===\n")
    print(response.text)


if __name__ == "__main__":
    run_agent()
