# An Agent Has News

I built this project to understand how an AI agent works by giving it a job I wanted done. Each morning, it looks for up to five stories about AI agents, evaluations, Python, and open-source tools. For each pick, it shares a link and one sentence on why it matters.

## The four pillars behind the brief

1. **Goal and execution.** In [agent.py](agent.py), `run_agent()` gives Gemini an editorial goal and the context for today's run. Gemini uses those instructions to choose stories and write the brief. If only two stories meet the bar, it can send two.
2. **Tool calling.** Gemini can ask Python functions to fetch Hacker News stories, GitHub repositories, and RSS entries. It can then call tools to record its picks and post the finished brief to Discord.
3. **Memory and configuration.** [config.yaml](config.yaml) holds my preferences, including topics, feeds, and selection thresholds. [memory.json](memory.json) carries selected URLs and recent topics from one run to the next, so the agent can skip repeats and vary its coverage.
4. **Scheduling.** [GitHub Actions](.github/workflows/daily_brief.yml) starts the Python script daily at 06:30 UTC. The schedule lives in the workflow. The agent handles one briefing per run and exits.

Curious what it picks? [Read the daily brief on Discord](https://discord.gg/rf2AdSqBq).

## What an empty brief taught me

One morning, the bot posted that nothing met the quality bar. Discord delivery had worked, but the scout had been asking website homepages for search results and RSS entries. **Before the agent can say it found nothing, it needs to know what it actually checked.**

I switched the scout to the Hacker News and GitHub search APIs and to RSS feeds the reader could parse. Each successful fetch now logs how many candidates it returned, including zero. If one source fails, Gemini can still use the others and mention the gap in the brief. If every source fails, the workflow stops before saving any picks or posting to Discord.

## Run your own brief

1. Create a virtual environment and install the dependencies.

   ```sh
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   ```

2. Set `GEMINI_API_KEY` and `DISCORD_WEBHOOK_URL` in your shell. Run `python agent.py` to send a brief to your Discord channel.

3. Make the brief yours by editing the topics, feeds, and thresholds in [config.yaml](config.yaml).

For daily delivery, set the same two values as GitHub Actions repository secrets.
