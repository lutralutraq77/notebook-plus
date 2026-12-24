# Claude through your Claude plan (Claude Code)

The **Claude Code (subscription)** provider runs Claude through [Claude Code](https://code.claude.com/docs/en/agent-sdk/overview), signed in with your own Claude plan (Pro, Max, Team) instead of an API key. Usage counts against your plan's limits, the same as using Claude Code yourself ([Anthropic's help page](https://support.claude.com/en/articles/15036540)).

It is meant for **your own instance**. Anthropic doesn't allow third-party products to offer claude.ai login to other people, so don't use it to serve Claude to users other than yourself.

It provides language models only. Embeddings and text to speech need another provider (for example [Ollama](ollama.md) and [Speaches](local-tts.md)); Claude can't make embeddings (Anthropic has no embedding model; its docs point to [Voyage AI](ai-providers.md#voyage-ai)). Without an embedding model, chat, transformations, study outputs, keyword search and **Ask** still work: Ask has Claude pick keywords and searches with them instead of by meaning. Only **Vector Search** on the search page is off.

---

## 1. Install the provider

The provider uses the Python [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview), an optional extra because it bundles a Claude Code binary (about 400 MB):

```bash
uv sync --extra claude-code
```

## 2. Sign in

On the machine that runs the API and worker, sign in to Claude Code with your plan once:

```bash
claude        # then type /login and choose your Claude plan
```

Open Notebook uses that login. Make sure `ANTHROPIC_API_KEY` is **not** set: Claude Code prefers an API key over the plan login. Open Notebook blanks it for its own Claude calls, but other tools you run may not.

For a container or another headless setup, create a long-lived token with `claude setup-token` and pass it to the Open Notebook process as `CLAUDE_CODE_OAUTH_TOKEN`. Treat it like a password.

## 3. Add it in Open Notebook

The quickest way, with the app running:

```bash
uv run python scripts/setup_check.py --configure
```

It adds a **Claude Code (subscription)** configuration, registers the models your plan offers, and fills empty default assignments: **Opus** for chat, **Sonnet** for transformations and tools, and **Sonnet** as the fallback model. It doesn't change anything you already set.

Or by hand: **Manage → Models → Add configuration → Claude Code (subscription)** (no key or URL), **Test Connection** (it shows the plan you're signed in with), then **Discover Models** and register the ones you want as **Language** models. Assign them under **Default Model Assignments**. Each task can use a different model: for example Haiku or Sonnet for transformations and Opus for chat.

## 4. Plan limits

When Claude reports that a plan limit is reached, Open Notebook shows which limit it was and when it resets, for example *"Claude's weekly Opus limit on your plan has been reached. It resets at 09:00 on Mon 07 Dec."*

Set a **Fallback Model** under Default Model Assignments to keep working: the call that hit the limit is retried once on it. It can be another Claude Code model (Sonnet when the Opus limit is used up) or a local model such as an Ollama chat model.

## What Open Notebook sends

Each call is one turn of plain text generation:

- Claude Code's built-in tools, MCP servers (including claude.ai connectors), skills, slash commands, plugins' settings, hooks and `CLAUDE.md` files are all off;
- it runs in an empty folder outside Open Notebook, saves no session files, and sends no telemetry or error reports;
- Open Notebook's prompt is the system prompt, preceded by a short instruction to ignore the context Claude Code itself adds (working directory, machine and account details).

Notebook chat streams Claude's reply as it is written. Each call starts a short-lived Claude Code process, which adds about a second of start-up. Keep `OPEN_NOTEBOOK_WORKER_MAX_TASKS` low (1 or 2) so background jobs don't start many at once.

## Troubleshooting

Run the setup check; it tells you what's wrong and how to fix it:

```bash
uv run python scripts/setup_check.py
```

The check needs a network port. With the Linux download bundle, run `./notebook-plus browser on` first and put `OPEN_NOTEBOOK_API=http://127.0.0.1:8502` in front of the command.

| Message | Fix |
|---|---|
| "The Claude Code provider needs the claude-code extra" | `uv sync --extra claude-code`, then restart the API and the worker |
| "Claude Code isn't signed in to a Claude plan" | `claude`, then `/login`; or set `CLAUDE_CODE_OAUTH_TOKEN` |
| "Claude Code is using an API key, not your Claude plan" | Unset `ANTHROPIC_API_KEY` |
| "Claude took too long to respond" | Raise `ESPERANTO_LLM_TIMEOUT` (seconds, default 180) or use a faster model |
| "Claude model 'x' is not offered by your plan" | Remove it in Manage → Models and register one from **Discover Models** |
