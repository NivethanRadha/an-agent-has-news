# An Agent Has News

[Join us on Discord](https://discord.gg/rf2AdSqBq) for a daily tech brief. Each edition picks up to five stories about AI agents, evaluations, Python, and open-source tools. Every pick comes with a link and a sentence on why it matters.

The agent looks for stories on Hacker News, GitHub, and a handful of blogs. It remembers what it has shared so you get fresh picks.

## Run your own brief

1. Create a virtual environment and install the dependencies.

   ```sh
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   ```

2. Set `GEMINI_API_KEY` and `DISCORD_WEBHOOK_URL` in your shell. Run `python agent.py` to send a brief to your Discord channel.

3. Make the brief yours by editing the topics, feeds, and thresholds in [config.yaml](config.yaml).

For daily delivery, set the same two values as GitHub Actions repository secrets. The included workflow is scheduled for 06:30 UTC.
