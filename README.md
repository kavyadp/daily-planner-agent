# Daily Planner & Email Agent 🤖

A personal AI agent project built with the Groq API. It demonstrates the core
agent loop: **think → use a tool → observe the result → repeat** until the goal
is done.

## What it does

- **`planner.py` / `planner1.py`** — a daily planner agent. You give it tasks
  with deadlines and durations; it prioritizes them, blocks time slots, leaves
  breaks, detects conflicts, and saves a schedule to a file.
- **`email_agent.py`** — a real-world email assistant. It connects to Gmail,
  reads unread emails, summarizes them, extracts action items into your
  schedule, drafts replies, and **asks for your confirmation before sending**.

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Create a `.env` file with your Groq API key:
   ```
   GROQ_API_KEY=your_key_here
   ```

3. For the email agent, add a `credentials.json` from a Google Cloud OAuth
   desktop client (Gmail API enabled). On first run it opens a browser to
   authorize access and saves a `token.json`.

## Run

```bash
python planner1.py      # daily planner
python email_agent.py   # email assistant
```

## Note on secrets

`.env`, `credentials.json`, and `token.json` hold private keys and are excluded
via `.gitignore`. Never commit them.
